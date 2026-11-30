"""Linux runner sent through OpenSSH stdin. Input is one JSON request; stdout is one result."""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import urllib.parse
import urllib.request
import urllib.error
import uuid


def sha(path):
    result = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def absolute(value):
    if not isinstance(value, str) or not value.startswith('/') or '\x00' in value or '..' in Path(value).parts:
        raise ValueError('Expected an absolute Linux path')
    return Path(value)


def relative(value):
    path = PurePosixPath(value)
    if not value or '\\' in value or path.is_absolute() or str(path) != value or any(p in {'.', '..'} or ':' in p for p in path.parts):
        raise ValueError('Invalid archive or public file path')
    return value


def active(link):
    if link.exists() and not link.is_symlink():
        raise ValueError('Configured current path must be a symlink or absent')
    return str(link.resolve()) if link.is_symlink() else None


def state(config):
    if config['adapter'] == 'static':
        result = {'current': active(absolute(config['remote_root']) / 'current')}
        if config.get('database'):
            result['database_heads'] = database_heads(config['database'])
        return result
    runtime = absolute(config['runtime'])
    static_root = absolute(config.get('static_root', str(runtime.parent / 'static')))
    result = {'runtime': active(runtime / 'current'), 'static': active(static_root / 'current'),
              'helper_sha256': sha(absolute(config['helper_path']))}
    if config.get('database'):
        result['database_heads'] = database_heads(config['database'])
    return result


def database_heads(settings):
    """Fixed SELECTs in a read-only transaction; no user-provided SQL."""
    argv = settings.get('psql_argv')
    heads = settings.get('heads')
    if not isinstance(argv, list) or not argv or not isinstance(heads, list) or not heads:
        raise ValueError('database needs psql_argv and a non-empty heads list')
    expressions = []
    for head in heads:
        schema, table = head['schema'], head['table']
        if not all(re.fullmatch('[a-zA-Z_][a-zA-Z0-9_]*', name) for name in [schema, table]):
            raise ValueError('Invalid database schema/table identifier')
        expressions += ["'%s.%s'" % (schema, table),
                        '(SELECT json_agg(version_num ORDER BY version_num) FROM "%s"."%s")' % (schema, table)]
    query = "BEGIN READ ONLY; SET LOCAL statement_timeout='5s'; SELECT json_build_object(%s); COMMIT;" % ','.join(expressions)
    completed = subprocess.run(argv + ['-X', '-A', '-t', '-v', 'ON_ERROR_STOP=1', '-c', query],
                               capture_output=True, text=True, timeout=15)
    if completed.returncode:
        raise ValueError('Read-only database head probe failed; inspect server connection/role settings')
    lines = [line for line in completed.stdout.splitlines() if line.startswith('{')]
    if len(lines) != 1:
        raise ValueError('Database probe did not return one head snapshot')
    observed = json.loads(lines[0])
    for head in heads:
        if head.get('expected') is not None and observed[head['schema'] + '.' + head['table']] != sorted(head['expected']):
            raise ValueError('Database head differs from the configured expectation')
    return observed


def baseline(config, expected):
    observed = state(config)
    if observed != expected:
        raise ValueError('Active release or release helper changed since preflight')
    return observed


@contextlib.contextmanager
def lock(config):
    import fcntl
    root = absolute(config['remote_root'])
    path = absolute(config.get('lock_path', str(root / '.delivery-release.lock')))
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'r+b') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError('Release lock is not a regular file')
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def incoming(config, package):
    root = absolute(config['remote_root'])
    if not root.is_dir() or root.is_symlink():
        raise ValueError('remote_root must already be a real directory writable by the configured runner')
    if not re.fullmatch('[0-9a-f]{64}', package['archive_sha256']):
        raise ValueError('Invalid archive digest')
    parent = root / 'incoming'
    if parent.is_symlink():
        raise ValueError('incoming cannot be a symlink')
    parent.mkdir(mode=0o700, exist_ok=True)
    directory = parent / package['archive_sha256']
    if directory.is_symlink():
        raise ValueError('Incoming release directory cannot be a symlink')
    directory.mkdir(mode=0o700, exist_ok=True)
    return directory / 'release.tar.gz'


