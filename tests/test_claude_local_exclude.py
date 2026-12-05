"""Tests for hooks/claude-local-exclude.py, on temporary repositories.

    python -m pytest tests/test_claude_local_exclude.py

Claude Code's local files are kept out of git through the repository's own
info/exclude, not .gitignore, so nothing is committed to keep them out. The hook
adds only the lines that are missing, and does nothing, in silence, where there is
no work tree to keep clean or no exclude it may write.
"""
import json
import os
import stat
import subprocess
import sys

import pytest

HOOK = os.path.join(os.path.dirname(__file__), '..', 'hooks', 'claude-local-exclude.py')
LINES = ['.claude/settings.local.json', 'CLAUDE.local.md', '.claude/worktrees/']


def git(cwd, *args, check=True):
    return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.com',
                           '-c', 'commit.gpgsign=false', *args],
                          cwd=cwd, check=check, capture_output=True, text=True)


def run(cwd, payload=None):
    data = json.dumps(payload if payload is not None else
                      {'hook_event_name': 'SessionStart', 'source': 'startup', 'cwd': str(cwd)})
    return subprocess.run([sys.executable, HOOK], input=data.encode('utf-8'), capture_output=True, timeout=60)


def new_repo(path):
    path.mkdir()
    git(path, 'init', '-q', '-b', 'main')
    return path


def exclude_of(repo):
    rel = git(repo, 'rev-parse', '--git-path', 'info/exclude').stdout.strip()
    return (repo / rel) if not os.path.isabs(rel) else type(repo)(rel)


def ignored(repo, path):
    return git(repo, 'check-ignore', '-q', path, check=False).returncode == 0


def test_the_three_local_files_are_excluded_in_a_new_repository(tmp_path):
    repo = new_repo(tmp_path / 'r')
    before = exclude_of(repo).read_text(encoding='utf-8')
    proc = run(repo)
    assert proc.returncode == 0 and proc.stdout == b''
    after = exclude_of(repo).read_text(encoding='utf-8')
    assert after.startswith(before), 'what git or the user wrote stays'
    assert after[len(before):].split() == LINES
    for path in ('.claude/settings.local.json', 'CLAUDE.local.md', 'sub/CLAUDE.local.md', '.claude/worktrees/x/a.txt'):
        assert ignored(repo, path), path
    assert not ignored(repo, '.claude/settings.json'), 'the shared settings stay tracked'


def test_only_the_missing_lines_are_added_and_a_second_run_adds_none(tmp_path):
    repo = new_repo(tmp_path / 'r')
    exclude = exclude_of(repo)
    exclude.write_text('# mine\nCLAUDE.local.md', encoding='utf-8')
    run(repo)
    once = exclude.read_text(encoding='utf-8')
    assert once.splitlines() == ['# mine', 'CLAUDE.local.md', '.claude/settings.local.json', '.claude/worktrees/']
    run(repo)
    assert exclude.read_text(encoding='utf-8') == once


def test_a_worktree_writes_the_exclude_every_worktree_reads(tmp_path):
    repo = new_repo(tmp_path / 'r')
    (repo / 'a.txt').write_text('a\n', encoding='utf-8')
    git(repo, 'add', '.')
    git(repo, 'commit', '-q', '-m', 'base')
    tree = tmp_path / 'tree'
    git(repo, 'worktree', 'add', '-q', str(tree), '-b', 'side')
    run(tree)
    assert (repo / '.git' / 'info' / 'exclude').read_text(encoding='utf-8').split()[-3:] == LINES
    assert ignored(tree, 'CLAUDE.local.md') and ignored(repo, 'CLAUDE.local.md')


def test_a_missing_info_folder_is_created(tmp_path):
    repo = new_repo(tmp_path / 'r')
    exclude = exclude_of(repo)
    exclude.unlink()
    exclude.parent.rmdir()
    run(repo)
    assert exclude.read_text(encoding='utf-8').split() == LINES


def test_outside_a_repository_nothing_happens(tmp_path):
    plain = tmp_path / 'plain'
    plain.mkdir()
    proc = run(plain)
    assert proc.returncode == 0 and proc.stdout == b'' and proc.stderr == b''
    assert list(plain.iterdir()) == []


def test_a_bare_repository_is_left_alone(tmp_path):
    bare = tmp_path / 'b.git'
    git(tmp_path, 'init', '-q', '--bare', str(bare))
    exclude = bare / 'info' / 'exclude'
    before = exclude.read_bytes() if exclude.exists() else None
    proc = run(bare)
    assert proc.returncode == 0 and proc.stdout == b'' and proc.stderr == b''
    assert (exclude.read_bytes() if exclude.exists() else None) == before


def test_a_read_only_exclude_is_left_alone_in_silence(tmp_path):
    repo = new_repo(tmp_path / 'r')
    exclude = exclude_of(repo)
    before = exclude.read_bytes()
    os.chmod(exclude, stat.S_IREAD)
    try:
        if os.access(exclude, os.W_OK):
            pytest.skip('this account can write a read-only file (root)')
        proc = run(repo)
    finally:
        os.chmod(exclude, stat.S_IREAD | stat.S_IWRITE)
    assert proc.returncode == 0 and proc.stdout == b'' and proc.stderr == b''
    assert exclude.read_bytes() == before


@pytest.mark.parametrize('payload', [b'not json', b'[]', b'{"cwd": 3}', b'{}'])
def test_unreadable_input_passes_in_silence(tmp_path, payload):
    proc = subprocess.run([sys.executable, HOOK], input=payload, capture_output=True, timeout=60, cwd=tmp_path)
    assert proc.returncode == 0 and proc.stdout == b'' and proc.stderr == b''
