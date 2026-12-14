"""Build the variant locally from the pinned upstream tree and Go toolchain."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import urllib.request

REVISION = '5f4ccc7d1c4312c72e97cba777c4f6a586026e59'
GO_VERSION = 'go1.23.4'
HERE = Path(__file__).resolve().parent


def download(url, path):
    with urllib.request.urlopen(url, timeout=40) as response, path.open('wb') as f:
        shutil.copyfileobj(response, f)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    args = parser.parse_args()
    run = args.run.resolve()
    target = run / 'variant'
    target.mkdir(mode=0o755)
    control = target / 'binary-control'
    control.mkdir(mode=0o755)
    build = run / 'build'
    build.mkdir()
    with urllib.request.urlopen('https://go.dev/dl/?mode=json&include=all', timeout=20) as r:
        release = next(x for x in json.load(r) if x['version'] == GO_VERSION)
    archive = next(x for x in release['files'] if x['os'] == 'linux' and x['arch'] == 'amd64'
                   and x['kind'] == 'archive')
    toolchain_archive = build / archive['filename']
    try:
        download('https://dl.google.com/go/' + archive['filename'], toolchain_archive)
    except OSError:
        download('https://go.dev/dl/' + archive['filename'], toolchain_archive)
    if hashlib.file_digest(toolchain_archive.open('rb'), 'sha256').hexdigest() != archive['sha256']:
        raise RuntimeError('Toolchain failed SHA-256 verification')
    with tarfile.open(toolchain_archive) as tar:
        tar.extractall(build, filter='data')
    source_archive = build / 'upstream.tar.gz'
    download('https://codeload.github.com/GoogleCloudPlatform/microservices-demo/tar.gz/' + REVISION,
             source_archive)
    with tarfile.open(source_archive) as tar:
        prefix = f'microservices-demo-{REVISION}/src/checkoutservice/'
        tar.extractall(build, members=(x for x in tar.getmembers() if x.name.startswith(prefix)),
                       filter='data')
    source = build / prefix
    main_file = source / 'main.go'
    upstream = main_file.read_bytes()
    text = upstream.decode()
    hook = 'func (cs *checkoutService) PlaceOrder(ctx context.Context, req *pb.PlaceOrderRequest) (*pb.PlaceOrderResponse, error) {'
    for at, insertion in (('func main() {', 'startAdaptiveWatcher()'), (hook, 'adaptiveCheckoutWork()')):
        if text.count(at) != 1:
            raise RuntimeError(f'Could not locate a unique upstream hook: {at}')
        text = text.replace(at, at + '\n\t' + insertion, 1)
    main_file.write_text(text)
    for name in ('work.go', 'work_test.go'):
        shutil.copy2(HERE / name, source / ('adaptive_' + name))
    toolchain = build / 'go/bin/go'
    env = dict(os.environ, GOTOOLCHAIN='local', GOCACHE=str(build / 'cache'),
               GOMODCACHE=str(build / 'modules'), CGO_ENABLED='0', GOOS='linux', GOARCH='amd64')

    def go(*command, capture=False):
        result = subprocess.run([str(toolchain), *command], cwd=source, env=env, text=True,
                                check=True, stdout=subprocess.PIPE if capture else None, timeout=340)
        if capture:
            print(result.stdout, end='', flush=True)
            return result.stdout

    go('version')
    go('mod', 'download')
    go('mod', 'verify')
    go('test', '-run', 'TestLeaseAndWork', '-bench', 'BenchmarkFixedSHA256',
       '-benchtime', '300ms', '-count', '3', capture=True)
    binary = control / 'checkoutservice'
    go('build', '-o', str(binary), '.')
    go('version', '-m', str(binary))
    (target / 'build.json').write_text(json.dumps({
        'go_version': GO_VERSION, 'go_archive_sha256': archive['sha256'],
        'upstream_revision': REVISION, 'upstream_main_sha256': hashlib.sha256(upstream).hexdigest(),
        'binary_sha256': hashlib.file_digest(binary.open('rb'), 'sha256').hexdigest(),
    }, indent=2) + '\n')


if __name__ == '__main__':
    main()