def check_archive(path, package):
    if path.is_symlink() or not path.is_file() or sha(path) != package['archive_sha256']:
        raise ValueError('Uploaded archive checksum mismatch')
    actual, seen, manifest, total = {}, set(), None, 0
    with tarfile.open(path, 'r:gz') as stream:
        for item in stream:
            relative(item.name)
            if not item.isfile() or item.name in seen:
                raise ValueError('Archive must contain unique regular files')
            seen.add(item.name)
            total += item.size
            if total > 512 * 1024 * 1024:
                raise ValueError('Expanded archive exceeds 512 MiB')
            data = stream.extractfile(item).read()
            if item.name == 'manifest.json':
                manifest = json.loads(data)
            else:
                actual[item.name] = hashlib.sha256(data).hexdigest()
    expected = package['manifest']
    if manifest != expected or actual != expected['files']:
        raise ValueError('Archive does not match its certified manifest')
    return actual


def request(url, timeout=15):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        try:
            return error.code, error.read()
        finally:
            error.close()


def health(config):
    checks = []
    for probe in config.get('health', []):
        code, body = request(probe['url'], probe.get('timeout_seconds', 15))
        if code != probe.get('status', 200):
            raise ValueError('Health HTTP status differs from the configured expectation')
        if 'json_equals' in probe:
            value = json.loads(body)
            for name, wanted in probe['json_equals'].items():
                actual = value
                for part in name.split('.'):
                    actual = actual[part]
                if actual != wanted:
                    raise ValueError('Health JSON expectation failed: ' + name)
        checks.append({'url': probe['url'], 'status': code})
    return checks


def public_assets(config, directory):
    url = config.get('public_url')
    if not url:
        return {'status': 'not_configured', 'verified_files': []}
    entry = relative(config.get('entry_file', 'index.html'))
    status_code, html = request(url)
    if status_code != 200 or hashlib.sha256(html).hexdigest() != sha(directory / entry):
        raise ValueError('Public HTML differs from the active static release')
    parsed = urllib.parse.urlparse(url)
    prefix = config.get('public_path', parsed.path if parsed.path.endswith('/') else '/')
    if not prefix.startswith('/') or not prefix.endswith('/'):
        raise ValueError('public_path must start and end with /')
    verified = [entry]
    for ref in re.findall(r'''(?:src|href)=["']([^"']+\.(?:js|css)(?:\?[^"']*)?)["']''', html.decode('utf-8')):
        asset_url = urllib.parse.urljoin(url, ref)
        asset = urllib.parse.urlparse(asset_url)
        if (asset.scheme, asset.netloc) != (parsed.scheme, parsed.netloc):
            continue
        asset_path = urllib.parse.unquote(asset.path)
        if not asset_path.startswith(prefix):
            raise ValueError('Owned JS/CSS lies outside configured public_path')
        name = relative(asset_path[len(prefix):])
        target = directory / name
        if not target.resolve().is_relative_to(directory.resolve()) or not target.is_file():
            raise ValueError('Public JS/CSS is absent from the active release')
        code, data = request(asset_url)
        if code != 200 or hashlib.sha256(data).hexdigest() != sha(target):
            raise ValueError('Public JS/CSS checksum mismatch')
        verified.append(name)
    return {'status': 'passed', 'verified_files': verified}


def switch(link, destination):
    temporary = link.with_name('.delivery-current-' + uuid.uuid4().hex)
    temporary.symlink_to(destination, target_is_directory=True)
    os.replace(temporary, link)


def unpack_static(config, package, archive):
    root = absolute(config['remote_root'])
    releases = root / 'releases'
    if releases.is_symlink():
        raise ValueError('releases cannot be a symlink')
    releases.mkdir(mode=0o755, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix='.candidate-', dir=releases))
    directory.chmod(0o755)
    prefix = relative(config['static_subdir']) + '/'
    names = []
    try:
        with tarfile.open(archive, 'r:gz') as stream:
            for item in stream:
                if not item.name.startswith(prefix):
                    continue
                name = relative(item.name[len(prefix):])
                if any(p.startswith('.env') or p.endswith(('.pem', '.key')) for p in PurePosixPath(name).parts):
                    raise ValueError('Private configuration cannot be served as static content')
                target = directory / name
                target.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
                data = stream.extractfile(item).read()
                if hashlib.sha256(data).hexdigest() != package['manifest']['files'][item.name]:
                    raise ValueError('Static file changed during extraction')
                target.write_bytes(data)
                target.chmod(0o644)
                names.append(name)
        if relative(config.get('entry_file', 'index.html')) not in names:
            raise ValueError('Static entry file is missing')
        return directory, names
    except BaseException:
        shutil.rmtree(directory)
        raise


