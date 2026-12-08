"""Tests for hooks/pr-body-check.py.

    python -m pytest tests/test_pr_body_check.py

The hook refuses a pull request body that breaks pull-request's mechanical rules. Three are
refused in every repository; the small-scale ones (a first body over 120 characters, and the
section rules where the template has headings) only where the repository gh sends to is the
user's own and GitHub records it as not a fork.

The table at the end runs the shapes a person types against the kinds of clone, and declares
for each row where gh sends the pull request. Its rules: a pull request gh sends to someone
else's repository or from a fork is never refused a small-scale rule; one the earlier rule
refused is still refused unless it goes to someone else's repository or from a fork; one to
the user's own repository that is not a fork is refused a small-scale rule; and where the
fork lookup or the user cannot be read, the earlier rule decides.
"""
import itertools
import json
import os
import subprocess
import sys

import pytest

HOOK = os.path.join(os.path.dirname(__file__), '..', 'hooks', 'pr-body-check.py')
SHA = 'c' * 40
LONG = 'This body explains every file the diff touches, one by one, and then repeats it again for good measure, padding past the limit.'
UNPINNED = 'See https://github.com/me/tool/blob/main/src/a.py#L4\n'
TEMPLATE = '## Why\n\n## When the change shows\n'


def repo(tmp_path, url='https://github.com/me/tool.git', template=None, remotes=(), config=()):
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    subprocess.run(['git', '-C', str(tmp_path), 'remote', 'add', 'origin', url], check=True)
    for name, address in remotes:
        subprocess.run(['git', '-C', str(tmp_path), 'remote', 'add', name, address], check=True)
    for key, value in config:
        subprocess.run(['git', '-C', str(tmp_path), 'config', key, value], check=True)
    if template is not None:
        (tmp_path / '.github').mkdir()
        (tmp_path / '.github' / 'pull_request_template.md').write_text(template, encoding='utf-8')
    return tmp_path


def run(command, cwd, user='me', fork='false', gh_repo=None):
    """The hook's output for a Bash call, as the client runs it.

    fork is GitHub's answer to whether the repository is a fork: 'true', 'false' or ''
    (unreadable, as offline). gh_repo is GH_REPO in the environment; None leaves it unset."""
    payload = json.dumps({'tool_name': 'Bash', 'tool_input': {'command': command}, 'cwd': str(cwd)})
    env = {k: v for k, v in os.environ.items() if k != 'GH_REPO'}
    env.update({'PR_BODY_CHECK_GH_USER': user, 'PR_BODY_CHECK_FORK': fork})
    if gh_repo is not None:
        env['GH_REPO'] = gh_repo
    proc = subprocess.run([sys.executable, HOOK], input=payload.encode('utf-8'), capture_output=True, env=env)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout) if proc.stdout.strip() else {}


def decision(out):
    return out.get('hookSpecificOutput', {}).get('permissionDecision')


def context(out):
    return out.get('hookSpecificOutput', {}).get('additionalContext', '')


# --- refused in every repository -------------------------------------------

def test_an_unpinned_blob_link_is_refused_and_a_pinned_one_passes(tmp_path):
    r = repo(tmp_path)
    bad = run("gh pr edit 3 --body 'See https://github.com/me/tool/blob/main/src/a.py#L4'", r)
    assert decision(bad) == 'deny' and 'pinned' in bad['hookSpecificOutput']['permissionDecisionReason']
    good = run(f"gh pr edit 3 --body 'See https://github.com/me/tool/blob/{SHA}/src/a.py#L4'", r)
    assert decision(good) is None


def test_a_line_broken_with_two_spaces_or_a_backslash_is_refused_outside_code(tmp_path):
    r = repo(tmp_path)
    (r / 'body.md').write_text('First line  \nsecond line\\\nthird\n', encoding='utf-8')
    assert decision(run('gh pr edit 3 --body-file body.md', r)) == 'deny'
    (r / 'code.md').write_text('Run:\n\n```sh\nmake \\\n  test\n```\n', encoding='utf-8')
    assert decision(run('gh pr edit 3 --body-file code.md', r)) is None


