"""Archive study outputs in checksum-verified parts without private deployment state."""
import csv
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import platform
import shutil
import sys
import zipfile

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
sys.path.insert(0,str(HERE.parent/'duration'))
from archive import checksums, digest


def pack(root, dest, tag):
    assert (root/'clean').is_file() and (root/'sampling.done').is_file()
    assert not (root/'restore.pending').exists() and not (root/'monitor.pending').exists()
    for name in ('restoration.json','monitor-restored.json'):
        assert json.loads((root/'study'/name).read_text())['spec_equal']
    dest.mkdir(exist_ok=True,parents=True)
    shutil.copytree(root/'study',dest/'study',dirs_exist_ok=True)
    for name in ('session.log','sampling.log','guard.log','clock.json','transfer.json','variant/build.json'):
        shutil.copy2(root/name,dest/Path(name).name)
    raw=root/'collector/results'
    if tag=='main':
        with (root/'study/attempts.csv').open() as f:
            assert {x['run_id'] for x in csv.DictReader(f)}=={p.name for p in raw.glob('night1-*')}
    else:
        assert not list(raw.glob('night1-*'))
    parts=[]
    size=0
    z=None
    for folder in sorted(raw.iterdir()):
        files=sorted(p for p in folder.rglob('*') if p.is_file()) if folder.is_dir() else [folder]
        n=sum(p.stat().st_size for p in files)
        if z is None or size+n>150_000_000:
            if z is not None:
                z.close()
            parts.append(dest/f'raw-{tag}-{len(parts)+1}.zip')
            z=zipfile.ZipFile(parts[-1],'w',compression=zipfile.ZIP_DEFLATED,compresslevel=5)
            size=0
        for p in files:
            assert not p.is_symlink() and p.suffix in ('.csv','.json','.log')
            z.write(p,p.relative_to(root))
        size+=n
    z.close()
    for p in parts:
        assert p.stat().st_size<95_000_000
        with zipfile.ZipFile(p) as z:
            assert z.testzip() is None
        print(p.name,p.stat().st_size,flush=True)


def main(root,failed,out):
    pack(root,out,'main')
    pack(failed,out/'initial-setup','setup')
    for f in ('plan.csv','characterization-plan.csv','PROTOCOL.md'):
        assert digest(root/'study'/f)==digest(failed/'study'/f)
    files=['research/adaptive/campaign.py','research/adaptive/deployment.py','research/adaptive/study.py',
           'research/duration/design.py','research/duration/control.py','research/duration/workload.py',
           'research/duration/run.py','research/transfer/PROTOCOL.md']
    for name in ('pipeline.py','locustfile.py','requirements.lock.txt','research/experiment.py'):
        assert digest(REPO/name)==digest(root/'collector'/name)
        files.append(name)
    assert digest(root/'variant/binary-control/checkoutservice')==json.loads((root/'variant/build.json').read_text())['binary_sha256']
    info=dict(base='a59a4958c12f526751f1ab7b25939ae5be39c451',prespecification='0fdd17b',execution='30e92ef',
              machine=platform.machine(),kernel=platform.release(),python=platform.python_version(),
              cpu=next(s.split(':',1)[1].strip() for s in Path('/proc/cpuinfo').read_text().splitlines() if s.startswith('model name')),
              governor=Path('/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor').read_text().strip(),
              package_versions={k:version(k) for k in ('locust','numpy','scipy','matplotlib')},
              hashes={name:digest(REPO/name) for name in files},placement='co-located generator on one node')
    (out/'manifest.json').write_text(json.dumps(info,indent=2)+'\n')
    checksums(out)


if __name__=='__main__':
    main(*map(Path,sys.argv[1:4]))
