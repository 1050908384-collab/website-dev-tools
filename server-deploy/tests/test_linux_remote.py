"""Linux-only release behavior tests using real locks, symlinks, archives and HTTP."""
import hashlib
import http.server
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import threading
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/remote.py'
spec = importlib.util.spec_from_file_location('delivery_remote', SCRIPT)
remote = importlib.util.module_from_spec(spec)
spec.loader.exec_module(remote)


@unittest.skipUnless(sys.platform.startswith('linux'), 'Requires Linux fcntl and symlinks')
class RemoteTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='delivery-linux-')
        self.root = Path(self.temp.name)
        self.release_root = self.root / 'site'
        self.release_root.mkdir()
        root = self.release_root

        class Handler(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=str(root / 'current'), **kwargs)

            def log_message(self, *args):
                pass

        self.http = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.thread = threading.Thread(target=self.http.serve_forever, daemon=True)
        self.thread.start()
        self.url = f'http://127.0.0.1:{self.http.server_port}/'
        self.config = {'adapter': 'static', 'remote_root': str(self.release_root), 'static_subdir': 'dist',
                       'health': [{'url': self.url}], 'public_url': self.url}
        self.archive = self.root / 'release.tar.gz'
        values = {'dist/index.html': b'<h1>OK</h1><script src="/assets/main.js"></script>',
                  'dist/assets/main.js': b'console.log("ok")', 'app.py': b'backend-private'}
        self.manifest = {'revision': 'a' * 40, 'files': {name: hashlib.sha256(data).hexdigest() for name, data in values.items()}}
        values['manifest.json'] = json.dumps(self.manifest).encode()
        with tarfile.open(self.archive, 'w:gz') as stream:
            for name, data in values.items():
                item = tarfile.TarInfo(name)
                item.size, item.mode = len(data), 0o600
                stream.addfile(item, io.BytesIO(data))
        self.package = {'archive_sha256': remote.sha(self.archive), 'manifest': self.manifest, 'revision': 'a' * 40}

    def tearDown(self):
        self.http.shutdown()
        self.http.server_close()
        self.thread.join()
        self.temp.cleanup()

    def upload(self):
        payload = {'action': 'upload', 'deploy': self.config, 'package': self.package, 'request_id': 'fixture'}
        completed = subprocess.run([sys.executable, str(SCRIPT)], input=json.dumps(payload).encode() + b'\n' + self.archive.read_bytes(), capture_output=True)
        result = json.loads(completed.stdout)
        self.assertEqual(result['status'], 'passed', result)
        return result

    def test_upload_preflight_deploy_verify_and_public_assets(self):
        uploaded = self.upload()
        self.assertEqual(remote.sha(uploaded['archive']), self.package['archive_sha256'])
        expected = remote.state(self.config)
        preflight = remote.static_operation('preflight', self.config, self.package, expected)
        self.assertEqual(preflight['status'], 'passed')
        self.assertFalse((self.release_root / 'current').exists())
        result = remote.static_operation('deploy', self.config, self.package, expected)
        self.assertEqual(result['status'], 'passed')
        self.assertEqual(result['assets']['verified_files'], ['index.html', 'assets/main.js'])
        self.assertFalse((Path(result['release']) / 'app.py').exists())
        verified = remote.main({'action': 'verify', 'deploy': self.config, 'expected': result['state']})
        self.assertEqual(verified['status'], 'passed')

    def test_baseline_change_blocks_switch(self):
        self.upload()
        expected = remote.state(self.config)
        remote.static_operation('preflight', self.config, self.package, expected)
        another = self.release_root / 'another'
        another.mkdir()
        (self.release_root / 'current').symlink_to(another, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'changed since preflight'):
            remote.static_operation('deploy', self.config, self.package, expected)
        self.assertEqual((self.release_root / 'current').resolve(), another)

    def test_health_failure_restores_previous_release(self):
        self.upload()
        previous = self.release_root / 'previous'
        previous.mkdir()
        (previous / 'index.html').write_text('old')
        (self.release_root / 'current').symlink_to(previous)
        expected = remote.state(self.config)
        self.config['health'] = [{'url': self.url + 'missing', 'status': 200}]
        result = remote.static_operation('deploy', self.config, self.package, expected)
        self.assertEqual(result['status'], 'failed')
        self.assertTrue(result['rolled_back'])
        self.assertEqual((self.release_root / 'current').resolve(), previous)

    def test_corrupt_upload_does_not_switch(self):
        uploaded = self.upload()
        Path(uploaded['archive']).write_bytes(b'bad')
        with self.assertRaisesRegex(ValueError, 'checksum'):
            remote.static_operation('deploy', self.config, self.package, {'current': None})
        self.assertFalse((self.release_root / 'current').exists())

    def test_unknown_public_asset_fails_acceptance_and_rolls_back(self):
        self.upload()
        self.config['public_url'] = self.url + 'missing'
        result = remote.static_operation('deploy', self.config, self.package, {'current': None})
        self.assertEqual(result['status'], 'failed')
        self.assertTrue(result['rolled_back'])
        self.assertFalse((self.release_root / 'current').exists())

    def test_new_host_baseline_is_checked_inside_existing_helper_lock(self):
        runtime = self.root / 'runtime'
        static_root = self.root / 'static'
        for path in [runtime, static_root]:
            path.mkdir()
            (path / 'old').mkdir()
            (path / 'current').symlink_to(path / 'old')
        marker = self.root / 'lock-used'
        helper = self.root / 'helper.py'
        helper.write_text('''import contextlib
from pathlib import Path
@contextlib.contextmanager
def release_lock():
    Path(%r).write_text('held')
    yield
def main():
    with release_lock():
        print('helper completed')
''' % str(marker))
        config = {'adapter': 'new-host', 'remote_root': str(self.release_root), 'runtime': str(runtime),
                  'static_root': str(static_root), 'helper_path': str(helper)}
        self.upload()
        expected = remote.state(config)
        result = remote.helper_operation('preflight', config, self.package, expected)
        self.assertEqual(result['status'], 'passed')
        self.assertTrue(marker.exists())
        marker.unlink()
        (runtime / 'current').unlink()
        (runtime / 'different').mkdir()
        (runtime / 'current').symlink_to(runtime / 'different')
        with self.assertRaisesRegex(ValueError, 'changed since preflight'):
            remote.helper_operation('deploy', config, self.package, expected)
        self.assertTrue(marker.exists(), 'Baseline assertion must execute after the configured helper acquired its lock')


if __name__ == '__main__':
    unittest.main()
