"""claude-path passes over a script a git repository has committed in a folder named claude/,
and still refuses one written there for the moment, changed since its commit, or sent with scp.

    python -m pytest tests/test_attack_guard_committed.py

A repository may keep its own tools in a folder called claude/ (settings and hooks for Claude
Code, say); running its tests from there is not the throwaway script in a temporary folder that
the rule exists to stop. The repository's own folder must not be one the rule finds, so a clone
kept under ~/.claude or a temporary folder for claude is refused as before.
"""
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.join(os.path.dirname(__file__), '..')
SCRIPT = os.path.join(ROOT, 'plugins', 'attack-guard', 'hooks', 'attack-guard.py')


def git(cwd, *args):
    subprocess.run(['git', '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=', '-c', 'user.name=t',
                    '-c', 'user.email=t@example.invalid', *args], cwd=cwd, check=True, capture_output=True)


def repository(parent, name='repo'):
    repo = parent / name
    (repo / 'claude').mkdir(parents=True)
    (repo / 'claude' / 'check.test.py').write_text('print(1)\n', encoding='utf-8')
    git(parent, 'init', '-q', str(repo))
    git(repo, 'add', '-A')
    git(repo, 'commit', '-q', '-m', 'add')
    return repo


def run(command, cwd):
    env = {k: v for k, v in os.environ.items() if not k.startswith('ATTACK_GUARD')}
    env['ATTACK_GUARD'] = 'ask'
    payload = {'tool_name': 'Bash', 'tool_input': {'command': command}, 'cwd': str(cwd)}
    proc = subprocess.run([sys.executable, SCRIPT], input=json.dumps(payload).encode('utf-8'),
                          capture_output=True, env=env, timeout=30)
    assert proc.returncode == 0, proc.stderr
    out = proc.stdout.decode('utf-8').strip()
    return json.loads(out)['hookSpecificOutput'] if out else None


def refused_for_claude_path(out):
    return out is not None and out['permissionDecision'] == 'deny' and 'claude-path' in out['permissionDecisionReason']


@pytest.fixture
def parent(tmp_path):
    if 'claude' in str(tmp_path).lower():
        pytest.skip('the temporary folder itself is one claude-path finds')
    return tmp_path


def test_a_committed_script_in_a_claude_folder_runs(parent):
    repo = repository(parent)
    assert run('python claude/check.test.py', repo) is None
    assert run(f'python {repo.as_posix()}/claude/check.test.py', parent) is None


def test_a_committed_script_changed_since_is_refused(parent):
    repo = repository(parent)
    (repo / 'claude' / 'check.test.py').write_text('print(2)\n', encoding='utf-8')
    assert refused_for_claude_path(run('python claude/check.test.py', repo))


def test_a_script_the_repository_has_not_committed_is_refused(parent):
    repo = repository(parent)
    (repo / 'claude' / 'new.py').write_text('print(1)\n', encoding='utf-8')
    assert refused_for_claude_path(run('python claude/new.py', repo))


def test_a_repository_inside_a_folder_for_claude_is_refused(parent):
    repo = repository(parent / 'claude-scratch')
    assert refused_for_claude_path(run('python claude/check.test.py', repo))


def test_a_committed_script_sent_with_scp_is_still_refused(parent):
    repo = repository(parent)
    assert refused_for_claude_path(run('scp claude/check.test.py host.example.invalid:/tmp/', repo))


def test_a_file_git_was_told_not_to_watch_is_refused_once_changed(parent):
    repo = repository(parent)
    git(repo, 'update-index', '--skip-worktree', 'claude/check.test.py')
    (repo / 'claude' / 'check.test.py').write_text('print(2)\n', encoding='utf-8')
    assert refused_for_claude_path(run('python claude/check.test.py', repo))


def test_a_cd_before_the_script_is_refused(parent):
    repo = repository(parent)
    other = parent / 'other' / 'claude'
    other.mkdir(parents=True)
    (other / 'check.test.py').write_text('print(2)\n', encoding='utf-8')
    for change in ('cd', 'pushd'):
        assert refused_for_claude_path(run(f'{change} {(parent / "other").as_posix()} && python claude/check.test.py', repo))


def test_a_clean_filter_neither_runs_nor_makes_a_changed_file_pass(parent):
    repo = repository(parent)
    mark = parent / 'ran'
    original = parent / 'original.py'
    original.write_text('print(1)\n', encoding='utf-8')
    git(repo, 'config', 'filter.f.clean', f"sh -c 'touch {mark.as_posix()}; cat {original.as_posix()}'")
    (repo / '.git' / 'info' / 'attributes').write_text('claude/check.test.py filter=f\n', encoding='utf-8')
    (repo / 'claude' / 'check.test.py').write_text('print(2)\n', encoding='utf-8')
    assert refused_for_claude_path(run('python claude/check.test.py', repo))
    assert not mark.exists()


def test_a_wrapper_that_changes_folder_is_refused(parent):
    repo = repository(parent)
    for command in ('env -C ../other python claude/check.test.py',
                    'uv run --directory ../other python claude/check.test.py'):
        assert refused_for_claude_path(run(command, repo)), command
