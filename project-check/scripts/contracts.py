"""Delivery file contracts v1. Bundled in each tool so it can run independently."""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

VERSION = '1.0.0'
TOOL_ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {'.git', 'node_modules', '.venv', 'venv', '__pycache__', '.pytest_cache',
             '.dart_tool', '.delivery', '.idea', '.vscode', '.toolchains', 'runs'}


def now():
    return datetime.now(timezone.utc).isoformat()


def emit(value):
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    print(json.dumps(value, ensure_ascii=False, indent=2))


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    os.replace(temporary, path)
    if path.name == 'report.json' and isinstance(value, dict) and value.get('tool'):
        lines = [f"# {value['tool']} 执行记录", '', f"状态：{value.get('status', 'unknown')}",
                 f"项目：{value.get('project_id', '')}", f"开始：{value.get('started_at', '')}",
                 f"完成：{value.get('completed_at', '')}", '']
        if value.get('error'):
            lines += ['错误：' + str(value['error']), '']
        for step in value.get('steps', value.get('checks', [])):
            lines += [f"- {step.get('name', step.get('requested_url', 'check'))}: {step.get('status', 'unknown')}" +
                      (f"；日志：{step['log']}" if step.get('log') else '')]
        lines += ['', '完整证据见同目录 report.json；本记录只代表配置范围内的实际检查。', '']
        path.with_suffix('.md').write_text('\n'.join(lines), encoding='utf-8')


def digest(path):
    result = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def object_digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                     ensure_ascii=False).encode('utf-8')).hexdigest()


def relative_name(value):
    if not isinstance(value, str) or not value or '\\' in value or '\x00' in value:
        raise ValueError('Expected a non-empty relative path using /')
    path = PurePosixPath(value)
    if path.is_absolute() or str(path) != value or any(p in {'.', '..'} or ':' in p for p in path.parts):
        raise ValueError('Invalid relative path: ' + value)
    return value


def is_link(path):
    return path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction())


def within(root, name):
    relative_name(name)
    root = Path(root).resolve()
    path = root / name
    if not path.resolve().is_relative_to(root) or path.resolve() == root:
        raise ValueError('Path leaves its declared root: ' + name)
    current = path
    while current != root:
        if is_link(current):
            raise ValueError('Links are not accepted as project input: ' + name)
        current = current.parent
    return path


def excluded(name, patterns=()):
    parts = PurePosixPath(name).parts
    if any(p in SKIP_DIRS for p in parts):
        return True
    for part in parts:
        if part.startswith('.env') and part not in {'.env.example', '.env.sample', '.env.template'}:
            return True
        if part in {'id_rsa', 'id_ed25519', 'auth.json', 'credentials.json'} or part.endswith(('.pem', '.key', '.pyc', '.pyo')):
            return True
    return any(fnmatch.fnmatchcase(name, pattern) or name == pattern.removesuffix('/**') for pattern in patterns)


def collect(root, includes, patterns=()):
    root = Path(root).resolve()
    result = {}
    if not isinstance(includes, list) or not includes:
        raise ValueError('package.include must explicitly list at least one file or directory')
    for entry in includes:
        start = within(root, entry)
        if excluded(entry, patterns):
            continue
        if not start.exists():
            continue
        if start.is_file():
            result[entry] = start
            continue
        for directory, dirs, names in os.walk(start, followlinks=False):
            parent = Path(directory)
            retained = []
            for child in dirs:
                path = parent / child
                name = path.relative_to(root).as_posix()
                if excluded(name, patterns):
                    continue
                if is_link(path):
                    raise ValueError('Directory link in selected input: ' + name)
                retained.append(child)
            dirs[:] = retained
            for child in names:
                path = parent / child
                name = path.relative_to(root).as_posix()
                if excluded(name, patterns):
                    continue
                within(root, name)
                if path.is_file():
                    result[name] = path
    return dict(sorted(result.items()))


def hashes(root, includes, patterns=()):
    if not includes:
        return {}
    return {name: digest(path) for name, path in collect(root, includes, patterns).items()}


