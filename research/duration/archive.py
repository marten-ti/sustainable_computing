"""Package public study artifacts from three completed runs, excluding private deployment state."""
import csv
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile


HERE=Path(__file__).resolve().parent
REPO=HERE.parent.parent


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def source(rev,file):
    return subprocess.check_output(['git','-C',str(REPO),'show',f'{rev}:{file}'])


def archive(root,name,out,base):
    study=root/'study'
    assert (root/'clean').is_file() and (root/'sampling.done').is_file()
    assert not (root/'monitor.pending').exists() and not (root/'restore.pending').exists()
    session=out/name
    session.mkdir(exist_ok=True)
    shutil.copytree(study,session/'study',dirs_exist_ok=True)
    for f in ('clock.json','followup.json','continue.json','session.log','guard.log','sampling.log','variant/build.json'):
        if (root/f).is_file():
            shutil.copy2(root/f,session/Path(f).name)
    dest=session/'study'
    saved=dest/'manifest.json'
    if saved.is_file():
        saved.rename(dest/'initial-environment.json')
    env={k:v for k,v in base.items() if k not in ('sha256','clock')}
    env.update(session=name,clock=json.loads((root/'clock.json').read_text()),cpu='Intel Core i7-6700 at 3.40 GHz',
               placement='single node with local Locust',frequency_hz=1,run_directory=str(root))
    code={}
    snapshots=session/'controller'
    snapshots.mkdir(exist_ok=True)
    for file in ('run.py','control.py','design.py','confirm.py' if name=='C' else 'PROTOCOL.md'):
        rev='fe1c5fc' if name=='A' or (name=='B' and file=='run.py') else '2cbb4ad'
        data=source(rev,'research/duration/'+file)
        (snapshots/file).write_bytes(data)
        code[file]=dict(revision=rev,sha256=hashlib.sha256(data).hexdigest())
    env['controller_sources']=code
    env['collector_sha256']={f:digest(root/'collector'/f) for f in (
                         'pipeline.py','research/experiment.py','locustfile.py','requirements.lock.txt')}
    assert all(v==digest(REPO/k) for k,v in env['collector_sha256'].items())
    env['notes']='The initial environment snapshot refers to session A. These controller revisions supersede its hashes. Deployment manifests and binary settings are excluded.'
    saved.write_text(json.dumps(env,indent=2)+'\n')
    assert json.loads((session/'build.json').read_text())['binary_sha256']==base['go']['binary_sha256']
    raw=root/'collector/results'
    with (study/'attempts.csv').open() as f:
        ids={r['run_id'] for r in csv.DictReader(f)}
    assert ids=={p.name for p in raw.glob('night1-*') if p.is_dir()}
    archives=[]
    item=None
    size=0
    for folder in sorted(raw.iterdir()):
        files=sorted(p for p in folder.rglob('*') if p.is_file()) if folder.is_dir() else [folder]
        n=sum(p.stat().st_size for p in files)
        if item is None or size+n>180_000_000:
            if item is not None:
                item.close()
            path=out/f'raw-{name}-{len(archives)+1}.zip'
            archives.append(path)
            item=zipfile.ZipFile(path,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=5)
            size=0
        for file in files:
            assert not file.is_symlink() and file.suffix in ('.csv','.json','.log')
            item.write(file,Path(name)/file.relative_to(root))
        size+=n
    item.close()
    for path in archives:
        assert path.stat().st_size<100_000_000
        with zipfile.ZipFile(path) as z:
            assert z.testzip() is None
        print(path.name,path.stat().st_size,flush=True)


def checksums(out):
    sums=[digest(p)+'  '+str(p.relative_to(out))+'\n' for p in sorted(out.rglob('*'))
          if p.is_file() and p!=out/'SHA256SUMS']
    (out/'SHA256SUMS').write_text(''.join(sums))


if __name__=='__main__':
    a,b,c,out=map(Path,sys.argv[1:5])
    out.mkdir(exist_ok=True,parents=True)
    base=json.loads((a/'study/manifest.json').read_text())
    for name,run in zip('ABC',(a,b,c)):
        archive(run,name,out,base)
    checksums(out)
