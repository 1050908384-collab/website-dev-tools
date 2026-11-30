"""Optional Windows OpenSSH integration against a temporary loopback SSH server.

Uses installed paramiko only as the isolated test server; tools themselves have no
third-party Python dependency. Linux commands run inside the named WSL distro.
"""
import hashlib
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tarfile
import tempfile
import threading
import unittest

try:
    import paramiko
except ImportError:
    paramiko = None

TOOLS = Path(__file__).resolve().parents[2]
DEPLOY = TOOLS / 'server-deploy/scripts/deploy.py'
DISTRO = 'Ubuntu_New'


@unittest.skipUnless(os.name == 'nt' and paramiko is not None and os.environ.get('DELIVERY_TEST_WSL') == '1',
                     'Set DELIVERY_TEST_WSL=1 on Windows with paramiko and Ubuntu_New to run the isolated SSH integration')
class OpenSSHTests(unittest.TestCase):
    def test_real_openssh_full_static_release(self):
        with tempfile.TemporaryDirectory(prefix='delivery-ssh-') as temporary:
            root = Path(temporary)
            # A dedicated Linux temp directory, independent of every user's project and SSH files.
            remote_root = subprocess.check_output(['wsl', '-d', DISTRO, '--', 'mktemp', '-d', '/tmp/delivery-ssh-XXXXXXXX'], text=True).strip()
            self.assertTrue(remote_root.startswith('/tmp/delivery-ssh-'))
            http_process = subprocess.Popen(['wsl', '-d', DISTRO, '--', 'python3', '-u', '-c',
                "import http.server,sys,functools,json,os; h=functools.partial(http.server.SimpleHTTPRequestHandler,directory=sys.argv[1]+'/current'); s=http.server.ThreadingHTTPServer(('127.0.0.1',0),h); print(json.dumps({'port':s.server_port,'pid':os.getpid()}),flush=True); s.serve_forever()", remote_root],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            http_state = json.loads(http_process.stdout.readline().strip())
            port = http_state['port']
            host_key = paramiko.RSAKey.generate(2048)
            client_key = paramiko.RSAKey.generate(2048)
            identity = root / 'id_fixture'
            client_key.write_private_key_file(str(identity))
            # Restrict this test-only key; never change the user's real SSH files.
            username = subprocess.check_output(['whoami'], text=True).strip()
            for options in [['/inheritance:r'], ['/remove:g', '*S-1-3-4'], ['/grant:r', username + ':(F)']]:
                subprocess.run(['icacls', str(identity), *options], check=True, capture_output=True)
            listener = socket.socket()
            listener.bind(('127.0.0.1', 0))
            listener.listen(8)
            listener.settimeout(0.5)
            ssh_port = listener.getsockname()[1]
            known = root / 'known_hosts'
            known.write_text(f'[127.0.0.1]:{ssh_port} {host_key.get_name()} {host_key.get_base64()}\n')
            stop = threading.Event()
            sessions = []
            processes = []

            class Server(paramiko.ServerInterface):
                command = None

                def get_allowed_auths(self, username):
                    return 'publickey'

                def check_auth_publickey(self, username, key):
                    return paramiko.AUTH_SUCCESSFUL if username == 'fixture' and key == client_key else paramiko.AUTH_FAILED

                def check_channel_request(self, kind, channel_id):
                    return paramiko.OPEN_SUCCEEDED if kind == 'session' else paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED

                def check_channel_exec_request(self, channel, command):
                    self.command = command.decode('utf-8')
                    return True

            def connection(client):
                transport = paramiko.Transport(client)
                sessions.append(transport)
                transport.add_server_key(host_key)
                server = Server()
                try:
                    transport.start_server(server=server)
                    channel = transport.accept(15)
                    if channel is None:
                        return
                    ready = threading.Event()
                    # Exec request is processed by the Paramiko transport thread.
                    import time
                    for _ in range(200):
                        if server.command is not None:
                            break
                        ready.wait(0.01)
                    payload = bytearray()
                    while True:
                        block = channel.recv(65536)
                        if not block:
                            break
                        payload.extend(block)
                    process = subprocess.Popen(['wsl', '-d', DISTRO, '--', 'sh', '-c', server.command],
                                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                    processes.append(process)
                    stdout, stderr = process.communicate(bytes(payload), timeout=60)
                    channel.sendall(stdout)
                    channel.sendall_stderr(stderr)
                    channel.send_exit_status(process.returncode)
                    channel.close()
                finally:
                    transport.close()

            def accept():
                while not stop.is_set():
                    try:
                        client, _ = listener.accept()
                    except socket.timeout:
                        continue
                    except OSError:
                        break
                    threading.Thread(target=connection, args=(client,), daemon=True).start()

            thread = threading.Thread(target=accept, daemon=True)
            thread.start()
            try:
                config = {'schema_version': 1, 'project_id': 'ssh-fixture', 'project_root': '.',
                          'deploy': {'adapter': 'static', 'ssh_host': 'fixture@127.0.0.1', 'port': ssh_port,
                                     'identity_file': str(identity), 'known_hosts_file': str(known),
                                     'remote_root': remote_root, 'static_subdir': 'dist',
                                     'health': [{'url': f'http://127.0.0.1:{port}/'}],
                                     'public_url': f'http://127.0.0.1:{port}/', 'timeout_seconds': 90}}
                config_path = root / 'project.json'
                config_path.write_text(json.dumps(config))
                values = {'dist/index.html': b'<h1>OpenSSH release</h1><script src="/assets/main.js"></script>',
                          'dist/assets/main.js': b'window.release="fixture"'}
                manifest = {'revision': 'b' * 40, 'files': {name: hashlib.sha256(value).hexdigest() for name, value in values.items()}}
                values['manifest.json'] = json.dumps(manifest).encode()
                archive = root / 'release.tar.gz'
                with tarfile.open(archive, 'w:gz') as stream:
                    for name, data in values.items():
                        item = tarfile.TarInfo(name)
                        item.size = len(data)
                        stream.addfile(item, io.BytesIO(data))
                config_hash = hashlib.sha256(json.dumps(config, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
                package = {'schema_version': 1, 'tool': 'release-package', 'project_id': 'ssh-fixture',
                           'config_sha256': config_hash, 'format': 'generic', 'archive': str(archive),
                           'archive_sha256': hashlib.sha256(archive.read_bytes()).hexdigest(), 'manifest': manifest}
                package_path = root / 'package.json'
                package_path.write_text(json.dumps(package))

                def cli(*args):
                    result = subprocess.run([sys.executable, str(DEPLOY), *args, '--config', str(config_path)],
                                            capture_output=True, encoding='utf-8', timeout=180)
                    data = json.loads(result.stdout)
                    self.assertEqual(result.returncode, 0, (data, result.stderr))
                    return data

                preflight = cli('preflight', '--package', str(package_path))
                deployed = cli('deploy', '--receipt', preflight['report'])
                verified = cli('verify', '--receipt', deployed['report'])
                self.assertEqual(verified['remote']['assets']['verified_files'], ['index.html', 'assets/main.js'])
                changed = json.loads(config_path.read_text())
                changed['deploy']['expected_state'] = {'current': None}
                config_path.write_text(json.dumps(changed))
                print('OpenSSH loopback evidence:', preflight['report'], deployed['report'], verified['report'])
            finally:
                stop.set()
                listener.close()
                for session in sessions:
                    session.close()
                thread.join(timeout=3)
                subprocess.run(['wsl', '-d', DISTRO, '--', 'kill', '-TERM', str(http_state['pid'])], capture_output=True, timeout=15)
                http_process.terminate()
                try:
                    http_process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    http_process.kill()
                http_process.stdout.close()
                # This known temp target was returned above and checked before cleanup.
                subprocess.run(['wsl', '-d', DISTRO, '--', 'python3', '-c',
                                "import shutil,sys; p=sys.argv[1]; assert p.startswith('/tmp/delivery-ssh-') and len(p)>20; shutil.rmtree(p)", remote_root],
                               capture_output=True, timeout=20)


if __name__ == '__main__':
    unittest.main()
