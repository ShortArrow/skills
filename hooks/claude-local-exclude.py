"""SessionStart hook: keep Claude Code's local files out of git through info/exclude.

    python claude-local-exclude.py < hook-input.json

Claude Code writes files that belong to one machine into the repository it works in:
.claude/settings.local.json, CLAUDE.local.md and the worktrees under .claude/worktrees/.
A .gitignore line to hide them would itself be committed for everyone, so the lines go
into the repository's own exclude, the file `git rev-parse --git-path info/exclude`
names; a worktree gets the main repository's, which every worktree reads.

Only the lines missing from that file are added, after what is already there. A
directory that is not in a work tree (no repository, a bare one), an exclude that
cannot be read or written, and input that does not parse pass in silence: the hook
keeps a repository tidy, it does not gate the session.
"""
import json
import os
import subprocess
import sys

LINES = ('.claude/settings.local.json', 'CLAUDE.local.md', '.claude/worktrees/')


def git(cwd, *args):
    proc = subprocess.run(('git',) + args, cwd=cwd, capture_output=True, text=True, timeout=10)
    return proc.stdout.strip() if proc.returncode == 0 else None


def exclude_path(cwd):
    """The exclude file of the work tree at cwd, or None when cwd is in no work tree."""
    if git(cwd, 'rev-parse', '--is-inside-work-tree') != 'true':
        return None
    path = git(cwd, 'rev-parse', '--git-path', 'info/exclude')
    return os.path.join(cwd, path) if path else None


def add_missing(path):
    try:
        with open(path, encoding='utf-8') as f:
            text = f.read()
    except FileNotFoundError:
        text = ''
    present = {line.strip() for line in text.splitlines()}
    missing = [line for line in LINES if line not in present]
    if not missing:
        return
    prefix = '' if not text or text.endswith('\n') else '\n'
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'a', encoding='utf-8', newline='\n') as f:
        f.write(prefix + '\n'.join(missing) + '\n')


def main():
    try:
        data = json.loads(sys.stdin.buffer.read().decode('utf-8'))
        cwd = data.get('cwd') if isinstance(data, dict) else None
        if not isinstance(cwd, str) or not os.path.isdir(cwd):
            return
        path = exclude_path(cwd)
        if path:
            add_missing(path)
    except (ValueError, OSError, UnicodeError, subprocess.SubprocessError):
        return


if __name__ == '__main__':
    main()
