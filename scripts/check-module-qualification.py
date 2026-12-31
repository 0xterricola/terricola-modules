#!/usr/bin/env python3
"""Enforce repository-owned qualification for the selected module.

Reuse a real successful Core run only when the entire signed source diff is
limited to the explicit non-Core allowlist below. Anything else requires the
all-routes job to pass on the exact source revision, even on a UI release.
"""
import argparse
import json
import pathlib
import re
import subprocess
import urllib.parse
import urllib.request

BASE = 'https://api.github.com/repos/0xterricola/field-wallet'
CORE = ('field-linux-all-routes-e2e.yml', 'R1-R7 on a standalone sequencer (linux-amd64)')
MODULE_TESTS = {
    'field_wallet_ui': ('field-ui-check.yml', 'Field UI native tests (linux-amd64)'),
    'testimonial': ('testimonial-core-check.yml', 'Testimonial Core and SDK tests (linux-amd64)'),
    'testimonial_ui': ('testimonial-ui-check.yml', 'Testimonial UI native tests (linux-amd64)'),
}
UI = 'modules/field_wallet_ui/'
CI_FILES = {'.github/workflows/' + f for f, _ in [CORE, *MODULE_TESTS.values()]}


def git(repo, *args):
    return subprocess.check_output(['git', '-C', str(repo), *args])


def normalize_version(path, data):
    if path == UI + 'metadata.json':
        obj = json.loads(data)
        version = obj.pop('version')
        if not isinstance(version, str) or not re.fullmatch(r'\d+\.\d+\.\d+', version):
            raise ValueError('malformed UI version')
        return obj
    if path == UI + 'src/FieldWalletPlugin.h':
        text, count = re.subn(rb'return QStringLiteral\("\d+\.\d+\.\d+"\);',
                               b'return QStringLiteral("VERSION");', data)
        if count != 1:
            raise ValueError('unexpected plugin version declaration')
        return text
    raise ValueError('not a version-only path')


def permitted_change(path, read):
    if path in {UI + 'metadata.json', UI + 'src/FieldWalletPlugin.h'}:
        try:
            return normalize_version(path, read('base', path)) == normalize_version(path, read('head', path))
        except (ValueError, KeyError, TypeError, subprocess.CalledProcessError):
            return False
    # Native route tests exercise the headless CLI, Field backend, provider
    # and Core; never exclude backend/REP/CMake/flake/CLI/shared SDK changes.
    return (path.startswith((UI + 'src/qml/', UI + 'src/icons/', UI + 'tests/',
                             'sdk/cpp/examples/testimonial-demo/', 'programs/testimonial-v2/', 'docs/'))
            or path in ('scripts/release/tests/test_testimonial_provenance.py',
                        'scripts/release/tests/test_testimonial_flake_locks.py')
            or path == 'README.md'
            or (path.startswith('sdk/cpp/') and path.endswith('/README.md'))
            or path in CI_FILES)


def core_unchanged(repo, base, head):
    if subprocess.run(['git', '-C', str(repo), 'merge-base', '--is-ancestor', base, head],
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
        return False
    changed = git(repo, 'diff', '--name-only', '--no-renames', '-z', base, head).split(b'\0')
    def read(which, path):
        return git(repo, 'show', f'{base if which == "base" else head}:{path}')
    return all(permitted_change(p.decode('utf-8'), read) for p in changed if p)


def api(path):
    req = urllib.request.Request(BASE + path, headers={'Accept': 'application/vnd.github+json',
                                                       'User-Agent': 'field-catalog-qualification'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def valid_run(run, revision, workflow, job_name, get):
    if not (run.get('head_sha') == revision and run.get('head_branch') == 'main'
            and run.get('conclusion') == 'success' and run.get('status') == 'completed'
            and run.get('path') == '.github/workflows/' + workflow
            and run.get('event') in ('push', 'workflow_dispatch')):
        return False
    jobs = get(f'/actions/runs/{run["id"]}/jobs?filter=latest&per_page=100')['jobs']
    matches = [j for j in jobs if j.get('name') == job_name]
    return (len(matches) == 1 and matches[0].get('status') == 'completed'
            and matches[0].get('conclusion') == 'success')


def require_run(revision, spec, get=api, run_id=None):
    workflow, job = spec
    if run_id is None:
        query = urllib.parse.urlencode({'branch': 'main', 'head_sha': revision, 'per_page': 100})
        runs = get(f'/actions/workflows/{workflow}/runs?{query}')['workflow_runs']
    else:
        runs = [get(f'/actions/runs/{run_id}')]
    for run in runs:
        if valid_run(run, revision, workflow, job, get):
            print(f'Qualification OK: {job} on {revision[:12]} (run {run["id"]})')
            return
    raise ValueError(f'No completed passing {job} for {revision}; run {workflow} on main.')


def qualify(config, module, root, get=api):
    revision = config['sourceRevision']; prior = config['coreQualification']
    baseline = prior['sourceRevision']; run_id = prior['runId']
    if not all(re.fullmatch(r'[0-9a-f]{40}', r) for r in (revision, baseline)) or type(run_id) is not int or run_id <= 0:
        raise ValueError('invalid qualification revisions or run id')
    if module not in ('field_wallet', *MODULE_TESTS):
        raise ValueError('unknown release module')
    if core_unchanged(root / config['submodule'], baseline, revision):
        print('Core/CLI/shared transaction inputs unchanged; verify historical Core qualification.')
        require_run(baseline, CORE, get, run_id)
    else:
        require_run(revision, CORE, get)
    if module in MODULE_TESTS:
        require_run(revision, MODULE_TESTS[module], get)


def main():
    p = argparse.ArgumentParser(); p.add_argument('module'); args = p.parse_args()
    root = pathlib.Path(__file__).resolve().parents[1]
    qualify(json.loads((root/'field-release.json').read_text()), args.module, root)


if __name__ == '__main__':
    main()
