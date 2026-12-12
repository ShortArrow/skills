"""Tests for how skills/interface-design/scripts/layout/layout-check.mjs reads Chrome's debugging port.

    python -m pytest tests/test_layout_port.py

Chrome writes DevToolsActivePort after the file appears, and on Windows a read while it
is still open for writing fails with EBUSY; the read is retried within the same wait.
The reader is injected, so no Chrome runs here.
"""
import json
import os
import shutil
import subprocess

import pytest

MODULE = os.path.join(os.path.dirname(__file__), '..', 'skills', 'interface-design', 'scripts', 'layout', 'layout-check.mjs')

pytestmark = pytest.mark.skipif(not shutil.which('node'), reason='needs node')

SCRIPT = r'''
const { readDevToolsPort } = await import(process.argv[1]);
const answers = JSON.parse(process.argv[2]);
let calls = 0;
const read = () => {
  const a = answers[Math.min(calls++, answers.length - 1)];
  if (a.error) { const e = new Error(a.error); e.code = a.error; throw e; }
  return a.text;
};
try {
  const exitedAfter = JSON.parse(process.argv[3] ?? "null");
  const exited = () => (exitedAfter !== null && calls >= exitedAfter.calls ? exitedAfter.exit : null);
  const options = JSON.parse(process.argv[4] ?? "null") ?? { tries: 5, wait: 1 };
  const port = await readDevToolsPort("DevToolsActivePort", { read, ...options, exited });
  console.log(JSON.stringify({ port, calls }));
} catch (e) {
  console.log(JSON.stringify({ error: e.message, code: e.code ?? null, calls }));
}
'''


def port_after(*answers, exited=None, options=None):
    """What readDevToolsPort returns or throws; exited is {'calls': n, 'exit': {...}}: Chrome has exited after n reads.

    options replaces the five tries of 1 ms the other tests give it; {'wait': 0} leaves the count at its default."""
    url = 'file:///' + os.path.abspath(MODULE).replace('\\', '/').lstrip('/')
    proc = subprocess.run(['node', '--input-type=module', '-e', SCRIPT, url, json.dumps(answers), json.dumps(exited), json.dumps(options)],
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def test_a_busy_file_is_read_again():
    out = port_after({'error': 'EBUSY'}, {'error': 'EBUSY'}, {'text': '9222\n/devtools/browser/x\n'})
    assert out == {'port': '9222', 'calls': 3}


def test_an_empty_or_unfinished_file_is_read_again():
    out = port_after({'text': ''}, {'text': '92'}, {'text': '9222\n/devtools/browser/x\n'})
    assert out == {'port': '9222', 'calls': 3}


def test_a_file_not_there_yet_is_waited_for():
    out = port_after({'error': 'ENOENT'}, {'text': '9222\n/devtools/browser/x\n'})
    assert out == {'port': '9222', 'calls': 2}


def test_a_file_that_never_settles_ends_in_the_same_error_as_before():
    out = port_after({'error': 'EBUSY'})
    assert out['error'] == 'Chrome did not open its debugging port' and out['calls'] == 5


def test_any_other_read_error_is_not_retried():
    out = port_after({'error': 'EACCES'})
    assert out == {'error': 'EACCES', 'code': 'EACCES', 'calls': 1}


def test_chrome_that_exits_before_writing_the_port_is_reported_with_its_exit_and_output():
    exit_info = {'code': 1, 'signal': None, 'output': 'No usable sandbox!'}
    out = port_after({'error': 'ENOENT'}, exited={'calls': 2, 'exit': exit_info})
    assert out['calls'] == 2
    assert 'exited' in out['error'] and 'code 1' in out['error'] and 'No usable sandbox!' in out['error']


def test_a_chrome_still_running_is_waited_for_past_150_reads():
    slow = [{'error': 'ENOENT'}] * 200 + [{'text': '9222\n/devtools/browser/x\n'}]
    assert port_after(*slow, options={'wait': 0}) == {'port': '9222', 'calls': 201}
