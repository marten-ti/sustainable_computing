"""Install and restore only the registered checkout service template."""
import copy
import fcntl
import http.cookiejar
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import uuid

from campaign import atomic, command, kubernetes, pod_state, save_json

DEPLOYMENT = 'checkoutservice'
MAX_K = 4096


def live_deployment():
    return json.loads(kubernetes('get', 'deployment', DEPLOYMENT, '-o', 'json'))


def original_deployment(run):
    return json.loads((run / 'preflight/checkout-deployment.private.json').read_text())


def rollout():
    command(['microk8s', 'kubectl', '--context=microk8s', '--request-timeout=125s',
             '-n', 'online-boutique', 'rollout', 'status', f'deployment/{DEPLOYMENT}', '--timeout=110s'],
            timeout=130)
    for remaining in range(25, 0, -1):
        try:
            return pod_state()
        except RuntimeError:
            if remaining == 1:
                raise
            time.sleep(2)


def make_template(original, target):
    template = copy.deepcopy(original['spec']['template'])
    spec = template['spec']
    containers = spec['containers']
    if (len(containers) != 1 or containers[0]['name'] != 'server'
            or 'command' in containers[0] or 'args' in containers[0]
            or original['spec']['replicas'] != 1 or spec.get('volumes')
            or containers[0].get('volumeMounts')):
        raise RuntimeError('Original deployment differs from the supported one-replica template')
    container = containers[0]
    container['command'] = ['/adaptive-control/checkoutservice']
    directories = [('adaptive-control', 'binary-control', True), ('adaptive-status', 'status', False)]
    container['volumeMounts'] = [
        {'name': name, 'mountPath': f'/{name}', 'readOnly': read_only}
        for name, folder, read_only in directories
    ]
    spec['volumes'] = [{'name': name, 'hostPath': {'path': str(target / folder), 'type': 'Directory'}}
                       for name, folder, read_only in directories]
    return template


def replace_template(original, current, destination, dry=False):
    if (original['metadata']['uid'] != current['metadata']['uid'] or
            original['spec']['replicas'] != current['spec']['replicas']):
        raise RuntimeError('Checkout deployment identity/replicas changed')
    patch = [
        {'op': 'test', 'path': '/metadata/uid', 'value': original['metadata']['uid']},
        {'op': 'test', 'path': '/spec/replicas', 'value': original['spec']['replicas']},
        {'op': 'test', 'path': '/spec/template', 'value': current['spec']['template']},
        {'op': 'replace', 'path': '/spec/template', 'value': destination},
    ]
    args = ['patch', 'deployment', DEPLOYMENT, '--type=json', '-p', json.dumps(patch), '-o', 'json']
    if dry:
        args.append('--dry-run=server')
    return json.loads(kubernetes(*args))


class ArmControl:
    def __init__(self, path):
        self.target = path
        self.setting = path / 'binary-control/setting.json'
        self.status = path / 'status/status.json'

    def write(self, k, lifetime):
        if not 0 <= k <= MAX_K or not 1 <= lifetime < 480:
            raise ValueError(f'Unsafe benchmark setting K={k}, lease={lifetime}')
        data = dict(token=uuid.uuid4().hex, k=k, expires_ns=time.time_ns() + int(lifetime * 1e9))
        save_json(self.setting, data)
        self.setting.chmod(0o644)
        return data

    def snapshot(self, expected, after_ns):
        for _ in range(24):
            try:
                status = json.loads(self.status.read_text())
                if (all(status[k] == expected[k] for k in ('token', 'k', 'expires_ns')) and
                        not status['expired'] and status['sampled_ns'] >= after_ns):
                    return status
            except FileNotFoundError:
                pass
            time.sleep(.15)
        raise RuntimeError('Checkout process did not acknowledge a fresh arm status')

    def activate(self, k, lifetime):
        started = time.time_ns()
        data = self.write(k, lifetime)
        return self.snapshot(data, started)

    def verify(self, ack):
        return self.snapshot(ack, time.time_ns())

    def check_counts(self, before, after, checkouts, duration):
        calls = after['calls'] - before['calls']
        ops = after['ops'] - before['ops']
        if (before['pid'] != after['pid'] or calls < checkouts or ops != calls * before['k']
                or after['digest'] == before['digest']):
            raise RuntimeError(f'Work count validation failed: {calls=} {ops=} {checkouts=}')
        if before['k']:
            self.activate(0, 60)


