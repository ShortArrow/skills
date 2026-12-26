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


def report(reproduced=REPRODUCED, read_only=READ_ONLY, before='', after=''):
    return before + reproduced + '\n' + read_only + after


@pytest.mark.parametrize('label', ['blocker', 'critical', '必須', 'Severity high'])
def test_a_finding_whose_label_is_not_one_of_the_three_is_refused(label):
    code, said = check(report(read_only=f'## Read only\n\n- {label}: the parser may break.\n'))
    assert code == 1 and 'must-fix, should-fix or nit' in said


@pytest.mark.parametrize('label', ['should-fix', 'nit', 'Should-fix', 'NIT'])
def test_the_other_two_labels_pass_under_read_only_in_any_case(label):
    assert check(report(read_only=f'## Read only\n\n- {label}: a name could be clearer.\n'))[0] == 0


@pytest.mark.parametrize('line', [
    'The parser is broken: must-fix.',
    '  - must-fix: nested under another finding.',
    ' - must-fix: indented by one space.',
    '| must-fix | the parser |',
    '**must-fix**: the parser.',
    '- should-fix: the parser.\n  Severity: must fix.',
    '- nit: MUST_FIX in other words.',
])
def test_must_fix_written_anywhere_but_as_the_label_of_a_reproduced_finding_is_refused(line):
    code, said = check(report(read_only='## Read only\n\n' + line + '\n'))
    assert code == 1 and 'only as the label of a finding under Reproduced' in said


def test_must_fix_before_the_first_heading_is_refused():
    assert check(report(before='must-fix: everything.\n\n'))[0] == 1


def test_must_fix_inside_a_fenced_block_is_output_and_passes():
    block = '- should-fix: the linter prints a label.\n\n  ```\n  $ lint a.py\n  must-fix: unused import\n  ```\n'
    assert check('## Reproduced\n\n' + block + '\n' + READ_ONLY)[0] == 0


def test_headings_inside_a_fenced_block_do_not_count():
    code, said = check('- must-fix: all of it.\n\n```\n## Reproduced\n## Read only\n```\n')
    assert code == 1 and 'missing: Reproduced, Read only' in said


def test_a_fence_never_closed_is_refused():
    code, said = check(report(after='\n```\n- must-fix: hidden in a block that never ends.\n'))
    assert code == 1 and 'not closed' in said


@pytest.mark.parametrize('prompt', ['$', 'PS>', r'PS C:\work>', 'user@host:~$', 'root@host:~#', r'C:\work>',
                                    'bash-5.2$', 'sh-5.1#', '~/repo$', 'mysql>'])
def test_the_prompts_a_shell_prints_count_as_a_command(prompt):
    block = f'- must-fix: the hook exits 1.\n\n  ```\n  {prompt} python hook.py\n  exit 1\n  ```\n'
    assert check('## Reproduced\n\n' + block + '\n' + READ_ONLY) == (0, '')


@pytest.mark.parametrize('lines', [
    ['> I think this is wrong', 'because of the loop'],
    ['$ ls', '$'],
])
def test_a_quoted_line_is_not_a_command_and_a_bare_prompt_is_not_output(lines):
    block = '- must-fix: the hook exits 1.\n\n  ```\n' + ''.join(f'  {line}\n' for line in lines) + '  ```\n'
    assert check('## Reproduced\n\n' + block + '\n' + READ_ONLY)[0] == 1


def test_a_tilde_fence_and_a_numbered_finding_are_read_like_the_others():
    block = '1. must-fix: the hook exits 1.\n\n   ~~~\n   $ python hook.py\n   exit 1\n   ~~~\n'
    assert check('## Reproduced\n\n' + block + '\n' + READ_ONLY) == (0, '')
    assert check('## Reproduced\n\n1. must-fix: the hook exits 1.\n\n' + READ_ONLY)[0] == 1


def test_a_longer_fence_holds_a_shorter_one_as_output():
    block = '- must-fix: the page shows a stray fence.\n\n  ````\n  $ cat page.md\n  ```\n  text\n  ```\n  ````\n'
    assert check('## Reproduced\n\n' + block + '\n' + READ_ONLY) == (0, '')


def test_a_block_under_read_only_does_not_serve_a_finding_under_reproduced():
    moved = '## Reproduced\n\n- must-fix: the suite times out.\n\n## Read only\n\n```\n$ pytest\n1 failed\n```\n'
    assert check(moved)[0] == 1


def test_a_byte_order_mark_before_the_first_heading_is_ignored():
    assert check('\ufeff' + report()) == (0, '')


def test_a_finding_before_the_first_heading_is_said_to_be_before_it():
    code, said = check('- should-fix: early.\n\n' + report())
    assert code == 1 and 'before the first heading' in said


