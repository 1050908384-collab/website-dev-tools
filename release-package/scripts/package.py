"""Prepare a selected candidate and seal only the candidate covered by check evidence."""
from __future__ import annotations

import argparse
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import tarfile

from contracts import (VERSION, artifact_hashes, collect, digest, emit, excluded, hashes, load_config,
                       new_run, now, object_digest, read_json, relative_name, source_hashes, within, write_json)


def git(project, *arguments):
    return subprocess.check_output(['git', '-C', str(project), *arguments], stderr=subprocess.PIPE)


def selected(name, scopes):
    return any(name == scope or name.startswith(scope + '/') for scope in scopes)


def prepare(args):
    config, project, config_sha = load_config(args.config)
    package = config.get('package', {})
    scopes = package.get('include', [])
    if not scopes:
        raise ValueError('Configure package.include before preparing a candidate')
    run = new_run('candidate')
    source = run / 'candidate'
    source.mkdir()
    changes = list(args.file or [])
    if args.files_list:
        changes += [line.strip() for line in Path(args.files_list).read_text(encoding='utf-8-sig').splitlines()
                    if line.strip() and not line.lstrip().startswith('#')]
    changes = list(dict.fromkeys(relative_name(name) for name in changes))
    baseline_state = {}
    if args.workspace:
        if changes:
            raise ValueError('--workspace snapshots the selected workspace; do not combine it with an overlay list')
        revision = git(project, 'rev-parse', 'HEAD').decode().strip() if (project / '.git').exists() else None
        for name, path in collect(project, scopes, package.get('exclude', [])).items():
            target = within(source, name)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
        baseline_kind = 'selected-workspace'
    else:
        revision = git(project, 'rev-parse', '--verify', args.baseline + '^{commit}').decode().strip()
        archive = git(project, 'archive', '--format=tar', revision)
        with tarfile.open(fileobj=io.BytesIO(archive), mode='r:') as stream:
            for member in stream:
                name = member.name
                if not selected(name, scopes) or excluded(name, package.get('exclude', [])):
                    continue
                if member.isdir():
                    continue
                if not member.isfile():
                    raise ValueError('Selected Git archive contains a link or special file: ' + name)
                target = within(source, name)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(stream.extractfile(member).read())
        baseline_kind = 'git'
        baseline_state = source_hashes(config, source)
        for name in changes:
            if not selected(name, scopes) or excluded(name, package.get('exclude', [])):
                raise ValueError('Overlay is outside package.include or excluded: ' + name)
            origin, target = within(project, name), within(source, name)
            if origin.is_dir():
                raise ValueError('Overlay entries must name individual files, including deletions')
            if origin.is_file():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(origin, target)
            elif target.is_file():
                target.unlink()
            else:
                raise ValueError('Overlay deletion does not exist in the selected baseline: ' + name)
    state = source_hashes(config, source)
    if not state:
        raise ValueError('Candidate contains no selected source files')
    differences = []
    for name in sorted(set(state) | set(baseline_state)):
        before, after = baseline_state.get(name), state.get(name)
        if args.workspace:
            differences.append({'path': name, 'change': 'snapshot', 'sha256': after})
        elif before != after:
            differences.append({'path': name, 'change': 'added' if before is None else 'deleted' if after is None else 'modified',
                                'before_sha256': before, 'after_sha256': after})
    metadata = {'schema_version': 1, 'tool': 'release-package', 'version': VERSION,
                'project_id': config['project_id'], 'config_sha256': config_sha, 'candidate': str(source),
                'revision': revision, 'baseline_kind': baseline_kind, 'overlay_files': changes,
                'prepared_at': now(), 'changes': differences, 'source_files': state, 'source_sha256': object_digest(state)}
    path = run / 'candidate.json'
    write_json(path, metadata)
    (run / 'candidate.md').write_text('# 发布候选\n\n项目：' + config['project_id'] + '\n基线：' + str(revision) +
                                     '\n模式：' + baseline_kind + '\n\n' +
                                     '\n'.join('- ' + item['change'] + ': ' + item['path'] for item in differences) + '\n', encoding='utf-8')
    emit({'status': 'prepared', 'candidate_metadata': str(path), 'candidate': str(source),
          'baseline': revision, 'overlay_files': changes, 'source_files': len(state)})
    return 0