def test_a_verified_heading_is_refused_unless_the_template_asks_for_it(tmp_path):
    r = repo(tmp_path)
    for heading in ('## Verified', '### Confirmed', '## 検証'):
        (r / 'body.md').write_text(f'Why.\n\n{heading}\n\nIt works.\n', encoding='utf-8')
        assert decision(run('gh pr edit 3 --body-file body.md', r)) == 'deny', heading


def test_a_heading_the_repositorys_template_has_is_allowed(tmp_path):
    r = repo(tmp_path, url='https://github.com/bigorg/project.git', template='## Verification\n\n- [ ] tests\n')
    (r / 'body.md').write_text('## Verification\n\nRan the suite.\n', encoding='utf-8')
    assert decision(run('gh pr edit 3 --body-file body.md', r)) is None


# --- the small scale ---------------------------------------------------------

def test_a_short_first_body_passes_on_the_users_own_repository(tmp_path):
    r = repo(tmp_path, template=TEMPLATE)
    assert decision(run("gh pr create --draft --title t --body 'Closes #12.'", r)) is None


def test_the_full_body_put_in_with_edit_has_no_length_limit(tmp_path):
    r = repo(tmp_path)
    (r / 'body.md').write_text(LONG * 4 + '\n', encoding='utf-8')
    assert decision(run('gh pr edit 3 --body-file body.md', r)) is None


@pytest.mark.parametrize('body, refused', [
    ('## Why\n\nBecause.\n\n## Summary\n\nIt changes a.py.\n', 'a "Summary" section'),
    ('One paragraph.\n\nAnother paragraph.\n', '2 paragraphs under no heading'),
    ('## Why\n\n## When the change shows\n\nOnly on retry.\n', '"Why" has nothing under it'),
    ('Lead.\n\n## Why\n\nBecause.\n', None),
    ('One paragraph with a list:\n\n- a\n- b\n\n```sh\nrun\n```\n', None),
    ('<!-- left from the template -->\n\nOne paragraph.\n', None),
])
def test_the_template_sections_are_what_a_small_body_may_hold(tmp_path, body, refused):
    r = repo(tmp_path, template=TEMPLATE)
    (r / 'body.md').write_text(body, encoding='utf-8')
    out = run('gh pr edit 3 --body-file body.md', r)
    if refused:
        assert decision(out) == 'deny' and refused in out['hookSpecificOutput']['permissionDecisionReason']
    else:
        assert decision(out) is None


def test_where_the_scale_cannot_be_told_the_small_rules_come_as_context(tmp_path):
    r = repo(tmp_path, url='https://github.com/someone/small.git')
    out = run(f"gh pr create --draft --title t --body '{LONG}'", r)
    assert decision(out) is None and '120' in context(out)


def test_where_the_fork_lookup_fails_a_clone_of_someone_elses_sent_to_the_users_own_gets_context(tmp_path):
    """Without the fork answer, the rule before the lookup stands, and it read the owner from
    -R, upstream or origin, not from GH_REPO."""
    r = repo(tmp_path, url='https://github.com/other/proj.git')
    out = run(f"GH_REPO=me/proj gh pr create --title t --body '{LONG}'", r, fork='')
    assert decision(out) is None and '120' in context(out)


