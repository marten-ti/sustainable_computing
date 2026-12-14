"""Wait for Experiment 0, reconcile the adaptive stage and package local results."""
import argparse
import fcntl
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time
import zipfile

from campaign import atomic, save_json
import deployment
from package_trace import collect

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


def proc_read(path):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return None


def environment(run):
    syscpu = Path('/sys/devices/system/cpu/cpu0')
    venv = Path(sys.executable).parent
    cpu = next((line.split(':', 1)[1].strip() for line in Path('/proc/cpuinfo').read_text().splitlines()
                if line.startswith('model name')), None)
    return dict(observed_epoch=time.time(), host=platform.node(), kernel=platform.release(),
                machine=platform.machine(), cpu_model=cpu, logical_cpus=os.cpu_count(),
                python=sys.version, python_path=sys.executable, locust_path=str(venv / 'locust'),
                packages=sorted([f"{d.metadata['Name']}=={d.version}" for d in importlib.metadata.distributions()]),
                boot_id=proc_read('/proc/sys/kernel/random/boot_id'),
                cpu_governor=proc_read(syscpu / 'cpufreq/scaling_governor'),
                package_throttle_count=proc_read(syscpu / 'thermal_throttle/package_throttle_count'),
                core_throttle_count=proc_read(syscpu / 'thermal_throttle/core_throttle_count'),
                disk_free_bytes=shutil.disk_usage(run).free,
                collector_sha256={str(p.relative_to(run / 'collector')): sha256(p) for p in
                    (run / 'collector/pipeline.py', run / 'collector/locustfile.py',
                     run / 'collector/research/experiment.py', run / 'collector/requirements.lock.txt')})


def sha256(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def wait_for_baseline(run):
    with (run / 'campaign.lock').open('a') as lock:
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return
            except BlockingIOError:
                time.sleep(20)


def run_command(run, name, args):
    with (run / f'{name}.log').open('a') as f:
        process = subprocess.Popen(args, stdout=f, stderr=subprocess.STDOUT, start_new_session=True,
                                   env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
        atomic(run / f'{name}.pid', str(process.pid))
        return process.wait()


def archive_measurements(run, target):
    raw = run / 'collector/results'
    with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=4) as z:
        for path in sorted(raw.rglob('*')):
            if path.is_file():
                z.write(path, path.relative_to(run))


def preserve(run, outputs, status):
    folder = run / 'study'
    git_folder = REPO / 'research/adaptive/campaign-2026-12-14'
    git_folder.mkdir()
    outputs.mkdir(exist_ok=True, parents=True)
    clock = json.loads((run / 'clock.json').read_text())
    archive_measurements(run, git_folder / 'raw-measurements.zip')
    manifest = dict(source_revision='578ca64c840b79e410fa6796fcf860d955bf5dc2',
        source_checkout=str(REPO), study_path=str(run), raw_measurement_path=str(run / 'collector/results'),
        clock=clock, completion_epoch=time.time(),
        status=status, capture_started=json.loads((run / 'initial-environment.json').read_text()),
        capture_ended=environment(run), original_workload_image_state=read_json(folder / 'original-pods.json'),
        variant=read_json(run / 'variant/build.json'), deployment_restoration=read_json(folder / 'restoration.json'),
        endpoints=read_json(run / 'endpoints.json'), trace_integrity=read_json(folder / 'trace-integrity.json'))
    manifest['code_sha256'] = {str(p.relative_to(HERE)): sha256(p) for p in sorted(HERE.rglob('*'))
        if p.is_file() and git_folder not in p.parents and '__pycache__' not in p.parts}
    save_json(folder / 'manifest.json', manifest)
    for path in folder.iterdir():
        if path.is_dir():
            shutil.copytree(path, git_folder / path.name)
        else:
            shutil.copy2(path, git_folder / path.name)
    shutil.copy2(HERE / 'REPRODUCE.md', git_folder / 'REPRODUCE.md')
    logs = git_folder / 'logs'
    logs.mkdir()
    for path in run.glob('*.log'):
        if path.name != 'supervisor.log':
            shutil.copy2(path, logs)
    for path in (run / 'preflight').glob('*.txt'):
        shutil.copy2(path, logs)
    for path in ('clock.json', 'initial-environment.json'):
        shutil.copy2(run / path, logs)
    sha_list = create_hashes(git_folder)
    atomic(git_folder / 'SHA256SUMS', sha_list)
    subprocess.run(['git', 'add', '--', 'research/adaptive'], cwd=REPO, check=True)
    subprocess.run(['git', '-c', 'commit.gpgsign=false', '-c', 'user.name=Codex',
                    '-c', 'user.email=codex@localhost', 'commit', '-m',
                    'Record adaptive Online Boutique energy regression campaign'], cwd=REPO, check=True)
    git_head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=REPO, text=True).strip()
    git_status = subprocess.check_output(['git', 'status', '--short'], cwd=REPO, text=True).strip()
    if git_status:
        raise RuntimeError(f'Research branch has leftover unstaged changes: {git_status}')
    for name in ('REPORT.md', 'REPRODUCE.md', 'raw-measurements.zip', 'manifest.json'):
        if (git_folder / name).is_file():
            shutil.copy2(git_folder / name, outputs)
    if (git_folder / 'figures').exists():
        shutil.copytree(git_folder / 'figures', outputs / 'figures', dirs_exist_ok=True)
    with zipfile.ZipFile(outputs / 'research-artifacts.zip', 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=4) as z:
        for file in sorted(git_folder.rglob('*')):
            if file.is_file() and file.name != 'raw-measurements.zip':
                z.write(file, file.relative_to(git_folder))
    for zip_name in ('research-artifacts.zip', 'raw-measurements.zip'):
        with zipfile.ZipFile(outputs / zip_name) as z:
            broken = z.testzip()
            if broken:
                raise RuntimeError(f'{zip_name} failed checksum for {broken}')
    save_json(run / 'delivery.json', dict(branch='codex/adaptive-study-2026-12-14', commit=git_head,
                                        output=str(outputs), raw=str(run / 'collector/results'), status=status))
    atomic(run / 'complete', str(time.time()))
    return git_head


