"""Run configured project checks without shell-string interpolation."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import sys
import re

from contracts import (VERSION, artifact_hashes, collect, emit, execute, load_config, new_run,
                       now, object_digest, read_json, resolve_command, source_hashes, write_json)


def test_totals(log):
    """Recognize standard final summaries; leave unfamiliar output uncounted."""
    value = re.sub(r'\x1b\[[0-9;]*m', '', Path(log).read_text(encoding='utf-8', errors='replace'))
    tap = dict(re.findall(r'^# (tests|pass|fail|skipped|todo) (\d+)\s*$', value, re.MULTILINE))
    if all(name in tap for name in ['tests', 'pass', 'fail']):
        return {'framework': 'node-tap', 'passed': int(tap['pass']), 'failed': int(tap['fail']),
                'skipped': int(tap.get('skipped', 0)) + int(tap.get('todo', 0))}
    summaries = [line for line in value.splitlines() if re.search(r'\bin \d+(?:\.\d+)?s', line)
                 and re.search(r'\d+ (?:passed|failed|skipped|xfailed|xpassed|error)', line)]
    if summaries:
        counts = {name: int(number) for number, name in re.findall(r'(\d+) (passed|failed|skipped|xfailed|xpassed|errors?)\b', summaries[-1])}
        return {'framework': 'pytest', 'passed': counts.get('passed', 0),
                'failed': counts.get('failed', 0) + counts.get('error', 0) + counts.get('errors', 0),
                'skipped': counts.get('skipped', 0) + counts.get('xfailed', 0), 'xpassed': counts.get('xpassed', 0)}
    unittest_run = re.search(r'^Ran (\d+) tests? in ', value, re.MULTILINE)
    unittest_final = re.findall(r'^(OK|FAILED)(?: \(([^\n]+)\))?\s*$', value, re.MULTILINE)
    if unittest_run and unittest_final:
        counts = {name: int(number) for name, number in re.findall(r'(failures|errors|skipped)=(\d+)', unittest_final[-1][1])}
        failed, skipped = counts.get('failures', 0) + counts.get('errors', 0), counts.get('skipped', 0)
        return {'framework': 'unittest', 'passed': max(0, int(unittest_run.group(1)) - failed - skipped),
                'failed': failed, 'skipped': skipped}
    return None


def discover(project, identifier):
    groups = {}
    includes, artifacts, notes = [], [], []
    python = next((str(p) for p in [project / 'backend/.venv/Scripts/python.exe', project / '.venv/Scripts/python.exe',
                                  project / 'backend/.venv/bin/python', project / '.venv/bin/python'] if p.is_file()), 'python')
    for subdir in ['', 'frontend', 'backend']:
        location = project / subdir
        package = location / 'package.json'
        if package.is_file():
            scripts = read_json(package).get('scripts', {})
            label = subdir or 'node'
            for mode in ['test', 'typecheck', 'lint', 'build']:
                if mode in scripts:
                    groups[f'{label}-{mode}'] = [{'name': f'{label}-{mode}', 'argv': ['npm', 'run', mode], 'cwd': subdir or '.', 'timeout_seconds': 900}]
            if 'build' in scripts:
                artifacts.append((subdir + '/' if subdir else '') + 'dist')
    if (project / 'backend/tests').is_dir():
        groups['backend-tests'] = [{'name': 'backend-tests', 'argv': ['{python}', '-m', 'pytest', 'tests', '-q'], 'cwd': 'backend', 'timeout_seconds': 900}]
        notes.append('backend-tests 是待核实的 pytest 候选命令；先检查项目文档和数据库要求，按实际模块拆分。')
    if (project / 'pubspec.yaml').is_file():
        groups['flutter-analyze'] = [{'name': 'flutter-analyze', 'argv': ['flutter', 'analyze'], 'cwd': '.', 'timeout_seconds': 900}]
        groups['flutter-tests'] = [{'name': 'flutter-tests', 'argv': ['flutter', 'test'], 'cwd': '.', 'timeout_seconds': 900}]
        notes.append('Flutter 构建目标需要根据 Android/iOS/Web 的交付要求填写。')
    for child in sorted(project.iterdir()):
        if child.name.startswith('.') or child.name in {'node_modules', 'dist', 'build', 'data', 'wheels', 'wheels-test', 'venv'}:
            continue
        if child.suffix in {'.zip', '.gz', '.sqlite', '.db', '.dump', '.log'}:
            continue
        includes.append(child.name)
    notes.append('include 是候选范围，请移除数据、缓存和非发布目录；init 不会执行检测到的命令或连接服务器。')
    return {'schema_version': 1, 'project_id': identifier, 'project_root': '..', 'configuration_state': 'draft',
            'check': {'python': python, 'groups': groups, 'browser': {'base_url': None, 'paths': ['/'],
                      'viewports': [{'width': 1440, 'height': 1000}, {'width': 390, 'height': 844}], 'expected_text': [], 'steps': []}},
            'package': {'include': includes, 'exclude': ['**/*.log', '**/*.sqlite*', '**/*.dump'],
                        'artifacts': artifacts, 'required_check_groups': [], 'format': 'generic', 'target': 'unspecified'},
            'deploy': {'adapter': None, 'ssh_host': None, 'remote_root': None, 'health': []}, 'setup_notes': notes}


def run_checks(args):
    config, project, config_sha = load_config(args.config)
    source = Path(args.source).resolve() if args.source else project
    groups = config.get('check', {}).get('groups', {})
    selected = args.group or []
    if not selected:
        raise ValueError('Select --group NAME (repeatable); inspect plan first')
    for name in selected:
        if name not in groups or not isinstance(groups[name], list) or not groups[name]:
            raise ValueError('Unknown or empty check group: ' + name)
        if any(not isinstance(step, dict) for step in groups[name]):
            raise ValueError('Each check group step must be an object')
    if args.operation == 'plan':
        emit({'tool': 'project-check', 'version': VERSION, 'project_id': config['project_id'], 'source': str(source),
              'groups': {name: groups[name] for name in selected}})
        return 0
    run = new_run('checks')
    report = {'schema_version': 1, 'tool': 'project-check', 'version': VERSION, 'kind': 'commands',
              'project_id': config['project_id'], 'config_sha256': config_sha, 'source': str(source),
              'started_at': now(), 'groups': selected, 'steps': [], 'status': 'running'}
    path = run / 'report.json'
    write_json(path, report)
    try:
        before = source_hashes(config, source)
        report['source_files'] = before
        report['source_sha256'] = object_digest(before)
        for group in selected:
            for step in groups[group]:
                record = {'group': group, 'name': step.get('name', 'command')}
                try:
                    argv, cwd, timeout, env = resolve_command(step, project, source, config.get('check', {}).get('python', sys.executable))
                    record.update(execute(argv, cwd, timeout, run / f'{len(report["steps"]):03d}.log', env))
                    totals = test_totals(record['log'])
                    if totals is not None:
                        record['test_totals'] = totals
                        if record['status'] == 'passed' and totals['failed']:
                            record['status'] = 'failed'
                        elif record['status'] == 'passed' and not totals['passed']:
                            record['status'] = 'skipped'
                except (OSError, ValueError) as error:
                    record.update(status='failed', error=str(error))
                report['steps'].append(record)
                write_json(path, report)
                if record['status'] != 'passed':
                    break
            if report['steps'][-1]['status'] != 'passed':
                break
        after = source_hashes(config, source)
        report['source_unchanged'] = before == after
        report['artifacts'] = artifact_hashes(config, source)
        report['status'] = 'passed' if before == after and all(x['status'] == 'passed' for x in report['steps']) else 'failed'
        if before != after:
            report['error'] = 'Selected source changed during checks; inspect generated files and check the final source again'
    except (OSError, ValueError) as error:
        report.update(status='failed', error=str(error))
    report['completed_at'] = now()
    write_json(path, report)
    emit({'status': report['status'], 'report': str(path), 'steps': len(report['steps']), 'error': report.get('error')})
    return 0 if report['status'] == 'passed' else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', action='version', version=VERSION)
    sub = parser.add_subparsers(dest='operation', required=True)
    init = sub.add_parser('init', help='Create a draft project configuration; never runs project commands')
    init.add_argument('--project', required=True)
    init.add_argument('--id', required=True)
    for name in ['plan', 'run']:
        command = sub.add_parser(name)
        command.add_argument('--config', required=True)
        command.add_argument('--source')
        command.add_argument('--group', action='append')
    for name in ['browser', 'browser-finish']:
        command = sub.add_parser(name)
        if name == 'browser':
            command.add_argument('--config', required=True)
            command.add_argument('--space-id', type=int)
            command.add_argument('--allow-actions', action='store_true')
        else:
            command.add_argument('--report', required=True)
    args = parser.parse_args()
    try:
        if args.operation == 'init':
            project = Path(args.project).resolve()
            if not project.is_dir():
                raise ValueError('Project directory does not exist')
            path = project / '.delivery/project.json'
            if path.exists():
                raise ValueError('Configuration already exists; inspect and edit it instead of overwriting')
            config = discover(project, args.id)
            # Validate the identifier and paths before writing into a project.
            import re
            if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}', args.id):
                raise ValueError('Invalid project identifier')
            write_json(path, config)
            emit({'status': 'draft', 'config': str(path), 'groups': list(config['check']['groups']), 'notes': config['setup_notes']})
            return 0
        if args.operation in {'browser', 'browser-finish'}:
            from browser.runner import browser_command
            return browser_command(args)
        return run_checks(args)
    except (ValueError, OSError) as error:
        emit({'status': 'failed', 'error': str(error)})
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