def test_the_lookups_together_stay_within_one_time_limit(monkeypatch):
    """Reading the remotes, the login and the fork lookup share one limit, so slow answers
    cannot outlast the client's hook timeout."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('pr_body_check', HOOK)
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)
    monkeypatch.delenv('PR_BODY_CHECK_GH_USER', raising=False)
    monkeypatch.delenv('PR_BODY_CHECK_FORK', raising=False)
    clock = [0.0]
    given = []

    def slow(args, timeout, **kwargs):
        given.append(timeout)
        clock[0] += timeout
        raise subprocess.TimeoutExpired(args, timeout)

    monkeypatch.setattr(hook.time, 'monotonic', lambda: clock[0])
    monkeypatch.setattr(hook.subprocess, 'run', slow)
    hook.start_clock()
    assert hook.remotes('.') == [] and hook.login() is None and hook.is_fork('me', 'proj') is None
    assert len(given) == 3 and sum(given) <= hook.LOOKUP_SECONDS


# --- what the hook cannot read -----------------------------------------------

@pytest.mark.parametrize('prefix, words', [('', '"-R" other/proj'), ('', "-R ''"), ('true;GH_REPO=other/proj ', '')])
def test_a_repository_word_the_hook_cannot_read_leaves_the_small_rules_as_context(tmp_path, prefix, words):
    r = repo(tmp_path, url='https://github.com/me/proj.git', template=TEMPLATE)
    out = run(f"{prefix}gh pr create {words} --title t --body '{LONG}'", r)
    assert decision(out) is None and '120' in context(out)


@pytest.mark.parametrize('origin, after, refused', [
    ('https://github.com/me/proj.git', 'gh repo view -R other/proj', True),
    ('https://github.com/other/proj.git', 'gh repo view -R me/proj', False),
])
def test_a_command_after_a_quoted_body_and_a_semicolon_does_not_decide_where_it_goes(tmp_path, origin, after, refused):
    r = repo(tmp_path, url=origin)
    out = run(f"gh pr create --title t --body '{LONG}'; {after}", r)
    assert (decision(out) == 'deny') == refused


@pytest.mark.parametrize('origin, after, refused', [
    ('https://github.com/me/proj.git', 'gh repo view -R other/proj', True),
    ('https://github.com/other/proj.git', 'gh repo view -R me/proj', False),
])
def test_a_command_on_the_next_line_does_not_decide_where_it_goes(tmp_path, origin, after, refused):
    r = repo(tmp_path, url=origin)
    out = run(f"gh pr create --title t --body '{LONG}' -d\n{after}", r)
    assert (decision(out) == 'deny') == refused


@pytest.mark.parametrize('suffix', ['/files', '/', '#issuecomment-1'])
def test_a_pull_request_url_copied_with_a_tab_or_an_anchor_is_where_gh_sends(tmp_path, suffix):
    r = repo(tmp_path, url='https://github.com/me/proj.git', template=TEMPLATE)
    (r / 'summary.md').write_text('## Summary\n\nIt changes a.py.\n', encoding='utf-8')
    out = run(f'gh pr edit https://github.com/other/proj/pull/3{suffix} --body-file summary.md', r)
    assert decision(out) is None


def test_a_gh_call_continued_over_lines_with_backslashes_is_read_whole(tmp_path):
    r = repo(tmp_path, url='https://github.com/me/proj.git')
    out = run(f"gh pr create \\\n  --title t \\\n  --body '{LONG}'", r)
    assert decision(out) == 'deny'


def test_a_backslash_break_inside_a_single_quoted_body_is_kept(tmp_path):
    r = repo(tmp_path, url='https://github.com/me/proj.git')
    out = run("gh pr edit 3 --body 'one\\\ntwo'", r)
    assert decision(out) == 'deny'


@pytest.mark.parametrize('words, refused', [
    ("--title \"it's\" \\\n  --body '{LONG}'", True),
    ("--body \"it's {LONG}\" \\\n  -R other/proj --title 't'", False),
])
def test_an_apostrophe_in_double_quotes_before_a_continued_line_is_not_a_single_quote(tmp_path, words, refused):
    r = repo(tmp_path, url='https://github.com/me/proj.git')
    out = run('gh pr create ' + words.format(LONG=LONG), r)
    assert (decision(out) == 'deny') == refused


@pytest.mark.parametrize('command, refused', [
    ("gh pr create \\\r\n  --title t \\\r\n  --body '{LONG}'", True),
    ("gh pr create --body '{LONG}' \\\r\n  -R other/proj", False),
    ('gh pr edit 3 --body "line\\\\\nnext"', True),
])
def test_a_continued_line_is_joined_where_the_shell_joins_it(tmp_path, command, refused):
    r = repo(tmp_path, url='https://github.com/me/proj.git')
    out = run(command.format(LONG=LONG), r)
    assert (decision(out) == 'deny') == refused


@pytest.mark.parametrize('origin, exported, refused', [
    ('https://github.com/me/proj.git', 'other/proj', False),
    ('https://github.com/other/proj.git', 'me/proj', True),
])
def test_gh_repo_exported_earlier_on_the_line_is_where_gh_sends(tmp_path, origin, exported, refused):
    r = repo(tmp_path, url=origin, template=TEMPLATE)
    out = run(f"export GH_REPO={exported} && gh pr create --title t --body '{LONG}'", r)
    assert (decision(out) == 'deny') == refused


def test_export_as_another_commands_argument_is_not_read(tmp_path):
    r = repo(tmp_path, url='https://github.com/me/proj.git')
    out = run(f"echo export GH_REPO=other/proj && gh pr create --title t --body '{LONG}'", r)
    assert decision(out) == 'deny'


def test_a_body_built_by_the_shell_gets_context_not_a_refusal(tmp_path):
    r = repo(tmp_path)
    command = "gh pr create --title t --body \"$(cat <<'EOF'\nSee https://github.com/me/tool/blob/main/a.py\nEOF\n)\""
    out = run(command, r)
    assert decision(out) is None
    assert context(out)


def test_other_commands_are_left_alone(tmp_path):
    r = repo(tmp_path)
    for command in ('gh pr view 3', 'gh pr list', 'git push', "echo 'gh pr create --body x  '"):
        assert run(command, r) == {}, command


# --- the table ---------------------------------------------------------------

MINE, THEIRS = 'https://github.com/me/proj.git', 'https://github.com/other/proj.git'

KINDS = {
    # name: (origin, other remotes, git config, user, fork answer, template, where gh sends with no repository named)
    'own': (MINE, (), (), 'me', 'false', TEMPLATE, 'own'),
    'own without a template': (MINE, (), (), 'me', 'false', None, 'own'),
    'own fork': (MINE, (), (), 'me', 'true', TEMPLATE, 'fork'),
    'own fork without a template': (MINE, (), (), 'me', 'true', None, 'fork'),
    'own, fork unknown': (MINE, (), (), 'me', '', TEMPLATE, 'unknown'),
    'own without a template, fork unknown': (MINE, (), (), 'me', '', None, 'unknown'),
    'fork with an upstream remote': (MINE, (('upstream', THEIRS),), (), 'me', 'true', None, 'other'),
    'own with a remote named github that is someone else\'s': (MINE, (('github', THEIRS),), (), 'me', 'false', None, 'other'),
    'own with upstream someone else\'s and the default on the user\'s own': (
        MINE, (('upstream', THEIRS),), (('remote.upstream.gh-resolved', 'me/proj'),), 'me', 'false', TEMPLATE, 'own'),
    'own with a default on someone else\'s': (
        MINE, (('theirs', THEIRS),), (('remote.theirs.gh-resolved', 'base'),), 'me', 'false', None, 'other'),
    'someone else\'s': (THEIRS, (), (), 'me', 'false', TEMPLATE, 'other'),
    'someone else\'s without a template': (THEIRS, (), (), 'me', 'false', None, 'other'),
    'owner untold': (MINE, (), (), '', 'false', None, 'untold'),
}

SHAPES = {
    # name: (prefix, words after gh pr <call>, GH_REPO in the environment, whose repository the line names,
    #        the owner the earlier rule read from -R as it split it, or None where it read the remotes)
    'alone': ('', '', None, None, None),
    'after git add, commit and push': ("git add . && git commit -m 'x' && git push -u origin HEAD && ", '', None, None, None),
    '-R naming the user\'s own': ('', '-R me/proj', None, 'own', 'me'),
    '--repo= naming the user\'s own': ('', '--repo=me/proj', None, 'own', 'me'),
    '-R joined to the user\'s own': ('', '-Rme/proj', None, 'own', None),
    '-R= naming the user\'s own': ('', '-R=me/proj', None, 'own', None),
    '-R naming someone else\'s': ('', '-R other/proj', None, 'other', 'other'),
    '--repo naming someone else\'s': ('', '--repo other/proj', None, 'other', 'other'),
    '-R joined to someone else\'s': ('', '-Rother/proj', None, 'other', None),
    '-R= naming someone else\'s': ('', '-R=other/proj', None, 'other', None),
    'GH_REPO on the line naming someone else\'s': ('GH_REPO=other/proj ', '', None, 'other', None),
    'GH_REPO on the line naming the user\'s own': ('GH_REPO=me/proj ', '', None, 'own', None),
    'GH_REPO in the environment naming someone else\'s': ('', '', 'other/proj', 'other', None),
    'a pull request URL of someone else\'s': ('', 'URL other', None, 'other', None),
    'a pull request URL of the user\'s own': ('', 'URL me', None, 'own', None),
    'a title naming someone else\'s pull request': ('', "--title 'Follows https://github.com/other/proj/pull/3'", None, None, None),
    'a title naming the user\'s own pull request': ('', "--title 'Follows https://github.com/me/proj/pull/3'", None, None, None),
    'a title that is someone else\'s pull request URL': ('', '--title https://github.com/other/proj/pull/3', None, None, None),
    'after a commit message with -R in it': ("git commit -m 'accept -R in the hook' && ", '', None, None, None),
    'after gh -R naming someone else\'s': ('gh issue view 5 -R other/proj && ', '', None, None, None),
    'after gh -R naming the user\'s own': ('gh issue view 5 -R me/proj && ', '', None, None, None),
    '-R naming the user\'s own, GH_REPO in the environment someone else\'s': ('', '-R me/proj', 'other/proj', 'own', 'me'),
}

UNNAMED = [s for s, shape in SHAPES.items() if shape[3] is None]

CALLS = {
    # name: (command after gh pr, whether its rule is a small-scale one)
    'long first body': (f"create --title t --body '{LONG}'", True),
    'heading the template lacks': ('edit {pr} --body-file summary.md', True),
    'unpinned link': ('edit {pr} --body-file unpinned.md', False),
}


def sends_to(kind, shape):
    """Where gh sends the row's pull request: own, fork, unknown (own, fork unreadable), other or untold."""
    named = SHAPES[shape][3]
    fork = KINDS[kind][4]
    if KINDS[kind][3] == '':
        return 'untold'
    if named == 'other':
        return 'other'
    if named == 'own':
        return {'true': 'fork', 'false': 'own', '': 'unknown'}[fork]
    return KINDS[kind][6]


