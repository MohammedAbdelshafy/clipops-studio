"""Review archives must identify clean source and exclude private inputs."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from tools import package_test_build as builder


class ReviewPackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'repo'
        self.root.mkdir()
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True)
        for name in ('studio.py', 'pilot.py', 'pilot_edit.py', 'START_CLIPOPS.sh', 'START_CLIPOPS_AUTOUPDATE.sh',
                     'studio/app.js', 'studio/index.html', 'studio/studio.css',
                     'tools/Update-ClipOpsCheckout.ps1', 'tools/install-clipops-macos.sh', 'tools/update-clipops-checkout.sh', 'tools/install-local-ai-wsl.sh', 'tools/install-local-ai-wsl.ps1', 'LICENSE', 'skills/vendor/LICENSE',
                     'skills/vendor/NOTICE', '.env.secret', 'private.mp4'):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('fixture ' + name, encoding='utf-8')
        subprocess.run(['git', '-C', str(self.root), 'add', '.'], check=True)
        subprocess.run(['git', '-C', str(self.root), '-c', 'user.name=QA',
                        '-c', 'user.email=qa@example.invalid', 'commit', '-qm', 'fixture'], check=True)
        self.output = Path(self.temp.name) / 'review.zip'
        self.root_patch = patch.object(builder, 'ROOT', self.root)
        self.root_patch.start()
        self.addCleanup(self.root_patch.stop)

    def test_manifest_hashes_and_private_file_exclusions(self):
        (self.root / 'studio' / 'untracked.txt').write_text('private', encoding='utf-8')
        result = builder.package(self.output)
        with zipfile.ZipFile(self.output) as archive:
            self.assertIsNone(archive.testzip())
            prefix = builder.ARCHIVE_PREFIX + '/'
            names = set(archive.namelist())
            self.assertIn(prefix + 'tools/Update-ClipOpsCheckout.ps1', names)
            self.assertIn(prefix + 'START_CLIPOPS_AUTOUPDATE.sh', names)
            self.assertIn(prefix + 'tools/install-clipops-macos.sh', names)
            self.assertIn(prefix + 'tools/update-clipops-checkout.sh', names)
            self.assertIn(prefix + 'tools/install-local-ai-wsl.sh', names)
            self.assertIn(prefix + 'tools/install-local-ai-wsl.ps1', names)
            self.assertEqual(archive.read(prefix + 'LICENSE'), b'fixture LICENSE')
            self.assertEqual(archive.read(prefix + 'skills/vendor/LICENSE'), b'fixture skills/vendor/LICENSE')
            self.assertEqual(archive.read(prefix + 'skills/vendor/NOTICE'), b'fixture skills/vendor/NOTICE')
            self.assertNotIn(prefix + '.env.secret', names)
            self.assertNotIn(prefix + 'private.mp4', names)
            self.assertNotIn(prefix + 'studio/untracked.txt', names)
            manifest = json.loads(archive.read(prefix + 'BUILD_MANIFEST.json'))
            self.assertEqual(manifest['revision'], result['revision'])
            for entry in manifest['files']:
                data = archive.read(prefix + entry['path'])
                self.assertEqual(len(data), entry['size_bytes'])
                self.assertEqual(hashlib.sha256(data).hexdigest(), entry['sha256'])

    def test_dirty_tracked_source_is_not_mislabeled_as_head(self):
        (self.root / 'pilot.py').write_text('uncommitted change', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'tracked changes'):
            builder.package(self.output)
        self.assertFalse(self.output.exists())

    def test_existing_archive_is_preserved(self):
        self.output.write_bytes(b'previous archive')
        with self.assertRaisesRegex(ValueError, 'overwrite'):
            builder.package(self.output)
        self.assertEqual(self.output.read_bytes(), b'previous archive')


if __name__ == '__main__':
    unittest.main()
