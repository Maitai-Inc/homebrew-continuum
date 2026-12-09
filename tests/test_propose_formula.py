"""Exercise release branch staging against a real disposable Git remote."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / '.github/scripts/propose_formula.sh'

FAKE_GH = '''#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$GH_LOG"
case "$1 $2" in
  "pr list") ;;
  "pr create") echo https://github.com/example/tap/pull/7 ;;
esac
'''

def formula(version):
    return f'class Continuum < Formula\n  url "https://files.example/party_continuum-{version}.tar.gz"\nend\n'

def run(*args, cwd=None, env=None):
    return subprocess.check_output(args, cwd=cwd, env=env, text=True).strip()

def tap(root, published):
    remote, work = root / 'remote.git', root / 'work'
    run('git', 'init', '--bare', str(remote))
    run('git', 'init', '-b', 'main', str(work))
    run('git', 'config', 'user.name', 'Fixture', cwd=work)
    run('git', 'config', 'user.email', 'fixture@example.invalid', cwd=work)
    (work / 'Formula').mkdir()
    (work / 'Formula/continuum.rb').write_text(formula(published))
    run('git', 'add', '.', cwd=work)
    run('git', 'commit', '-m', 'initial', cwd=work)
    run('git', 'remote', 'add', 'origin', str(remote), cwd=work)
    run('git', 'push', 'origin', 'main', cwd=work)
    for stale in ('codex/continuum-1.2.2-aaaaaaaaaaaa', 'codex/continuum-1.10.0-bbbbbbbbbbbb',
                  'codex/release-python-environment'):
        run('git', 'push', 'origin', 'main:refs/heads/' + stale, cwd=work)
    bin_dir = root / 'bin'
    bin_dir.mkdir()
    (bin_dir / 'gh').write_text(FAKE_GH)
    (bin_dir / 'gh').chmod(0o755)
    env = dict(os.environ, VERSION='1.2.3', GITHUB_REPOSITORY='example/tap',
               GITHUB_STEP_SUMMARY=str(root / 'summary.md'), PUBLISH_TOKEN='token',
               GH_LOG=str(root / 'gh.log'), PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    return remote, work, env

class ProposeFormulaTest(unittest.TestCase):
    def test_publishes_tested_candidate_through_pull_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            remote, work, env = tap(root, '1.2.2')
            main = run('git', '--git-dir', str(remote), 'rev-parse', 'main')
            (work / 'Formula/continuum.rb').write_text(formula('1.2.3'))
            run('bash', str(SCRIPT), cwd=work, env=env)
            heads = run('git', '--git-dir', str(remote), 'for-each-ref', '--format=%(refname:short)', 'refs/heads')
            self.assertEqual(run('git', '--git-dir', str(remote), 'rev-parse', 'main'), main)
            log = (root / 'gh.log').read_text()
            candidate = log.split('--head ')[1].split()[0]
            self.assertTrue(candidate.startswith('codex/continuum-1.2.3-'))
            head = run('git', 'rev-parse', candidate, cwd=work)
            self.assertEqual(run('git', 'show', head + ':Formula/continuum.rb', cwd=work), formula('1.2.3').strip())
            self.assertIn(f'pr create --repo example/tap --base main --head {candidate}', log)
            self.assertIn(f'pr merge 7 --repo example/tap --squash --admin --match-head-commit {head} --delete-branch', log)
            # Candidates up to the published release go; newer ones and other branches stay.
            self.assertNotIn(candidate, heads)
            self.assertNotIn('codex/continuum-1.2.2-aaaaaaaaaaaa', heads)
            self.assertIn('codex/continuum-1.10.0-bbbbbbbbbbbb', heads)
            self.assertIn('codex/release-python-environment', heads)
            self.assertIn('Continuum 1.2.3 published', (root / 'summary.md').read_text())

    def test_refuses_a_release_main_already_publishes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _, work, env = tap(root, '1.2.3')
            (work / 'Formula/continuum.rb').write_text(formula('1.2.3') + '# changed resources\n')
            result = subprocess.run(['bash', str(SCRIPT)], cwd=work, env=env, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('main already publishes 1.2.3', result.stderr)
            self.assertFalse((root / 'gh.log').exists())

    def test_refuses_a_candidate_that_changes_more_than_the_formula(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _, work, env = tap(root, '1.2.2')
            (work / 'Formula/continuum.rb').write_text(formula('1.2.3'))
            (work / 'README.md').write_text('not a formula\n')
            run('git', 'add', 'README.md', cwd=work)
            result = subprocess.run(['bash', str(SCRIPT)], cwd=work, env=env, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('changes more than the formula', result.stderr)
            self.assertFalse((root / 'gh.log').exists())

    def test_candidate_is_idempotent_and_never_updates_main(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            remote, work = root / 'remote.git', root / 'work'
            def run(*args, cwd=None, env=None):
                return subprocess.check_output(args, cwd=cwd, env=env, text=True).strip()
            run('git', 'init', '--bare', str(remote))
            run('git', 'init', '-b', 'main', str(work))
            run('git', 'config', 'user.name', 'Fixture', cwd=work)
            run('git', 'config', 'user.email', 'fixture@example.invalid', cwd=work)
            (work / 'Formula').mkdir()
            formula = work / 'Formula/continuum.rb'
            formula.write_text('old release\n')
            run('git', 'add', '.', cwd=work)
            run('git', 'commit', '-m', 'initial', cwd=work)
            run('git', 'remote', 'add', 'origin', str(remote), cwd=work)
            run('git', 'push', 'origin', 'main', cwd=work)
            main = run('git', 'rev-parse', 'main', cwd=work)
            summary = root / 'summary.md'
            env = dict(os.environ, VERSION='1.2.3', GITHUB_REPOSITORY='example/tap', GITHUB_STEP_SUMMARY=str(summary))
            formula.write_text('tested release\n')
            run('bash', str(SCRIPT), cwd=work, env=env)
            first = run('git', 'ls-remote', '--heads', 'origin', cwd=work)
            self.assertEqual(run('git', '--git-dir', str(remote), 'rev-parse', 'main'), main)
            candidates = [line.split()[1] for line in first.splitlines() if '/codex/' in line]
            self.assertEqual(len(candidates), 1)
            branch = candidates[0]
            self.assertEqual(run('git', '--git-dir', str(remote), 'show', branch + ':Formula/continuum.rb'), 'tested release')
            run('bash', str(SCRIPT), cwd=work, env=env)
            self.assertEqual(run('git', 'ls-remote', '--heads', 'origin', cwd=work), first)
            self.assertIn('https://github.com/example/tap/compare/main...codex/', summary.read_text())
            self.assertIn('expand=1', summary.read_text())

if __name__ == '__main__':
    unittest.main()
