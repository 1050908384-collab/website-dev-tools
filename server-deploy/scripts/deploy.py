"""Execute an explicit OpenSSH release plan with package and baseline receipts."""
from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path
import re
import shlex
import shutil
import sys
import uuid

from contracts import VERSION, digest, emit, execute, load_config, new_run, now, read_json, write_json


def configuration(config):
    deploy = config.get('deploy', {})
    if deploy.get('adapter') not in {'static', 'new-host'}:
        raise ValueError('Supported deploy.adapter values: static, new-host; configure the actual project mechanism')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.@-]*', deploy.get('ssh_host') or ''):
        raise ValueError('Set deploy.ssh_host to a configured SSH host alias or user@host')
    if not isinstance(deploy.get('remote_root'), str) or not deploy['remote_root'].startswith('/'):
        raise ValueError('Set an absolute Linux deploy.remote_root')
    port = deploy.get('port', 22)
    if not isinstance(port, int) or not 1 <= port <= 65535:
        raise ValueError('Invalid SSH port')
    if deploy['adapter'] == 'static' and not deploy.get('static_subdir'):
        raise ValueError('static adapter requires the package path static_subdir, for example dist')
    if deploy['adapter'] == 'new-host' and not all(deploy.get(k) for k in ['runtime', 'helper_path']):
        raise ValueError('new-host adapter requires runtime and helper_path')
    runner = deploy.get('runner', ['python3'])
    if not isinstance(runner, list) or not runner or not all(isinstance(v, str) and '\x00' not in v for v in runner):
        raise ValueError('deploy.runner must be an argv array, optionally using an existing allowed sudo identity')
    if not deploy.get('health') and not deploy.get('public_url'):
        raise ValueError('Configure at least one health probe or public_url for actual deployment acceptance')
    return deploy


class Transport:
    def __init__(self, deploy, run, report):
        self.config, self.run, self.report = deploy, run, report
        self.index = 0

    def options(self, scp=False):
        options = ['-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes', '-o', 'ConnectTimeout=15']
        if self.config.get('port'):
            options += ['-P' if scp else '-p', str(self.config['port'])]
        if self.config.get('identity_file'):
            options += ['-i', str(Path(self.config['identity_file']).resolve()), '-o', 'IdentitiesOnly=yes']
        if self.config.get('known_hosts_file'):
            options += ['-o', 'UserKnownHostsFile=' + str(Path(self.config['known_hosts_file']).resolve())]
        return options

    def record(self, name, result):
        self.report['steps'].append({'name': name, **result})
        write_json(self.run / 'report.json', self.report)

    def remote(self, action, archive_file=None, **values):
        executable = shutil.which('ssh')
        if not executable:
            raise ValueError('OpenSSH ssh client not found')
        identifier = uuid.uuid4().hex
        payload = {'request_id': identifier, 'action': action, 'deploy': self.config, **values}
        code = base64.b64encode((Path(__file__).parent / 'remote.py').read_bytes()).decode('ascii')
        bootstrap = "import base64;exec(compile(base64.b64decode('" + code + "'),'<delivery-remote>','exec'))"
        command = shlex.join(self.config.get('runner', ['python3']) + ['-c', bootstrap])
        log = self.run / f'{self.index:02d}-{action}.log'
        self.index += 1
        input_bytes = json.dumps(payload).encode('utf-8') + b'\n'
        if archive_file is not None:
            input_bytes += Path(archive_file).read_bytes()
        result = execute([executable, *self.options(), self.config['ssh_host'], command], self.run,
                         self.config.get('timeout_seconds', 600), log,
                         stdin=input_bytes)
        if result['status'] == 'timeout' or result['exit_code'] == 255:
            result['status'] = 'unknown'
            self.record(action, result)
            raise ValueError('SSH result is unknown; inspect the remote release and logs before any modifying retry')
        try:
            responses = []
            for line in log.read_text(encoding='utf-8', errors='replace').splitlines():
                try:
                    value = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(value, dict) and value.get('request_id') == identifier:
                    responses.append(value)
            if len(responses) != 1:
                raise ValueError('Remote response identity mismatch or duplicate receipt')
            response = responses[0]
        except (IndexError, json.JSONDecodeError, ValueError):
            result['status'] = 'unknown'
            self.record(action, result)
            raise ValueError('No trustworthy remote completion receipt; inspect the remote state before retrying')
        result['remote'] = response
        self.record(action, result)
        if response['status'] != 'passed' or result['status'] != 'passed':
            raise ValueError(response.get('error', 'Remote operation failed'))
        return response

    def upload(self, package):
        # Same authenticated runner receives bytes on stdin: also works when the
        # SSH login and the existing permitted deployment identity differ.
        return self.remote('upload', archive_file=Path(package['archive']), package=package)


