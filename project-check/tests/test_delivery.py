"""Behavior tests: real temporary projects, commands, Git candidates and sealed archives."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest

TOOLS = Path(__file__).resolve().parents[2]
CHECK = TOOLS / 'project-check/scripts/check.py'
PACKAGE = TOOLS / 'release-package/scripts/package.py'
DEPLOY = TOOLS / 'server-deploy/scripts/deploy.py'


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='delivery-项目-')
        self.root = Path(self.temporary.name)
        (self.root / 'app.py').write_text('VALUE = 1\n', encoding='utf-8')
        (self.root / 'build.py').write_text("from pathlib import Path\np=Path('dist');p.mkdir(exist_ok=True)\n(p/'index.html').write_text('<h1>版本一</h1>',encoding='utf-8')\n", encoding='utf-8')
        self.config_path = self.root / '.delivery/project.json'
        self.config_path.parent.mkdir()
        self.config = {'schema_version': 1, 'project_id': 'fixture', 'project_root': '..',
                       'check': {'python': sys.executable, 'groups': {
                           'verify': [{'name': 'check-and-build', 'argv': ['{python}', '-c',
                                      "from pathlib import Path; assert 'VALUE = 1' in Path('app.py').read_text(); exec(Path('build.py').read_text(encoding='utf-8'))"], 'cwd': '.'}]}},
                       'package': {'include': ['app.py', 'build.py'], 'artifacts': ['dist'], 'exclude': [],
                                   'required_check_groups': ['verify'], 'format': 'generic'},
                       'deploy': {'adapter': 'static', 'ssh_host': 'fixture-host', 'remote_root': '/tmp/fixture',
                                  'static_subdir': 'dist', 'health': [{'url': 'http://127.0.0.1:1/'}]}}
        self.save()

    def tearDown(self):
        self.temporary.cleanup()

    def save(self):
        self.config_path.write_text(json.dumps(self.config), encoding='utf-8')

    def cli(self, script, *args, success=True):
        result = subprocess.run([sys.executable, str(script), *map(str, args)], capture_output=True, text=True, encoding='utf-8')
        output = json.loads(result.stdout)
        if success:
            self.assertEqual(result.returncode, 0, (output, result.stderr))
        else:
            self.assertNotEqual(result.returncode, 0, output)
        return output

    def candidate(self):
        result = self.cli(PACKAGE, 'prepare', '--config', self.config_path, '--workspace')
        return Path(result['candidate_metadata']), Path(result['candidate'])

    def checks(self, source):
        result = self.cli(CHECK, 'run', '--config', self.config_path, '--source', source, '--group', 'verify')
        return Path(result['report'])

    def test_full_candidate_build_and_seal(self):
        metadata, source = self.candidate()
        report = self.checks(source)
        result = self.cli(PACKAGE, 'pack', '--config', self.config_path, '--candidate', metadata, '--report', report)
        value = json.loads(Path(result['package']).read_text(encoding='utf-8'))
        with tarfile.open(value['archive']) as stream:
            self.assertEqual(set(stream.getnames()), {'app.py', 'build.py', 'dist/index.html', 'manifest.json'})
            self.assertIn('版本一', stream.extractfile('dist/index.html').read().decode('utf-8'))
        self.assertEqual(hashlib.sha256(Path(value['archive']).read_bytes()).hexdigest(), value['archive_sha256'])
        self.assertFalse((self.root / 'dist').exists(), 'Build must run in candidate, leaving the original project untouched')

    def test_modified_source_rejected_after_checks(self):
        metadata, source = self.candidate()
        report = self.checks(source)
        (source / 'app.py').write_text('VALUE = 2', encoding='utf-8')
        result = self.cli(PACKAGE, 'pack', '--config', self.config_path, '--candidate', metadata, '--report', report, success=False)
        self.assertIn('changed', result['error'])

    def test_modified_artifact_rejected_after_checks(self):
        metadata, source = self.candidate()
        report = self.checks(source)
        (source / 'dist/index.html').write_text('different build', encoding='utf-8')
        result = self.cli(PACKAGE, 'pack', '--config', self.config_path, '--candidate', metadata, '--report', report, success=False)
        self.assertIn('artifacts', result['error'])

    def test_failed_step_stops_remaining_commands(self):
        self.config['check']['groups']['verify'] = [
            {'name': 'fail', 'argv': ['{python}', '-c', 'raise SystemExit(7)']},
            {'name': 'must-not-run', 'argv': ['{python}', '-c', "open('unexpected','w').write('bad')"]}]
        self.save()
        result = self.cli(CHECK, 'run', '--config', self.config_path, '--group', 'verify', success=False)
        report = json.loads(Path(result['report']).read_text(encoding='utf-8'))
        self.assertEqual(report['steps'][0]['exit_code'], 7)
        self.assertEqual(len(report['steps']), 1)
        self.assertFalse((self.root / 'unexpected').exists())

    def test_source_mutation_during_check_is_not_success(self):
        self.config['check']['groups']['verify'] = [{'name': 'mutates-source', 'argv': ['{python}', '-c', "open('app.py','w').write('VALUE = 9')"]}]
        self.save()
        result = self.cli(CHECK, 'run', '--config', self.config_path, '--group', 'verify', success=False)
        self.assertEqual(result['status'], 'failed')
        self.assertIn('changed during', result['error'])

    def test_secrets_and_dependency_directories_are_excluded(self):
        (self.root / 'app').mkdir()
        for name, value in [('main.py', 'good'), ('.env', 'secret'), ('private.key', 'secret')]:
            (self.root / 'app' / name).write_text(value)
        (self.root / 'app/node_modules').mkdir()
        (self.root / 'app/node_modules/huge.js').write_text('dependency')
        self.config['package']['include'].append('app')
        self.save()
        metadata, source = self.candidate()
        self.assertEqual([p.name for p in (source / 'app').iterdir()], ['main.py'])

    def test_directory_links_are_rejected(self):
        outside = self.root / 'outside'
        outside.mkdir()
        linked = self.root / 'linked'
        if os.name == 'nt':
            result = subprocess.run(['cmd', '/c', 'mklink', '/J', str(linked), str(outside)], capture_output=True)
            if result.returncode:
                self.skipTest('Directory junction creation is unavailable')
        else:
            linked.symlink_to(outside, target_is_directory=True)
        try:
            self.config['package']['include'] = ['linked']
            self.save()
            result = self.cli(PACKAGE, 'prepare', '--config', self.config_path, '--workspace', success=False)
            self.assertIn('Link', result['error'])
        finally:
            if os.name == 'nt':
                os.rmdir(linked)
            else:
                linked.unlink()

    def test_git_baseline_plus_explicit_overlay_preserves_unselected_file(self):
        for command in [['init'], ['add', '.'], ['-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-m', 'baseline']]:
            subprocess.run(['git', '-C', str(self.root), *command], check=True, capture_output=True)
        (self.root / 'app.py').write_text('VALUE = 2\n')
        (self.root / 'build.py').write_text('unrelated dirty content\n')
        result = self.cli(PACKAGE, 'prepare', '--config', self.config_path, '--baseline', 'HEAD', '--file', 'app.py')
        source = Path(result['candidate'])
        self.assertEqual((source / 'app.py').read_text(), 'VALUE = 2\n')
        self.assertNotIn('unrelated', (source / 'build.py').read_text(encoding='utf-8'))
        self.assertEqual((self.root / 'build.py').read_text(), 'unrelated dirty content\n')
        metadata = json.loads(Path(result['candidate_metadata']).read_text(encoding='utf-8'))
        self.assertEqual([(item['path'], item['change']) for item in metadata['changes']], [('app.py', 'modified')])

    def test_traversal_and_unconfigured_required_groups_are_rejected(self):
        self.cli(PACKAGE, 'prepare', '--config', self.config_path, '--baseline', 'HEAD', '--file', '../outside', success=False)
        metadata, source = self.candidate()
        report = self.checks(source)
        self.config['package']['required_check_groups'] = []
        self.save()
        self.cli(PACKAGE, 'pack', '--config', self.config_path, '--candidate', metadata, '--report', report, success=False)

    def test_deploy_plan_does_not_connect(self):
        result = self.cli(DEPLOY, 'plan', '--config', self.config_path)
        self.assertFalse(result['network_accessed'])

    def test_package_metadata_or_bytes_changed_rejected_before_ssh(self):
        metadata, source = self.candidate()
        report = self.checks(source)
        package = self.cli(PACKAGE, 'pack', '--config', self.config_path, '--candidate', metadata, '--report', report)
        Path(package['archive']).write_bytes(b'tampered')
        result = self.cli(DEPLOY, 'preflight', '--config', self.config_path, '--package', package['package'], success=False)
        self.assertIn('checksum', result['error'])
        self.assertIsNone(result['report'], 'Invalid local evidence must fail before SSH')

    def test_existing_configuration_is_not_overwritten(self):
        before = self.config_path.read_bytes()
        self.cli(CHECK, 'init', '--project', self.root, '--id', 'other', success=False)
        self.assertEqual(before, self.config_path.read_bytes())

    def test_contract_copies_are_identical(self):
        values = [(TOOLS / tool / 'scripts/contracts.py').read_bytes()
                  for tool in ['project-check', 'release-package', 'server-deploy']]
        self.assertEqual(values[0], values[1])
        self.assertEqual(values[0], values[2])

    def test_malformed_configuration_fails_cleanly(self):
        self.config['package']['include'] = 'app.py'
        self.save()
        result = self.cli(CHECK, 'plan', '--config', self.config_path, '--group', 'verify', success=False)
        self.assertIn('array of strings', result['error'])

    def test_browser_interruption_cannot_be_finished_blindly(self):
        report = self.root / 'browser.json'
        report.write_text(json.dumps({'tool': 'project-check', 'kind': 'browser', 'task_space_id': 12345,
                                      'status': 'interrupted', 'completed_at': 'fixture'}))
        result = self.cli(CHECK, 'browser-finish', '--report', report, success=False)
        self.assertIn('same space', result['error'])
        self.assertFalse((self.root / 'round-finish.mjs').exists())

    def test_all_skipped_tests_are_not_counted_as_passed(self):
        code = "import unittest\nclass Test(unittest.TestCase):\n @unittest.skip('fixture dependency absent')\n def test_one(self): pass\nunittest.main()"
        self.config['check']['groups']['verify'] = [{'name': 'all-skipped', 'argv': ['{python}', '-c', code]}]
        self.save()
        result = self.cli(CHECK, 'run', '--config', self.config_path, '--group', 'verify', success=False)
        report = json.loads(Path(result['report']).read_text(encoding='utf-8'))
        self.assertEqual(report['steps'][0]['status'], 'skipped')
        self.assertEqual(report['steps'][0]['test_totals'], {'framework': 'unittest', 'passed': 0, 'failed': 0, 'skipped': 1})


if __name__ == '__main__':
    unittest.main()
