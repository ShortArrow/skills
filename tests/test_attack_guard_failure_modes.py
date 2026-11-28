"""attack-guard refuses the call, with a reason, when the guard itself is broken.

    python -m pytest tests/test_attack_guard_failure_modes.py

A guard that gives no verdict when it breaks lets every call through: Claude Code treats a
hook's exit 0 with no output, and any exit other than 0 or 2, as no decision. So each way the
hook can break is refused here, and the reason says the guard is broken and how the user
takes it out. Each case runs the command marketplace.json wires for PreToolUse:Bash, through
the bash Claude Code runs hooks with, against a copy of the plugin folder broken in one way.
"""
import json
import os
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
MARKETPLACE = os.path.join(ROOT, '.claude-plugin', 'marketplace.json')
GIT_BASH = os.path.join(os.environ.get('ProgramFiles', 'C:/Program Files'), 'Git', 'bin', 'bash.exe')
HARMLESS = {'tool_name': 'Bash', 'tool_input': {'command': 'git status'}}
DISABLE = 'claude plugin disable attack-guard@shortarrow-skills'


def shell():
    git_bash = os.environ.get('CLAUDE_CODE_GIT_BASH_PATH') or GIT_BASH
    return git_bash if os.name == 'nt' and os.path.exists(git_bash) else shutil.which('bash')


def wired():
    with open(MARKETPLACE, encoding='utf-8') as f:
        guard = next(p for p in json.load(f)['plugins'] if p['name'] == 'attack-guard')
    return [(g['matcher'], h) for g in guard['hooks']['PreToolUse'] for h in g['hooks']]


def plugin_copy(tmp_path):
    folder = tmp_path / 'attack-guard'
    shutil.copytree(os.path.join(ROOT, 'plugins', 'attack-guard'), folder)
    return folder


def run(folder, stdin, path=None):
    command = next(h['command'] for m, h in wired() if m == 'Bash')
    env = {k: v for k, v in os.environ.items() if not k.startswith('ATTACK_GUARD')}
    env.update(CLAUDE_PLUGIN_ROOT=str(folder).replace('\\', '/'), ATTACK_GUARD='ask')
    if path is not None:
        env['PATH'] = path
    out = subprocess.run([shell(), '-c', command], input=stdin.encode('utf-8'), env=env, capture_output=True)
    return out.returncode, out.stdout.decode('utf-8', 'replace').strip()


def assert_refused_as_broken(code, stdout):
    assert code == 0, (code, stdout)
    verdict = json.loads(stdout)['hookSpecificOutput']
    reason = verdict['permissionDecisionReason']
    assert verdict['permissionDecision'] == 'deny', verdict
    assert 'attack-guard 自体が壊れて' in reason and DISABLE in reason and '/reload-plugins' in reason, reason


def test_a_working_guard_lets_a_harmless_command_through(tmp_path):
    assert run(plugin_copy(tmp_path), json.dumps(HARMLESS)) == (0, '')


def test_stdin_that_is_not_json_is_refused(tmp_path):
    assert_refused_as_broken(*run(plugin_copy(tmp_path), 'git status'))


def test_input_without_tool_input_is_refused(tmp_path):
    assert_refused_as_broken(*run(plugin_copy(tmp_path), json.dumps({'tool_name': 'Bash'})))


def test_a_table_that_does_not_load_is_refused(tmp_path):
    folder = plugin_copy(tmp_path)
    (folder / 'hooks' / 'attack-techniques.json').write_text('{ not json', encoding='utf-8')
    assert_refused_as_broken(*run(folder, json.dumps(HARMLESS)))


def test_an_exception_while_matching_is_refused(tmp_path):
    folder = plugin_copy(tmp_path)
    table_path = folder / 'hooks' / 'attack-techniques.json'
    table = json.loads(table_path.read_text(encoding='utf-8'))
    del table['rules'][1]['commands']
    table_path.write_text(json.dumps(table), encoding='utf-8')
    assert_refused_as_broken(*run(folder, json.dumps(HARMLESS)))


def test_a_script_that_does_not_start_is_refused(tmp_path):
    folder = plugin_copy(tmp_path)
    (folder / 'hooks' / 'attack-guard.py').write_text('this is not python\n', encoding='utf-8')
    assert_refused_as_broken(*run(folder, json.dumps(HARMLESS)))


def test_a_missing_script_is_refused(tmp_path):
    folder = plugin_copy(tmp_path)
    (folder / 'hooks' / 'attack-guard.py').unlink()
    assert_refused_as_broken(*run(folder, json.dumps(HARMLESS)))


def test_no_python_is_refused(tmp_path):
    """A PATH with the shell and the tools the launcher uses, and no Python; Git Bash finds its own."""
    bare = tmp_path / 'bin'
    bare.mkdir()
    if os.name != 'nt':
        for tool in ('bash', 'basename', 'dirname'):
            os.symlink(shutil.which(tool), bare / tool)
    assert_refused_as_broken(*run(plugin_copy(tmp_path), json.dumps(HARMLESS), path=str(bare)))


def test_a_failure_the_scripts_cannot_report_blocks_too():
    """A timeout, or bash missing, leaves no output to read; onFailure makes Claude Code block it."""
    for matcher, hook in wired():
        assert hook.get('onFailure') == 'block', matcher
        assert not hook['command'].rstrip().endswith('|| true'), 'a guard must not turn its own failure into a pass'
