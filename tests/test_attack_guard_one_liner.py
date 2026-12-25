"""attack-guard refuses a one-liner that puts four kinds of structure on one line, and hands it
back to be written as a script; a single command with one long argument passes, however long.

    python -m pytest tests/test_attack_guard_one_liner.py

The kinds are counted, not their number: commands joined with ;, &&, || or a newline (a join
after cd does not count), a pipe, a heredoc, code handed to an interpreter inline (python -c,
node -e, bash -c, pwsh -Command, cmd /c), and a loop (for, while, until, foreach,
ForEach-Object). The shapes below are taken from calls recorded on a working machine, with
their paths, names and texts replaced.
"""
import os
import subprocess
import sys
import json

import pytest

ROOT = os.path.join(os.path.dirname(__file__), '..')
SCRIPT = os.path.join(ROOT, 'plugins', 'attack-guard', 'hooks', 'attack-guard.py')
LONG = 'Review the change in the worktree; run the tests && report | what failed, ' * 30

REFUSE = [
    ('Bash', 'cd repo && git status --short | head; for f in $(git ls-files); do '
             'python -c "import sys; print(sys.argv[1])" "$f"; done'),
    ('Bash', "python - <<'EOF'\nprint(1)\nEOF\ngit diff | head\nfor p in a b; do echo $p; done"),
    ('Bash', 'cd ui-test\nfor x in $(ls -d node_modules/*); do '
             'echo "$(node -p "require(\'./$x/package.json\').version"): $(ls $x/out | tr \'\\n\' \' \')"; done'),
    ('PowerShell', 'Get-ChildItem *.md | ForEach-Object { pwsh -Command "Get-Content $_" }; git status'),
]

PASS = [
    ('Bash', f'herdr agent prompt w1:p1 "{LONG}"'),
    ('Bash', f'record-tool verify-record --note "{LONG}"'),
    ('Bash', f'gh pr create --draft --title "fix: one thing" --body "{LONG}"'),
    ('PowerShell', f'gh pr create --draft --title "fix: one thing" --body "{LONG}"'),
    ('Bash', "cat > tools/check.py <<'EOF'\nimport sys\nfor a in sys.argv:\n    print(a)\nEOF\npython tools/check.py a b"),
    ('Bash', 'cd repo && git status --short | head -5 && git log -3 --oneline | cut -c1-80'),
    ('Bash', 'git diff | head; for f in a b; do echo $f; done'),
    ('Bash', 'python -c "print(1)" | head; git status'),
]


def run(tool, command, setting):
    env = {k: v for k, v in os.environ.items() if not k.startswith('ATTACK_GUARD')}
    env['ATTACK_GUARD'] = setting
    payload = {'tool_name': tool, 'tool_input': {'command': command}, 'cwd': ROOT}
    proc = subprocess.run([sys.executable, SCRIPT], input=json.dumps(payload).encode('utf-8'),
                          capture_output=True, env=env, timeout=30)
    assert proc.returncode == 0, proc.stderr
    out = proc.stdout.decode('utf-8').strip()
    return json.loads(out)['hookSpecificOutput'] if out else None


@pytest.mark.parametrize('tool, command', REFUSE)
@pytest.mark.parametrize('setting', ['ask', 'deny'])
def test_four_kinds_on_one_line_are_refused_on_every_machine(tool, command, setting):
    out = run(tool, command, setting)
    assert out and out['permissionDecision'] == 'deny'
    assert 'one-liner' in out['permissionDecisionReason']


@pytest.mark.parametrize('tool, command', PASS)
def test_a_long_argument_or_fewer_kinds_pass(tool, command):
    assert run(tool, command, 'deny') is None


def test_the_reason_names_the_kinds_and_where_the_script_goes():
    reason = run(*REFUSE[0], 'ask')['permissionDecisionReason']
    for kind in ('つなぎ', 'パイプ', 'インラインのコード', 'ループ'):
        assert kind in reason
    assert 'tools/' in reason
    assert 'claude を含む' in reason
