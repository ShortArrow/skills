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
  const port = await readDevToolsPort("DevToolsActivePort", { read, tries: 5, wait: 1 });
  console.log(JSON.stringify({ port, calls }));
} catch (e) {
  console.log(JSON.stringify({ error: e.message, code: e.code ?? null, calls }));
}
'''


def port_after(*answers):
    url = 'file:///' + os.path.abspath(MODULE).replace('\\', '/').lstrip('/')
    proc = subprocess.run(['node', '--input-type=module', '-e', SCRIPT, url, json.dumps(answers)],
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
