"""Detached deadline guard, scoped to this campaign's own process groups."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time


def signal_group(run, stage, signum):
    path = run / f'{stage}.pid'
    if not path.exists():
        return
    pid = int(path.read_text())
    try:
        # A stale PID file must never let this signal unrelated work.
        cwd = Path(f'/proc/{pid}/cwd').resolve()
        cmd = Path(f'/proc/{pid}/cmdline').read_bytes().split(b'\0')
        expected = cwd == run / 'collector' and any(b'pipeline.py' in part for part in cmd) if stage == 'smoke' else (
            os.fsencode(run) in cmd and os.fsencode(stage) in cmd)
        if expected and os.getpgid(pid) == pid:
            print(f'{time.time()} sending {signum.name} to {stage} process group {pid}', flush=True)
            os.killpg(pid, signum)
    except (FileNotFoundError, ProcessLookupError, PermissionError):
        return


def main():
    run = Path(sys.argv[1]).resolve()
    clock = json.loads((run / 'clock.json').read_text())
    while not (run / 'complete').exists():
        remaining = clock['deadline_monotonic'] - 420 - time.monotonic()
        if remaining <= 0 or Path('/proc/sys/kernel/random/boot_id').read_text().strip() != clock['boot_id']:
            for stage in ('smoke', 'baseline', 'adaptive'):
                signal_group(run, stage, signal.SIGTERM)
            time.sleep(8)
            for stage in ('smoke', 'baseline', 'adaptive'):
                signal_group(run, stage, signal.SIGKILL)
            restore = Path(__file__).with_name('deployment.py')
            if (run / 'restore.pending').exists() and restore.is_file():
                subprocess.run([sys.executable, str(restore), 'restore', str(run)], timeout=270, check=True)
            break
        time.sleep(min(remaining, 15))


if __name__ == '__main__':
    main()
