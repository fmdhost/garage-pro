# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The automatic Save Garage merge: scripts/upstream_sync.py (What's new and CHANGES) and the two workflows."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import upstream_sync as U  # noqa: E402


class Notes(unittest.TestCase):
    def test_subjects(self):
        d = Path(tempfile.mkdtemp()) / 's.txt'
        d.write_text('Version 1.64.0\nMerge #472: optional colour themes for the Dark theme (ultrasliver259-ux)\n'
                     'Merge chains-164: five requested character chains as wearable jewellery\n'
                     'test: fix two stale test pins\nfix: a blank-padded plate can be edited again\n'
                     'Merge community PR #483: add Vietnamese language\nMerge community PR #478\n')
        self.assertEqual(U.subjects(d), ['Optional colour themes for the Dark theme (ultrasliver259-ux)',
                                         'Five requested character chains as wearable jewellery', 'Add Vietnamese language'])
        d.write_text('fix: a blank-padded plate can be edited again\ntest_x: a pin\n')
        self.assertEqual(U.subjects(d), ['Fix: a blank-padded plate can be edited again'])

    def test_entry_and_badge(self):
        tmp = Path(tempfile.mkdtemp())
        for f in ('ui/whatsnew.json', 'ui/garagepro.js', 'ui/whatsnew.js', 'CHANGES-GARAGE-PRO.md'):
            (tmp / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / f, tmp / f)
        subj = tmp / 's.txt'
        subj.write_text('Merge chains-164: five chains as jewellery\n')
        with patch.object(U, 'ROOT', tmp), patch('sys.stdout'):
            U.main(['--from', '1.64.0', '--to', '1.65.0', '--subjects', str(subj)])
        news = json.loads((tmp / 'ui/whatsnew.json').read_text())
        self.assertEqual(news[0]['en'], 'Save Garage 1.65.0 merged')
        self.assertIn('NotHGM', news[0]['items'][0]['en'])
        self.assertEqual(news[0]['items'][1]['en'], 'Five chains as jewellery')
        seen = news[0]['when'] + '.1650'
        self.assertIn("const WHATSNEW_VERSION = '%s';" % seen, (tmp / 'ui/garagepro.js').read_text())
        self.assertIn("const SEEN = '%s';" % seen, (tmp / 'ui/whatsnew.js').read_text())
        self.assertIn('Save Garage 1.65.0 merged', (tmp / 'CHANGES-GARAGE-PRO.md').read_text())


class Workflows(unittest.TestCase):
    def read(self, name):
        return (ROOT / '.github' / 'workflows' / name).read_text()

    def test_sync(self):
        s = self.read('upstream-sync.yml')
        for piece in ('https://github.com/NotHGM/save-garage.git', 'git checkout -q -B upstream-sync', 'git merge --abort',
                      'gh issue create', 'git checkout ORIG_HEAD -- .github', 'scripts/upstream_sync.py',
                      'gh workflow run tests.yml --ref upstream-sync'):
            self.assertIn(piece, s)

    def test_promote(self):
        s = self.read('upstream-promote.yml')
        for piece in ('workflows: [tests]', 'branches: [upstream-sync]', 'git merge-base --is-ancestor origin/main',
                      'gh workflow run tests.yml --ref main'):
            self.assertIn(piece, s)

    def test_publish_after_a_promoted_merge(self):
        self.assertIn("github.event_name == 'workflow_dispatch') && github.ref == 'refs/heads/main'", self.read('tests.yml'))


if __name__ == '__main__':
    unittest.main()


class MergeI18nTest(unittest.TestCase):
    """scripts/merge_i18n.py: translation files settled key by key in a real conflicted merge."""

    def test_both_sides_add_strings(self):
        import subprocess, tempfile, os
        script = Path(__file__).resolve().parent.parent / 'scripts' / 'merge_i18n.py'
        with tempfile.TemporaryDirectory() as d:
            run = lambda *a: subprocess.run(a, cwd=d, check=True, capture_output=True, text=True)
            git = lambda *a: run('git', '-c', 'user.name=t', '-c', 'user.email=t@t', *a)
            os.makedirs(f'{d}/ui/i18n')
            p = f'{d}/ui/i18n/ar.json'
            write = lambda t: open(p, 'w', encoding='utf-8').write(t)
            git('init', '-q', '-b', 'main')
            write('{\n"A": "a",\n"B": "b"\n}'); git('add', '.'); git('commit', '-qm', 'base')
            git('checkout', '-qb', 'up'); write('{\n"A": "a2",\n"B": "b",\n"U": "u"\n}'); git('commit', '-qam', 'up')
            git('checkout', '-q', 'main'); write('{\n"A": "a",\n"B": "b",\n"G": "g"\n}'); git('commit', '-qam', 'gp')
            self.assertNotEqual(subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', 'merge', '-q', 'up'], cwd=d, capture_output=True).returncode, 0)
            out = subprocess.run(['python3', str(script), 'ui/i18n/ar.json'], cwd=d, capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stderr)
            got = open(p, encoding='utf-8').read()
            self.assertEqual(json.loads(got), {'A': 'a2', 'B': 'b', 'U': 'u', 'G': 'g'})
            self.assertTrue(got.startswith('{\n"') and got.endswith('}'))
            self.assertEqual(run('git', 'diff', '--name-only', '--diff-filter=U').stdout, '')