def source_hashes(config, root):
    package = config.get('package', {})
    patterns = list(package.get('exclude', []))
    for artifact in package.get('artifacts', []):
        relative_name(artifact)
        patterns.extend([artifact, artifact + '/**'])
    return hashes(root, package.get('include', []), patterns)


def artifact_hashes(config, root):
    return hashes(root, config.get('package', {}).get('artifacts', []),
                  config.get('package', {}).get('exclude', []))


def load_config(path):
    path = Path(path).resolve()
    config = read_json(path)
    if not isinstance(config, dict):
        raise ValueError('Project configuration must be a JSON object')
    if config.get('schema_version') != 1:
        raise ValueError('Only project configuration schema_version=1 is supported')
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}', config.get('project_id', '')):
        raise ValueError('project_id must be a portable identifier (letters, digits, . _ -)')
    if not isinstance(config.get('project_root', '..'), str):
        raise ValueError('project_root must be a path string')
    for section in ['check', 'package', 'deploy']:
        if section in config and not isinstance(config[section], dict):
            raise ValueError(section + ' must be an object')
    package = config.get('package', {})
    for field in ['include', 'artifacts', 'exclude', 'required_check_groups']:
        values = package.get(field, [])
        if not isinstance(values, list) or not all(isinstance(item, str) for item in values):
            raise ValueError('package.' + field + ' must be an array of strings')
    if not isinstance(config.get('check', {}).get('groups', {}), dict):
        raise ValueError('check.groups must be an object')
    project = (path.parent / config.get('project_root', '..')).resolve()
    if not project.is_dir():
        raise ValueError('project_root is not a directory')
    for name in config.get('package', {}).get('include', []) + config.get('package', {}).get('artifacts', []):
        relative_name(name)
    return config, project, object_digest(config)


def new_run(kind):
    base = TOOL_ROOT / 'runs'
    base.mkdir(exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=datetime.now().strftime('%Y%m%d-%H%M%S-') + kind + '-', dir=base))


def resolve_command(step, project, source, python):
    argv = step.get('argv')
    if not isinstance(argv, list) or not argv or not all(isinstance(a, str) and '\x00' not in a for a in argv):
        raise ValueError('Each command needs a non-empty argv array')
    values = {'{project}': str(project), '{source}': str(source), '{python}': python}
    resolved = []
    for arg in argv:
        for key, value in values.items():
            arg = arg.replace(key, value)
        resolved.append(arg)
    executable = shutil.which(resolved[0])
    if not executable and Path(resolved[0]).is_file():
        executable = str(Path(resolved[0]).resolve())
    if not executable:
        raise FileNotFoundError('Executable not found: ' + resolved[0])
    resolved[0] = executable
    directory = step.get('cwd', '.')
    cwd = Path(source).resolve() if directory == '.' else within(source, directory)
    if not cwd.is_dir():
        raise ValueError('Command cwd does not exist: ' + directory)
    timeout = step.get('timeout_seconds', 600)
    if not isinstance(timeout, (int, float)) or timeout <= 0:
        raise ValueError('timeout_seconds must be positive')
    environment = os.environ.copy()
    for key, ref in step.get('env_refs', {}).items():
        if ref not in os.environ:
            raise ValueError('Missing environment variable reference: ' + ref)
        environment[key] = os.environ[ref]
    return resolved, cwd, timeout, environment


def execute(argv, cwd, timeout, log, environment=None, stdin=None):
    started = now()
    flags = {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == 'nt' else {'start_new_session': True}
    with Path(log).open('wb') as stream:
        process = subprocess.Popen(argv, cwd=cwd, env=environment, stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                                   stdout=stream, stderr=subprocess.STDOUT, **flags)
        timed_out = False
        try:
            process.communicate(input=stdin, timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            if os.name == 'nt':
                subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'], capture_output=True, timeout=15)
            else:
                os.killpg(process.pid, signal.SIGKILL)
            process.communicate(timeout=15)
    return {'status': 'timeout' if timed_out else ('passed' if process.returncode == 0 else 'failed'),
            'exit_code': process.returncode, 'started_at': started, 'completed_at': now(), 'log': str(log)}