def earlier_rule_refuses(kind, shape, call):
    """The rule the hook had before this one: every-scale rules everywhere, and a long first body
    where the owner from -R/--repo (read as `--repo x`, `--repo=x` or `-R x`), else the upstream
    remote, else origin, is the signed-in user, and the clone has no template."""
    origin, remotes, _, user, _, template, _ = KINDS[kind]
    if call == 'unpinned link':
        return True
    if call != 'long first body' or not user or template is not None:
        return False
    owner = SHAPES[shape][4] or dict(remotes).get('upstream', origin).split('/')[-2]
    return owner == user


ROWS = [(k, s, c) for k, s, c in itertools.product(KINDS, SHAPES, CALLS)
        if not (SHAPES[s][1].startswith('URL') and not CALLS[c][0].startswith('edit'))]


def decided(tmp_path, kind, shape, call):
    origin, remotes, config, user, fork, template, _ = KINDS[kind]
    prefix, words, gh_repo, _, _ = SHAPES[shape]
    r = repo(tmp_path, url=origin, template=template, remotes=remotes, config=config)
    (r / 'summary.md').write_text('## Summary\n\nIt changes a.py.\n', encoding='utf-8')
    (r / 'unpinned.md').write_text(UNPINNED, encoding='utf-8')
    pr = '12'
    if words.startswith('URL'):
        owner = 'me' if words.endswith('me') else 'other'
        pr, words = f'https://github.com/{owner}/proj/pull/12', ''
    sub, _, rest = CALLS[call][0].format(pr=pr).partition(' ')
    command = ' '.join(part for part in (f'{prefix}gh pr {sub}', words, rest) if part)
    return decision(run(command, r, user=user, fork=fork, gh_repo=gh_repo))