def bundle(path, config, config_sha):
    package = read_json(path)
    if package.get('tool') != 'release-package' or package.get('schema_version') != 1:
        raise ValueError('Expected a package.json produced by release-package')
    if package.get('project_id') != config['project_id'] or package.get('config_sha256') != config_sha:
        raise ValueError('Package project or configuration differs')
    archive = Path(package['archive']).resolve()
    if digest(archive) != package['archive_sha256']:
        raise ValueError('Local package archive checksum mismatch')
    if config['deploy']['adapter'] == 'new-host' and package.get('format') != 'new-host':
        raise ValueError('The new-host adapter requires a new-host package')
    return package


def receipt(path, config, config_sha, operation):
    result = read_json(path)
    if result.get('tool') != 'server-deploy' or result.get('operation') != operation or result.get('status') != 'passed':
        raise ValueError('Expected a successful ' + operation + ' receipt')
    if result.get('project_id') != config['project_id'] or result.get('config_sha256') != config_sha:
        raise ValueError('Receipt project or configuration differs')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', action='version', version=VERSION)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ['plan', 'inspect', 'preflight', 'deploy', 'verify']:
        command = sub.add_parser(name)
        command.add_argument('--config', required=True)
        if name == 'preflight':
            command.add_argument('--package', required=True)
        if name == 'deploy':
            command.add_argument('--receipt', required=True, help='Successful preflight report.json')
        if name == 'verify':
            command.add_argument('--receipt', help='Optional successful deploy report.json')
    args = parser.parse_args()
    run = report = None
    try:
        config, project, config_sha = load_config(args.config)
        deploy = configuration(config)
        if args.operation == 'plan':
            emit({'tool': 'server-deploy', 'version': VERSION, 'project_id': config['project_id'],
                  'adapter': deploy['adapter'], 'ssh_host': deploy['ssh_host'], 'remote_root': deploy['remote_root'],
                  'steps': ['inspect', 'upload with checksum', 'preflight', 'deploy from preflight receipt', 'verify'],
                  'network_accessed': False})
            return 0
        # Check all local inputs before opening an SSH connection.
        package = prior = None
        if args.operation == 'preflight':
            package = bundle(args.package, config, config_sha)
        if args.operation == 'deploy':
            prior = receipt(args.receipt, config, config_sha, 'preflight')
            package = bundle(prior['package_metadata'], config, config_sha)
            if digest(prior['package_metadata']) != prior['package_metadata_sha256']:
                raise ValueError('Package metadata changed after preflight')
        if args.operation == 'verify' and args.receipt:
            prior = receipt(args.receipt, config, config_sha, 'deploy')
        run = new_run(args.operation)
        report = {'schema_version': 1, 'tool': 'server-deploy', 'version': VERSION, 'operation': args.operation,
                  'project_id': config['project_id'], 'config_sha256': config_sha, 'status': 'running', 'steps': [], 'started_at': now()}
        write_json(run / 'report.json', report)
        remote = Transport(deploy, run, report)
        if args.operation == 'inspect':
            result = remote.remote('inspect')
        elif args.operation == 'preflight':
            before = remote.remote('inspect')['state']
            if deploy.get('expected_state') is not None and before != deploy['expected_state']:
                raise ValueError('Server baseline differs from configured expected_state')
            remote.upload(package)
            result = remote.remote('preflight', package=package, expected=before)
            report.update(package_metadata=str(Path(args.package).resolve()), package_metadata_sha256=digest(args.package), expected_state=before)
        elif args.operation == 'deploy':
            result = remote.remote('deploy', package=package, expected=prior['expected_state'])
            report.update(package_metadata=prior['package_metadata'], package_metadata_sha256=prior['package_metadata_sha256'])
        else:
            result = remote.remote('verify', expected=prior['remote']['state'] if prior else None)
        report.update(status='passed', remote=result, completed_at=now())
        write_json(run / 'report.json', report)
        emit({'status': 'passed', 'report': str(run / 'report.json'), 'remote': result})
        return 0
    except (OSError, ValueError, KeyError) as error:
        status = 'unknown' if report and any(s['status'] == 'unknown' for s in report['steps']) else 'failed'
        if report:
            report.update(status=status, error=str(error), completed_at=now())
            write_json(run / 'report.json', report)
        emit({'status': status, 'error': str(error), 'report': str(run / 'report.json') if run else None})
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
