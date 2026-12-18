"""One fixed three-shopper calibration, clock-based shams and gated standalone jobs."""
from pathlib import Path
import hashlib
import json
from statistics import mean
import sys
import time
from types import SimpleNamespace
from control import DATA, RUN, URLS, HERE, CLOCK, deployment, save_json, target
from design import DurationCampaign
from workload import check_parity
from campaign import atomic

BASE=HERE.parent/'replication'
sys.path.insert(0,str(BASE))
from schedule import DOSE, SEED, SLOTS, plans, write, gate, log_pair, requires_repeat


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Session:
    def __init__(self,c,schedule):
        self.c=c
        self.schedule=schedule
        self.values={key:{} for key in schedule}
        self.events=list(range(1,5))
        self.calibrated=False
        self.complete=[]
        for stage,rows in self.schedule.items():
            c.export(stage,rows,{})

    def perform(self,stage,rows):
        if stage=='validation' and not self.calibrated:
            raise RuntimeError('No qualifying calibration')
        c=self.c
        c.stage=stage
        c.export_all=self.values[stage]
        first=rows[0]
        try:
            c.run_group(rows,first['group'],DOSE[first['condition']],retry=False)
        finally:
            c.export(stage,self.schedule[stage],self.values[stage])
        for r in rows:
            if self.values[stage][r['id']]['status']=='ok':
                rid=f"night1-{stage}-b{r['block']:03d}-{r['id']}-attempt1"
                meta=json.loads((RUN/'collector/results'/rid/'run.json').read_text())
                assert (meta['users'],meta['requested_duration_s'])==(3,r['seconds'])
        return log_pair(rows,self.values[stage])

    def cost(self,rows):
        def seconds(d):
            return max(d+30,mean(self.c.attempt_elapsed.get(d,[d+29]))+1.5)
        return sum(seconds(r['seconds']) for r in rows)

    def budget(self,stage,b,rows):
        left=CLOCK['deadline_monotonic']-time.monotonic()
        cost=self.cost(rows)+1000*len(self.events)
        self.c.stage=stage
        self.c.event('block_budget',block=b,forecast=cost,remaining=left)
        if cost+3600>=left:
            self.c.event('deadline_stop',next_block=b)
            return False
        assert target()['scrapeInterval']=='1s'
        return True

    @staticmethod
    def due(row):
        return row['slot']-32-(row['position']-1)*89

    def probes(self,upcoming=0,finish=False):
        while self.events:
            b=self.events[0]
            rows=[r for r in self.schedule['probe'] if r['block']==b]
            if not finish and time.time()+upcoming+12<self.due(rows[0]):
                return
            self.events.pop(0)
            self.c.stage='probe'
            for i in range(0,6,2):
                pair=rows[i:i+2]
                due=self.due(pair[0])
                wait=max(0,due-time.time())
                if time.monotonic()+wait+190+3600>=CLOCK['deadline_monotonic']:
                    self.c.event('probe_unavailable',group=pair[0]['group'])
                    continue
                self.c.event('probe_wait',group=pair[0]['group'],due=due,wait=wait)
                time.sleep(wait)
                self.c.verify_state()
                assert target()['scrapeInterval']=='1s'
                self.perform('probe',pair)
            self.c.event('probe_finished',block=b)

    def calibrate(self):
        plan=self.schedule['calibration']
        for b in range(1,13):
            rows=[r for r in plan if r['block']==b]
            if not self.budget('calibration',b,rows):
                break
            i=0
            while i<len(rows):
                n=4 if rows[i]['condition'] in ('lower','upper') else 2
                self.probes(self.cost(rows[i:i+n]))
                for j in range(i,i+n,2):
                    self.perform('calibration',rows[j:j+2])
                i+=n
            self.complete.append(b)
            self.c.event('complete_block',block=b)
            atomic(DATA/'progress.md',f'# Calibration\n\n{b} of 12 blocks complete.\n')
        self.c.stage='calibration'
        decision=gate(plan,self.values['calibration'],self.complete)
        decision.update(completed=self.complete,at_epoch=time.time(),
                        input_sha256=digest(DATA/'calibration-results.csv'))
        save_json(DATA/'gate.json',decision)
        self.c.event('gate_final',passed=decision['passed'],sha256=digest(DATA/'gate.json'))
        self.calibrated=decision['passed']

    def validate(self):
        if not self.calibrated:
            self.c.event('validation_withheld')
            return
        plan=self.schedule['validation']
        for b in range(1,7):
            rows=[r for r in plan if r['block']==b]
            if not self.budget('validation',b,rows):
                break
            for i in range(0,len(rows),8):
                self.probes(self.cost(rows[i:i+8]))
                for j in (i,i+4):
                    g=rows[j:j+4]
                    x=self.perform('validation',g[:2])
                    repeat=requires_repeat(g[:2],self.values['validation'])
                    audit=bool(g[0]['audit'])
                    self.c.event('repeat_choice',group=g[0]['group'],valid=x is not None,
                                 required=repeat,audit=audit)
                    if repeat or audit:
                        self.perform('validation',g[2:])
            self.c.event('complete_block',block=b)
            atomic(DATA/'progress.md',f'# Standalone validation\n\n{b} of 6 blocks complete.\n')

    def execute(self):
        self.calibrate()
        self.validate()
        self.probes(finish=True)
        self.c.event('finished',totals={s:len(r) for s,r in self.values.items()})


def conduct():
    c=DurationCampaign(SimpleNamespace(run=RUN,stage='parity',**URLS))
    c.gate()
    c.pin_state()
    schedule=plans()
    hashes={}
    for stage,rows in schedule.items():
        name=stage+'-plan.csv'
        write(DATA/name,rows)
        assert digest(DATA/name)==digest(BASE/name)
        hashes[name]=digest(DATA/name)
    assert digest(DATA/'PROTOCOL.md')==digest(BASE/'PROTOCOL.md')
    freeze=dict(k=DOSE,seed=SEED,slots=SLOTS,hashes=hashes,protocol_sha256=digest(BASE/'PROTOCOL.md'),
                inference_sha256=digest(HERE.parent/'validity/inference.py'),frozen_epoch=time.time())
    save_json(DATA/'frozen.json',freeze)
    c.event('frozen_design',**freeze)
    deployment.install(RUN)
    c.arm_control=deployment.ArmControl(RUN/'variant')
    time.sleep(40)
    c.expected_config=None
    c.pin_state()
    check_parity(c,3)
    Session(c,schedule).execute()
