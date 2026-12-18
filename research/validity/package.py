"""Distribute only measured data and public provenance from a restored run."""
from importlib.metadata import version
import json
from pathlib import Path
import platform
import shutil
import sys
import zipfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0,str(HERE.parent/'duration'))
from archive import checksums, digest

REVISION = '87c85c62a3a749fe7aa66cefcc3ca223735713a7'


def package(root, out):
    assert (root/'clean').is_file() and (root/'sampling.done').is_file()
    assert not (root/'restore.pending').exists() and not (root/'monitor.pending').exists()
    study = root/'study'
    state = json.loads((study/'restoration.json').read_text())
    assert state['spec_equal'] and state['synthetic_checkout_healthy'] and not state['injected_work_present']
    scrape = json.loads((study/'monitor-restored.json').read_text())
    assert scrape['spec_equal'] and scrape['target']['scrapeInterval']=='5s' and scrape['target']['health']=='up'
    out.mkdir(parents=True,exist_ok=False)
    shutil.copytree(study,out/'study')
    for name in ('session.log','sampling.log','guard.log','clock.json','validity.json','variant/build.json'):
        shutil.copy2(root/name,out/Path(name).name)
    raw = root/'collector/results'
    log = [json.loads(line) for line in (study/'journal.jsonl').read_text().splitlines()]
    assert {e['run_id'] for e in log if e['event']=='run_end'}=={p.name for p in raw.glob('night1-*')}
    parts = []
    size = 0
    z = None
    for folder in sorted(raw.iterdir()):
        files = sorted(p for p in folder.rglob('*') if p.is_file()) if folder.is_dir() else [folder]
        n = sum(p.stat().st_size for p in files)
        if z is None or size+n>150_000_000:
            if z is not None:
                z.close()
            parts.append(out/f'raw-holdout-{len(parts)+1}.zip')
            z = zipfile.ZipFile(parts[-1],'w',compression=zipfile.ZIP_DEFLATED,compresslevel=5)
            size = 0
        for p in files:
            assert not p.is_symlink() and p.suffix in ('.csv','.json','.log')
            z.write(p,p.relative_to(root))
        size += n
    z.close()
    for path in parts:
        assert path.stat().st_size<95_000_000
        with zipfile.ZipFile(path) as z:
            assert z.testzip() is None
        print(path.name,path.stat().st_size,flush=True)
    files = ['research/adaptive/campaign.py','research/adaptive/deployment.py','research/adaptive/study.py',
             'research/duration/design.py','research/duration/control.py','research/duration/workload.py',
             'research/duration/run.py','research/duration/validity.py','research/validity/PROTOCOL.md',
             'research/validity/plan.csv','research/transfer/study-2026-12-16/study/calibration-estimates.csv',
             'research/transfer/study-2026-12-16/study/decisions.csv',
             'research/transfer/study-2026-12-16/study/break-even.csv',
             'research/duration/study-2026-12-15/C/study/policies.csv']
    for name in ('pipeline.py','locustfile.py','requirements.lock.txt','research/experiment.py'):
        assert digest(REPO/name)==digest(root/'collector'/name)
        files.append(name)
    assert digest(root/'variant/binary-control/checkoutservice')==json.loads((root/'variant/build.json').read_text())['binary_sha256']
    info = dict(base='2d9deebcec0d37f412b218a8bc7cfdd936c3dc29', execution=REVISION,
        machine=platform.machine(),kernel=platform.release(),python=platform.python_version(),
        cpu=next(s.split(':',1)[1].strip() for s in Path('/proc/cpuinfo').read_text().splitlines() if s.startswith('model name')),
        governor=Path('/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor').read_text().strip(),
        package_versions={k:version(k) for k in ('locust','numpy','scipy','matplotlib')},
        hashes={name:digest(REPO/name) for name in files},placement='co-located generator on one node')
    (out/'manifest.json').write_text(json.dumps(info,indent=2)+'\n')
    checksums(out)


if __name__=='__main__':
    package(*map(Path,sys.argv[1:3]))
