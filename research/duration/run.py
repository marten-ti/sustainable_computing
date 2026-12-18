"""Run from a new isolated collector. See PROTOCOL.md for the decision rule."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

from control import (CLOCK, DATA, FAST, HERE, RUN, URLS, change, cleanup, monitor, target)
import deployment
from campaign import BOOT, get, pod_state, save_json, command


def preflight():
    assert not (RUN/'clean').exists()
    assert BOOT.read_text().strip()==CLOCK['boot_id']
    assert command(['microk8s','kubectl','config','current-context']).strip()=='microk8s'
    assert not json.loads(command(['microk8s','kubectl','get','jobs','-A','-o','json']))['items']
    original=deployment.live_deployment()
    save_json(RUN/'preflight/checkout-deployment.private.json',original)
    save_json(DATA/'original-pods.json',pod_state())
    deployment.verify_shopping(URLS['host'])
    deployment.replace_template(original,original,original['spec']['template'],dry=True)
    spec=monitor()
    assert spec['spec']['endpoints']==[{'interval':'5s','path':'/metrics','port':'http'}]
    save_json(DATA/'monitor-original.json',dict(spec=spec['spec'],uid=spec['metadata']['uid'],target=target()))
    change(FAST,dry=True)
    change(spec['spec']['endpoints'],dry=True)
    binary=RUN/'variant/binary-control/checkoutservice'
    assert hashlib.sha256(binary.read_bytes()).hexdigest()==json.loads((RUN/'variant/build.json').read_text())['binary_sha256']
    assert (DATA/'rapl.csv').stat().st_size>100
    for name in ['test_measurement','test_statistics']:
        subprocess.run([sys.executable,str(HERE.parent/(name+'.py'))],check=True)
    print('preflight passed',time.time(),flush=True)


def stop(sig,frame):
    raise KeyboardInterrupt(sig)


def main():
    signal.signal(signal.SIGTERM,stop)
    with (RUN/'lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        preflight()
        with (RUN/'guard.log').open('x') as out:
            subprocess.Popen([sys.executable,str(HERE/'control.py'),str(RUN),'watch',str(os.getpid())],
                             stdout=out,stderr=subprocess.STDOUT,start_new_session=True)
        try:
            (RUN/'monitor.pending').touch()
            actual=change(FAST)
            print('active target',actual,time.time(),flush=True)
            time.sleep(25)
            save_json(DATA/'monitor-study.json',dict(target=target(),spec=monitor()['spec'],epoch=time.time()))
            bootstrap=[sys.executable,'pipeline.py','--mode','smoke','--host',URLS['host'],
                       '--prometheus',URLS['prometheus'],'--locust',URLS['locust'],'--seed','20261119']
            subprocess.run(bootstrap,cwd=RUN/'collector',check=True,timeout=240)
            gate=json.loads((RUN/'collector/results/smoke_gate.json').read_text())
            print('smoke gate',gate,flush=True)
            row=next(x for x in gate['candidates'] if x['users']==3)
            assert row['failures']==0 and row['peak_node_cpu_fraction']<=.75 and row['p95_latency_ms']<100
            for _ in range(120):
                if (RUN/'design.ready').exists():
                    break
                time.sleep(3)
            assert (RUN/'design.ready').exists()
            if (RUN/'replication.json').exists():
                from replication import conduct
            elif (RUN/'validity.json').exists():
                from validity import conduct
            elif (RUN/'transfer.json').exists():
                from workload import conduct
            elif (RUN/"followup.json").exists():
                from confirm import conduct
            else:
                from design import conduct
            conduct()
        finally:
            cleanup()
            (RUN/'clean').touch()
            print('restored',time.time(),flush=True)


if __name__=='__main__':
    main()