def create_hashes(folder):
    return ''.join(f"{sha256(p)}  {p.relative_to(folder)}\n" for p in sorted(folder.rglob('*'))
                   if p.is_file() and p.name != 'SHA256SUMS')


def read_json(path):
    return json.loads(path.read_text()) if path.exists() else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('outputs', type=Path)
    parser.add_argument('--host', default='http://10.152.183.142')
    parser.add_argument('--prometheus', default='http://10.152.183.218:9090')
    args = parser.parse_args()
    run = args.run.resolve()
    data = run / 'study'
    endpoints = dict(host=args.host, prometheus=args.prometheus,
                     locust=str(Path(sys.executable).parent / 'locust'))
    save_json(run / 'endpoints.json', endpoints)
    with (run / 'supervisor.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        save_json(run / 'initial-environment.json', environment(run))
        print('Waiting for original-deployment baseline', flush=True)
        wait_for_baseline(run)
        print('Baseline exited. Validating analytical and deployment tools.', flush=True)
        tools_rc = run_command(run, 'adaptive-unit-tests',
                               [sys.executable, str(HERE / 'test_adaptive.py')])
        if tools_rc:
            print(f'Offline test status {tools_rc}; inspect adaptive-unit-tests.log', flush=True)
        rc = run_command(run, 'adaptive', [sys.executable, str(HERE / 'campaign.py'), 'adaptive',
                         '--run', str(run), '--host', args.host, '--prometheus', args.prometheus,
                         '--locust', endpoints['locust']]) if tools_rc == 0 else tools_rc
        if not (data / 'restoration.json').exists() or (run / 'restore.pending').exists():
            for _ in range(2):
                try:
                    deployment.restore(run, args.host)
                    break
                except (RuntimeError, subprocess.SubprocessError, OSError) as exc:
                    print(f'Restoration verification: {exc}', flush=True)
        # Capture through initial report generation, then refresh native coverage
        # and regenerate figures and cost tables with the final trace.
        clock = read_json(run / 'clock.json')
        for index in (1, 2):
            end = time.time() - 12
            try:
                collect(args.prometheus, clock['start_epoch'], end, data, 'package-trace.csv')
            except (OSError, KeyError, ValueError) as error:
                print(f'Trace attempt {index} failed: {error}', flush=True)
            report_rc = run_command(run, 'analysis', [sys.executable, str(HERE / 'analysis.py'), str(run)])
            if report_rc != 0:
                print(f'Analysis pass {index} failed: {report_rc}', flush=True)
            if index == 1:
                time.sleep(14)
        status = {'adaptive_exit_code': rc, 'analysis_exit_code': report_rc,
                  'restoration_verified': (data / 'restoration.json').exists() and
                                          not (run / 'restore.pending').exists()}
        commit = preserve(run, args.outputs.resolve(), status)
        print(f'Committed {commit}; restoration verified={status["restoration_verified"]}', flush=True)


if __name__ == '__main__':
    main()
