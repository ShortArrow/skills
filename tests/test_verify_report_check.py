"""Tests for skills/adversarial-verify/scripts/check-report.py, written before the script exists.

    python -m pytest tests/test_verify_report_check.py

A verifier's report lists its findings under two headings, Reproduced and Read only. The
check refuses a finding under Reproduced that carries no command with its output, and a
must-fix finding under Read only: a finding nobody ran is not a reason to stop the work.
"""
import os
import subprocess
import sys

import pytest

SCRIPT = os.path.join(os.path.dirname(__file__), '..', 'skills', 'adversarial-verify', 'scripts', 'check-report.py')

REPRODUCED = '''## Reproduced

- must-fix: the suite times out on the second file.

  ```
  $ python -m pytest tests/test_a.py
  1 failed in 600.01s
  ```
'''
READ_ONLY = '''## Read only

- should-fix: the docstring says seconds where the code takes milliseconds.
'''


def check(report):
    """(exit code, what the check printed) for a report given on standard input."""
    proc = subprocess.run([sys.executable, SCRIPT, '-'], input=report.encode('utf-8'), capture_output=True)
    return proc.returncode, (proc.stdout + proc.stderr).decode('utf-8')


def test_a_report_with_a_reproduced_must_fix_and_a_read_only_should_fix_passes():
    assert check(REPRODUCED + '\n' + READ_ONLY) == (0, '')


def test_a_report_with_no_findings_under_either_heading_passes():
    assert check('## Reproduced\n\nNone.\n\n## Read only\n\nNone.\n')[0] == 0


def test_a_must_fix_under_read_only_is_refused_and_named():
    code, said = check(REPRODUCED + '\n## Read only\n\n- must-fix: the parser may break on empty input.\n')
    assert code == 1 and 'the parser may break on empty input' in said and 'Read only' in said


@pytest.mark.parametrize('block', [
    '',
    '  ```\n  1 failed in 600.01s\n  ```\n',
    '  ```\n  $ python -m pytest tests/test_a.py\n  ```\n',
])
def test_a_reproduced_finding_without_a_command_and_its_output_is_refused(block):
    code, said = check('## Reproduced\n\n- must-fix: the suite times out.\n\n' + block + '\n' + READ_ONLY)
    assert code == 1 and 'the suite times out' in said


def test_each_reproduced_finding_needs_its_own_command_and_output():
    second = '- should-fix: the retry count is off by one.\n'
    code, said = check(REPRODUCED + '\n' + second + '\n' + READ_ONLY)
    assert code == 1 and 'the retry count is off by one' in said and 'times out' not in said


def test_a_powershell_prompt_counts_as_a_command():
    report = '## Reproduced\n\n- must-fix: the hook exits 1.\n\n  ```\n  PS> python hook.py\n  exit 1\n  ```\n\n' + READ_ONLY
    assert check(report)[0] == 0


def test_a_report_without_the_two_headings_is_refused():
    code, said = check('The fix looks wrong: must-fix.\n')
    assert code == 1 and 'Reproduced' in said and 'Read only' in said


def test_a_finding_under_any_other_heading_is_refused():
    code, said = check(REPRODUCED + '\n' + READ_ONLY + '\n## Other\n\n- must-fix: something else.\n')
    assert code == 1 and 'something else' in said


def test_the_report_is_read_from_a_file_named_on_the_command_line(tmp_path):
    path = tmp_path / 'report.md'
    path.write_text(REPRODUCED + '\n' + READ_ONLY, encoding='utf-8')
    assert subprocess.run([sys.executable, SCRIPT, str(path)], capture_output=True).returncode == 0


def test_the_example_report_in_the_skill_passes():
    skill = os.path.join(os.path.dirname(SCRIPT), '..', 'SKILL.md')
    with open(skill, encoding='utf-8') as handle:
        example = handle.read().split('~~~~')[1]
    assert '## Reproduced' in example and check(example) == (0, '')
