"""Job-local rollback guard, 1 Hz trace and verified scrape configuration."""
import csv
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'adaptive'))
from campaign import BOOT, command, get, pod_state, save_json
import deployment

RUN = Path(sys.argv[1]).resolve()
DATA = RUN / 'study'
CLOCK = json.loads((RUN / 'clock.json').read_text())
URLS = json.loads((RUN / 'endpoints.json').read_text())
KUBE = ['microk8s','kubectl','--context=microk8s','--request-timeout=8s','-n','kepler']
RAPL = Path('/sys/class/powercap/intel-rapl:0')
FAST = [{'interval':'1s','scrapeTimeout':'900ms','port':'http','path':'/metrics'}]


def monitor():
    return json.loads(command(KUBE + ['get','servicemonitor','kepler','-o','json']))


def target():
    rows = get(URLS['prometheus'], '/api/v1/targets')['data']['activeTargets']
    kepler, = [r for r in rows if r['labels'].get('job')=='kepler']
    return {k:kepler[k] for k in ('scrapeInterval','scrapeTimeout','health','lastScrapeDuration')}


def change(endpoints, dry=False):
    live = monitor()
    before = json.loads((DATA/'monitor-original.json').read_text())
    assert live['metadata']['uid']==before['uid']
    current = live['spec']['endpoints']
    assert current in (before['spec']['endpoints'], FAST)
    patch = [{'op':'test','path':'/metadata/uid','value':before['uid']},
             {'op':'test','path':'/spec/endpoints','value':current},
             {'op':'replace','path':'/spec/endpoints','value':endpoints}]
    command(KUBE + ['patch','servicemonitor','kepler','--type=json','-p',json.dumps(patch)]
            + (['--dry-run=server'] if dry else []))
    if dry:
        return
    for _ in range(90):
        row = target()
        if row['scrapeInterval']==endpoints[0]['interval'] and row['health']=='up':
            return row
        time.sleep(2)
    raise RuntimeError('Kepler target did not converge')


def cleanup():
    if (RUN/'restore.pending').exists() or not (DATA/'restoration.json').exists():
        deployment.restore(RUN,URLS['host'])
    if (RUN/'monitor.pending').exists():
        original = json.loads((DATA/'monitor-original.json').read_text())
        result = change(original['spec']['endpoints'])
        assert monitor()['spec']==original['spec']
        save_json(DATA/'monitor-restored.json',dict(epoch=time.time(),target=result,spec_equal=True))
        (RUN/'monitor.pending').unlink()


def watch(pid):
    """Stop only this study's process group and restore on parent loss or timeout."""
    while not (RUN/'clean').exists():
        cmd = Path(f'/proc/{pid}/cmdline')
        try:
            active = os.fsencode(RUN) in cmd.read_bytes().split(b'\0') and os.getpgid(pid)==pid
        except (FileNotFoundError, ProcessLookupError):
            active = False
        if not active or time.monotonic() > CLOCK['deadline_monotonic']-410:
            if active:
                os.killpg(pid,signal.SIGTERM)
                time.sleep(12)
                if cmd.exists() and os.fsencode(RUN) in cmd.read_bytes().split(b'\0'):
                    os.killpg(pid,signal.SIGKILL)
            for _ in range(3):
                try:
                    cleanup()
                    return
                except Exception as exc:
                    print(time.time(),repr(exc),flush=True)
                    time.sleep(8)
            raise RuntimeError('Recovery requires attention')
        time.sleep(5)


def sample():
    """One direct package counter read at each absolute monotonic second."""
    limit=int((RAPL/'max_energy_range_uj').read_text())
    throttle=Path('/sys/devices/system/cpu/cpu0/thermal_throttle/package_throttle_count')
    sensor=next(d/'temp1_input' for d in Path('/sys/class/hwmon').glob('hwmon*')
                if (d/'name').read_text().strip()=='coretemp')
    with (DATA/'rapl.csv').open('x',buffering=1) as stream:
        writer=csv.writer(stream,lineterminator='\n')
        writer.writerow(['epoch','monotonic','energy_uj','range_uj','temp_c','throttles'])
        due=time.monotonic()
        while time.monotonic()<CLOCK['deadline_monotonic'] and not (RUN/'sampling.done').exists():
            time.sleep(max(0,due-time.monotonic()))
            epoch=time.time()
            writer.writerow([epoch,time.monotonic(),int((RAPL/'energy_uj').read_text()),limit,
                             float(sensor.read_text())/1000,int(throttle.read_text())])
            due+=1


if __name__=='__main__':
    if sys.argv[2]=='sample':
        sample()
    elif sys.argv[2]=='watch':
        watch(int(sys.argv[3]))
    elif sys.argv[2]=='restore':
        cleanup()
    else:
        raise ValueError(sys.argv[2])