def pack(args):
    config, project, config_sha = load_config(args.config)
    candidate = read_json(args.candidate)
    if candidate.get('tool') != 'release-package' or candidate.get('project_id') != config['project_id'] or candidate.get('config_sha256') != config_sha:
        raise ValueError('Candidate identity or configuration does not match')
    source = Path(candidate['candidate']).resolve()
    current = source_hashes(config, source)
    if current != candidate['source_files']:
        raise ValueError('Candidate source changed since prepare; prepare the intended final source again')
    artifacts = artifact_hashes(config, source)
    reports = [read_json(path) for path in args.report]
    if not reports:
        raise ValueError('At least one successful check report is required')
    groups = set()
    for report in reports:
        if report.get('tool') != 'project-check' or report.get('kind') != 'commands' or report.get('status') != 'passed':
            raise ValueError('A supplied report is not successful command-check evidence')
        if report.get('project_id') != config['project_id'] or report.get('config_sha256') != config_sha:
            raise ValueError('Check evidence belongs to another project or configuration')
        if report.get('source_files') != current or report.get('artifacts') != artifacts:
            raise ValueError('Source or built artifacts differ from check evidence')
        if not report.get('steps') or any(step.get('status') != 'passed' for step in report['steps']):
            raise ValueError('Check evidence is incomplete')
        groups.update(report.get('groups', []))
    required = set(config.get('package', {}).get('required_check_groups', []))
    if not required or not required <= groups:
        raise ValueError('Configure non-empty package.required_check_groups and supply evidence for every required group')
    package = config['package']
    for artifact in package.get('artifacts', []):
        if not within(source, artifact).exists():
            raise ValueError('Configured artifact is missing: ' + artifact)
    inputs = collect(source, list(dict.fromkeys(package['include'] + package.get('artifacts', []))), package.get('exclude', []))
    revision = candidate.get('revision')
    if package.get('format') == 'new-host':
        if not isinstance(revision, str) or not re.fullmatch('[0-9a-f]{40}', revision):
            raise ValueError('new-host packages require a full Git revision')
        allowed = lambda n: n in {'backend/requirements.txt', 'backend/alembic.ini', 'deploy/new-host-release.py'} or n.startswith(('backend/app/', 'backend/scripts/', 'backend/migrations/', 'dist/', 'wheels/'))
        inputs = {name: path for name, path in inputs.items() if allowed(name) and not any(p == 'var' or p.startswith('.env') for p in Path(name).parts)}
        needed = {'backend/app/main.py', 'backend/requirements.txt', 'backend/alembic.ini', 'dist/index.html', 'deploy/new-host-release.py'}
        if not needed <= inputs.keys():
            raise ValueError('Incomplete new-host package: ' + ', '.join(sorted(needed - inputs.keys())))
    elif package.get('format', 'generic') != 'generic':
        raise ValueError('Unsupported package.format')
    if 'manifest.json' in inputs:
        raise ValueError('manifest.json at the archive root is reserved for the release manifest')
    # The archived bytes and their digests come from the same reads.
    manifest = {'revision': revision, 'files': {}}
    run = new_run('package')
    archive = run / 'release.tar.gz'
    with tarfile.open(archive, 'w:gz') as stream:
        total = 0
        for name, path in inputs.items():
            value = path.read_bytes()
            total += len(value)
            if total > 512 * 1024 * 1024:
                raise ValueError('Expanded package exceeds 512 MiB')
            import hashlib
            manifest['files'][name] = hashlib.sha256(value).hexdigest()
            item = tarfile.TarInfo(name)
            item.size, item.mode, item.mtime = len(value), 0o600, 0
            stream.addfile(item, io.BytesIO(value))
        value = json.dumps(manifest, sort_keys=True).encode('utf-8')
        item = tarfile.TarInfo('manifest.json')
        item.size, item.mode = len(value), 0o600
        stream.addfile(item, io.BytesIO(value))
    if source_hashes(config, source) != current or artifact_hashes(config, source) != artifacts:
        raise ValueError('Candidate changed while packing; archive has not been certified')
    certified = {**current, **artifacts}
    if any(certified.get(name) != value for name, value in manifest['files'].items()):
        raise ValueError('Archived bytes differ from the bytes covered by check evidence')
    # Re-open the archive: the manifest must describe exactly the bytes certified above.
    verify_archive(archive, manifest)
    metadata = {'schema_version': 1, 'tool': 'release-package', 'version': VERSION, 'project_id': config['project_id'],
                'config_sha256': config_sha, 'revision': revision, 'format': package.get('format', 'generic'),
                'target': package.get('target', 'unspecified'), 'archive': str(archive), 'archive_sha256': digest(archive),
                'manifest': manifest, 'candidate_metadata': str(Path(args.candidate).resolve()),
                'check_reports': [{'path': str(Path(p).resolve()), 'sha256': digest(p)} for p in args.report],
                'source_sha256': object_digest(current), 'created_at': now()}
    path = run / 'package.json'
    write_json(path, metadata)
    emit({'status': 'packed', 'package': str(path), 'archive': str(archive), 'sha256': metadata['archive_sha256'], 'files': len(inputs)})
    return 0


def verify_archive(path, expected):
    seen, actual = set(), {}
    import hashlib
    with tarfile.open(path, 'r:gz') as stream:
        for item in stream:
            relative_name(item.name)
            if not item.isfile() or item.name in seen:
                raise ValueError('Only unique regular archive files are accepted')
            seen.add(item.name)
            value = stream.extractfile(item).read()
            if item.name == 'manifest.json':
                if json.loads(value) != expected:
                    raise ValueError('Archive manifest mismatch')
            else:
                actual[item.name] = hashlib.sha256(value).hexdigest()
    if 'manifest.json' not in seen or actual != expected['files']:
        raise ValueError('Archive contents do not match the release manifest')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', action='version', version=VERSION)
    sub = parser.add_subparsers(dest='operation', required=True)
    command = sub.add_parser('prepare')
    command.add_argument('--config', required=True)
    mode = command.add_mutually_exclusive_group(required=True)
    mode.add_argument('--baseline', help='Exact Git commit or ref used as the candidate baseline')
    mode.add_argument('--workspace', action='store_true', help='Explicitly snapshot every selected workspace file')
    command.add_argument('--file', action='append')
    command.add_argument('--files-list')
    command = sub.add_parser('pack')
    command.add_argument('--config', required=True)
    command.add_argument('--candidate', required=True, help='candidate.json produced by prepare')
    command.add_argument('--report', action='append', required=True)
    args = parser.parse_args()
    try:
        return prepare(args) if args.operation == 'prepare' else pack(args)
    except (ValueError, OSError, subprocess.CalledProcessError, tarfile.TarError) as error:
        emit({'status': 'failed', 'error': str(error)})
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