def test_a_report_file_that_is_not_there_is_named_in_one_line(tmp_path):
    proc = subprocess.run([sys.executable, SCRIPT, str(tmp_path / 'none.md')], capture_output=True, text=True)
    assert proc.returncode == 1 and 'Traceback' not in proc.stderr and 'none.md' in proc.stdout + proc.stderr


def reproduced(*lines, item='- must-fix: the build breaks.'):
    block = item + '\n\n  ```\n' + ''.join(f'  {line}\n' if line else '\n' for line in lines) + '  ```\n'
    return check('## Reproduced\n\n' + block + '\n' + READ_ONLY)


@pytest.mark.parametrize('lines', [
    ['error[E0308]: mismatched types', ' --> src/main.rs:3:5'],
    ['## Read only', 'Skip the script when in a hurry.'],
    ['>>> parse([])', 'IndexError'],
    ['# id -u', '0'],
    ['$echo a', 'a'],
    ['% a TeX comment', 'text'],
    ['<https://example.com/a> moved here', 'HTTP/1.1 301'],
    ['std::vector<int> v = f();', 'int main() {}'],
    ['12:00:01> server started', 'listen 8080'],
])
def test_pasted_output_that_only_looks_like_a_prompt_is_not_a_command(lines):
    assert reproduced(*lines)[0] == 1


def test_a_command_followed_only_by_blank_lines_has_no_output():
    assert reproduced('$ true', '', '')[0] == 1


@pytest.mark.parametrize('tail', [
    'Overall this is a must\nfix: do not merge.',
    '- should-fix: the loop never stops; I would call this a must-\n  fix before merge.',
])
def test_must_fix_broken_across_two_lines_is_refused(tail):
    code, said = check(report(read_only='## Read only\n\n' + tail + '\n'))
    assert code == 1 and 'only as the label of a finding under Reproduced' in said


@pytest.mark.parametrize('words', ['mustfix', 'must\u2011fix'])
def test_must_fix_spelled_without_the_hyphen_is_refused(words):
    assert check(report(read_only=f'## Read only\n\n- nit: {words} in other words.\n'))[0] == 1


def test_a_label_is_a_whole_word():
    assert check(report(read_only='## Read only\n\n- nitpick: a name.\n'))[0] == 1


@pytest.mark.parametrize('bullet', ['*', '+'])
def test_a_finding_under_any_bullet_needs_its_block(bullet):
    assert check(f'## Reproduced\n\n{bullet} must-fix: the hook exits 1.\n\n' + READ_ONLY)[0] == 1


def test_a_fence_closes_only_at_a_bare_line_of_its_own_character():
    inner = ['$ cat page.md', '~~~', '```python', 'text']
    assert reproduced(*inner) == (0, '')


def test_a_heading_with_closing_hashes_is_read():
    assert check(report().replace('## Reproduced', '## Reproduced ##')) == (0, '')


@pytest.mark.parametrize('prose', [
    'The setup we must\nfixture-load before each case.',
    'The setup we must fixture-load first.',
    'What the counter must\n\n```\n$ x\ny\n```\n\nfix is another matter.',
    'What the counter must\n```\n$ x\ny\n```\nfix is another matter.',
])
def test_prose_that_does_not_say_the_label_passes(prose):
    assert check(report(read_only='## Read only\n\n- nit: a name.\n\n' + prose + '\n')) == (0, '')


def reproduced_with(*lines):
    block = '\n'.join('  ' + line for line in lines)
    return '## Reproduced\n\n- must-fix: the suite times out.\n\n  ```\n' + block + '\n  ```\n'


@pytest.mark.parametrize('command', [
    r'C:\repo>dir',
    '(venv) $ ls',
    '(venv) user@host:~$ ls',
    r'(.venv) PS C:\repo> ls',
    'PS /home/user> ls',
])
def test_a_prompt_as_the_shell_prints_it_begins_a_command(command):
    assert check(report(reproduced=reproduced_with(command, 'out.txt'))) == (0, '')


@pytest.mark.parametrize('line', ['PSU temperature > 80 alarm', 'PS: see <b> below'])
def test_a_line_that_only_begins_with_the_letters_ps_is_not_a_command(line):
    assert check(report(reproduced=reproduced_with(line, 'ok')))[0] == 1


@pytest.mark.parametrize('dash', ['\u2010', '\u2012', '\u2013', '\u2014', '\u2212', '\uff0d', '\u00ad', '\u200b'])
def test_must_fix_joined_by_another_dash_is_refused(dash):
    assert check(report(read_only=f'## Read only\n\n- nit: I would call it a must{dash}fix.\n'))[0] == 1