def static_operation(action, config, package, expected):
    root = absolute(config['remote_root'])
    archive = incoming(config, package)
    check_archive(archive, package)
    with lock(config):
        baseline(config, expected)
        directory, names = unpack_static(config, package, archive)
        if action == 'preflight':
            shutil.rmtree(directory)
            return {'status': 'passed', 'state': expected, 'static_files': len(names)}
        destination = root / 'releases' / package['archive_sha256'][:24]
        if destination.exists():
            shutil.rmtree(directory)
            raise ValueError('This static release already exists; inspect the prior deployment rather than replaying it')
        directory.rename(destination)
        link = root / 'current'
        previous = expected['current']
        switch(link, destination)
        try:
            probes = health(config)
            assets = public_assets(config, destination)
        except Exception as error:
            if previous:
                switch(link, previous)
            else:
                link.unlink()
            return {'status': 'failed', 'error': str(error), 'rolled_back': True, 'state': state(config)}
        return {'status': 'passed', 'state': state(config), 'health': probes, 'assets': assets,
                'previous': previous, 'release': str(destination)}


def helper_operation(action, config, package, expected):
    archive = incoming(config, package)
    check_archive(archive, package)
    path = absolute(config['helper_path'])
    spec = importlib.util.spec_from_file_location('configured_release_helper', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not callable(getattr(module, 'release_lock', None)) or not callable(getattr(module, 'main', None)):
        raise ValueError('Configured new-host helper lacks its documented lock/main interface')
    original_lock = module.release_lock

    @contextlib.contextmanager
    def checked_lock():
        # Add the baseline comparison inside the helper's existing shared lock.
        # The installed helper file and its migrations are never rewritten.
        with original_lock():
            baseline(config, expected)
            yield

    module.release_lock = checked_lock
    sys.argv = [str(path), action, '--runtime', config['runtime'], '--archive', str(archive),
                '--revision', package['revision'], '--sha256', package['archive_sha256']]
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        module.main()
    result = {'status': 'passed', 'state': state(config), 'helper_output': output.getvalue()[-3000:]}
    if action == 'deploy':
        try:
            result.update(health=health(config))
            static_root = absolute(config.get('static_root', str(absolute(config['runtime']).parent / 'static')))
            result['assets'] = public_assets(config, (static_root / 'current').resolve())
        except Exception as error:
            result.update(status='failed', error=str(error), needs_attention=True,
                          note='The configured helper completed; extra public acceptance failed. Inspect state and use the project rollback mechanism.')
    return result


def main(payload):
    action, config = payload['action'], payload['deploy']
    if action == 'inspect':
        return {'status': 'passed', 'state': state(config)}
    if action == 'upload':
        package = payload['package']
        target = incoming(config, package)
        temporary = target.with_name('.upload-' + uuid.uuid4().hex)
        try:
            total = 0
            with temporary.open('xb') as stream:
                temporary.chmod(0o600)
                while True:
                    block = sys.stdin.buffer.read(1024 * 1024)
                    if not block:
                        break
                    total += len(block)
                    if total > 512 * 1024 * 1024:
                        raise ValueError('Compressed archive exceeds 512 MiB')
                    stream.write(block)
            if sha(temporary) != package['archive_sha256']:
                raise ValueError('Upload checksum mismatch')
            os.replace(temporary, target)
            return {'status': 'passed', 'archive': str(target), 'bytes': total}
        finally:
            if temporary.exists():
                temporary.unlink()
    if action in {'preflight', 'deploy'}:
        if config['adapter'] == 'static':
            return static_operation(action, config, payload['package'], payload['expected'])
        return helper_operation(action, config, payload['package'], payload['expected'])
    if action == 'verify':
        observed = state(config)
        if payload.get('expected') and observed != payload['expected']:
            raise ValueError('Active release differs from the supplied deployment receipt')
        if config['adapter'] == 'static':
            if not observed['current']:
                raise ValueError('No active static release')
            directory = Path(observed['current'])
        else:
            directory = (absolute(config.get('static_root', str(absolute(config['runtime']).parent / 'static'))) / 'current').resolve()
        return {'status': 'passed', 'state': observed, 'health': health(config), 'assets': public_assets(config, directory)}
    raise ValueError('Unknown remote action')


if __name__ == '__main__':
    payload = json.loads(sys.stdin.buffer.readline())
    try:
        result = main(payload)
    except Exception as error:
        result = {'status': 'failed', 'error': str(error), 'error_type': type(error).__name__}
    result['request_id'] = payload['request_id']
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result['status'] == 'passed' else 1)