def install(run):
    target = run / 'variant'
    status = target / 'status'
    status.mkdir(mode=0o755)
    os.chown(status, 1000, 1000)
    control = ArmControl(target)
    control.write(0, 120)
    original = original_deployment(run)
    current = live_deployment()
    if current['spec'] != original['spec']:
        raise RuntimeError('Original checkout deployment changed before instrumentation')
    template = make_template(original, target)
    draft = replace_template(original, current, template, dry=True)
    replace_template(original, current, original['spec']['template'], dry=True)
    save_json(run / 'variant-template.private.json', draft['spec']['template'])
    atomic(run / 'restore.pending', str(time.time()))
    expected = replace_template(original, current, template)['spec']['template']
    if expected != draft['spec']['template']:
        raise RuntimeError('Applied template differs from server dry-run')
    state = rollout()
    control.activate(0, 120)
    return state


def restore(run, shop=None):
    lock_path = run / 'restore.lock'
    with lock_path.open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return restore_locked(run, shop)


def verify_shopping(shop):
    open_url = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())).open

    def visit(path, expected=None, form=None):
        data = urllib.parse.urlencode(form).encode() if form else None
        with open_url(shop + path, data=data, timeout=8) as response:
            if response.status != 200 or (expected and expected not in response.read()):
                raise RuntimeError(f'Restored shop failed the response check for {path}')

    product = 'OLJCESPC7Z'
    visit('/', b'Online Boutique')
    visit('/product/' + product, b'Add To Cart')
    visit('/cart', form={'product_id': product, 'quantity': 1})
    visit('/cart', b'cart-checkout-form')
    visit('/cart/checkout', b'Your order is complete', {
        'email': 'benchmark-restoration@example.com',
        'street_address': '1 Benchmark Street', 'zip_code': '10115', 'city': 'Berlin',
        'state': 'Berlin', 'country': 'Germany', 'credit_card_number': '4111111111111111',
        'credit_card_expiration_month': '12', 'credit_card_expiration_year': str(time.gmtime().tm_year + 3),
        'credit_card_cvv': '123',
    })


def restore_locked(run, shop):
    original = original_deployment(run)
    current = live_deployment()
    destination = original['spec']['template']
    if current['spec']['template'] != destination:
        pending, saved = run / 'restore.pending', run / 'variant-template.private.json'
        if not pending.is_file() or current['spec']['template'] != json.loads(saved.read_text()):
            raise RuntimeError('Live checkout template differs from both registered templates')
        # Set the live workload to sham immediately while the original pod starts.
        ArmControl(run / 'variant').write(0, 120)
        replace_template(original, current, destination, dry=True)
        replace_template(original, current, destination)
    state = rollout()
    if live_deployment()['spec'] != original['spec']:
        raise RuntimeError('Full checkout deployment spec failed restoration verification')
    if shop is None:
        shop = json.loads((run / 'endpoints.json').read_text())['host']
    verify_shopping(shop)
    expected_state = run / 'study/original-pods.json'
    if expected_state.exists():
        baseline = json.loads(expected_state.read_text())
        for app, pod in state.items():
            current_images = [(c['image'], c['imageID']) for c in pod['containers']]
            original_images = [(c['image'], c['imageID']) for c in baseline[app]['containers']]
            if current_images != original_images:
                raise RuntimeError(f'Image IDs differ after restoration for {app}')
    result = dict(verified_epoch=time.time(), spec_equal=True, synthetic_checkout_healthy=True,
                  injected_work_present=False, pods=state)
    save_json(run / 'study/restoration.json', result)
    (run / 'restore.pending').unlink(missing_ok=True)
    return result


if __name__ == '__main__':
    if len(sys.argv) != 3 or sys.argv[1] != 'restore':
        raise SystemExit('usage: deployment.py restore RUN')
    restore(Path(sys.argv[2]).resolve())
