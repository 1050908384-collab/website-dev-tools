"""Optional offline interoperability with the project's actual new-host helper."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOLS = Path(__file__).resolve().parents[2]
HELPER = os.environ.get('DELIVERY_TEST_RELEASE_HELPER')


@unittest.skipUnless(HELPER and Path(HELPER).is_file(), 'Set DELIVERY_TEST_RELEASE_HELPER to an existing compatible helper')
class HelperContract(unittest.TestCase):
    def test_sealed_package_is_accepted_by_existing_inspector(self):
        with tempfile.TemporaryDirectory(prefix='delivery-helper-') as temporary:
            root = Path(temporary)
            (root / 'backend/app').mkdir(parents=True)
            (root / 'backend/app/main.py').write_text('# fixture\n')
            (root / 'backend/requirements.txt').write_text('# fixture\n')
            (root / 'backend/alembic.ini').write_text('[alembic]\n')
            (root / 'deploy').mkdir()
            (root / 'deploy/new-host-release.py').write_bytes(Path(HELPER).read_bytes())
            config = {'schema_version': 1, 'project_id': 'helper-contract', 'project_root': '.',
                      'check': {'python': sys.executable, 'groups': {'build': [{'name': 'fixture-build', 'argv': ['{python}', '-c',
                                 "from pathlib import Path;p=Path('dist');p.mkdir();(p/'index.html').write_text('<h1>Fixture</h1>')"]}]}},
                      'package': {'include': ['backend', 'deploy'], 'artifacts': ['dist'], 'exclude': [],
                                  'required_check_groups': ['build'], 'format': 'new-host', 'target': 'linux-python-fixture'}}
            config_path = root / 'project.json'
            config_path.write_text(json.dumps(config))
            for command in [['init'], ['add', '.'], ['-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-m', 'fixture']]:
                subprocess.run(['git', '-C', str(root), *command], capture_output=True, check=True)

            def cli(tool, *arguments):
                result = subprocess.run([sys.executable, str(tool), *arguments, '--config', str(config_path)],
                                        capture_output=True, text=True, encoding='utf-8')
                self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
                return json.loads(result.stdout)

            candidate = cli(TOOLS / 'release-package/scripts/package.py', 'prepare', '--baseline', 'HEAD')
            report = cli(TOOLS / 'project-check/scripts/check.py', 'run', '--source', candidate['candidate'], '--group', 'build')
            package = cli(TOOLS / 'release-package/scripts/package.py', 'pack', '--candidate', candidate['candidate_metadata'], '--report', report['report'])
            metadata = json.loads(Path(package['package']).read_text(encoding='utf-8'))
            spec = importlib.util.spec_from_file_location('actual_project_release_helper', HELPER)
            helper = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(helper)
            files = helper.inspect_archive(metadata['archive'], metadata['revision'])
            self.assertEqual(set(files), set(metadata['manifest']['files']))
            self.assertIn('dist/index.html', files)
            print('Existing helper contract evidence:', package['package'])


if __name__ == '__main__':
    unittest.main()