@pytest.mark.parametrize('kind, shape, call', ROWS)
def test_every_shape_on_every_kind_of_clone(tmp_path, kind, shape, call):
    got = decided(tmp_path, kind, shape, call)
    where = sends_to(kind, shape)
    if not CALLS[call][1]:
        assert got == 'deny', 'a rule refused in every repository let the body through'
    elif where in ('other', 'fork'):
        assert got != 'deny', 'a small-scale rule refused a pull request to someone else or from a fork'
    elif where == 'own' and (call == 'long first body' or KINDS[kind][5]):
        assert got == 'deny', 'a small-scale rule let a pull request to the user\'s own repository through'
    if earlier_rule_refuses(kind, shape, call) and where not in ('other', 'fork'):
        assert got == 'deny', 'the earlier rule refused this, and it goes to the user\'s own repository'
    if where in ('unknown', 'untold'):
        assert (got == 'deny') == earlier_rule_refuses(kind, shape, call)


RELEASED = {
    # (kind, shape): why gh sends it nowhere the user owns that GitHub records as not a fork
    ('own without a template', '-R joined to someone else\'s'): 'gh reads -Rother/proj as -R other/proj',
    ('own without a template', '-R= naming someone else\'s'): 'gh reads -R=other/proj as other/proj',
    ('own without a template', 'GH_REPO on the line naming someone else\'s'): 'gh reads GH_REPO before the remotes',
    ('own without a template', 'GH_REPO in the environment naming someone else\'s'): 'gh reads GH_REPO before the remotes',
    **{('own fork without a template', s): 'the clone is the user\'s fork, whose pull requests usually go to its parent'
       for s in (*UNNAMED, '-R naming the user\'s own', '--repo= naming the user\'s own',
                 'GH_REPO on the line naming the user\'s own',
                 '-R naming the user\'s own, GH_REPO in the environment someone else\'s',
                 '-R joined to the user\'s own', '-R= naming the user\'s own')},
    **{(k, s): 'gh sends to the repository the line names, someone else\'s'
       for k in ('own fork without a template', 'own without a template, fork unknown',
                 'own with a remote named github that is someone else\'s', 'own with a default on someone else\'s')
       for s in ('-R joined to someone else\'s', '-R= naming someone else\'s',
                 'GH_REPO on the line naming someone else\'s', 'GH_REPO in the environment naming someone else\'s')},
    **{(k, s): 'gh takes the default, or a remote named upstream or github, before origin'
       for k in ('own with a remote named github that is someone else\'s', 'own with a default on someone else\'s')
       for s in UNNAMED},
    **{('fork with an upstream remote', s): 'the clone is the user\'s fork; -R names the fork itself'
       for s in ('-R naming the user\'s own', '--repo= naming the user\'s own',
                 '-R naming the user\'s own, GH_REPO in the environment someone else\'s')},
}


def test_the_rows_the_earlier_rule_refused_and_this_one_lets_through_are_named():
    """Every row the earlier rule refused that goes to someone else's repository or from a fork,
    named with the reason; a row added to the table that joins them has to be named here."""
    released = {(k, s) for k, s, c in ROWS
                if CALLS[c][1] and earlier_rule_refuses(k, s, c) and sends_to(k, s) in ('other', 'fork')}
    assert released == set(RELEASED)
