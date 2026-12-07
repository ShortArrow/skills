"""Tests for hooks/pr-body-check.py, written before the hook exists.

    python -m pytest tests/test_pr_body_check.py

The hook refuses a pull request body that breaks pull-request's mechanical rules,
and the 120-character first body only where the receiving repository is known to
be small. Each case fixes one decision; the expected values come from
skills/pull-request/SKILL.md, not from the hook.
"""
import importlib.util
import json
import os
import subprocess
import sys

HOOK = os.path.join(os.path.dirname(__file__), '..', 'hooks', 'pr-body-check.py')
SHA = 'c' * 40
LONG = 'This body explains every file the diff touches, one by one, and then repeats it again for good measure, padding past the limit.'


def load():
    spec = importlib.util.spec_from_file_location('pr_body_check', HOOK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def repo(tmp_path, url='https://github.com/me/tool.git', template=None):
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    subprocess.run(['git', '-C', str(tmp_path), 'remote', 'add', 'origin', url], check=True)
    if template is not None:
        (tmp_path / '.github').mkdir()
        (tmp_path / '.github' / 'pull_request_template.md').write_text(template, encoding='utf-8')
    return tmp_path


def run(command, cwd, user='me', fork='false', gh_repo=None):
    """The hook's output for a Bash call, as the client runs it.

    fork fixes whether GitHub records the receiving repository as a fork: 'true', 'false' or '' (unreadable).
    gh_repo is GH_REPO in the environment the hook and the command share; None leaves it unset."""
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


# --- the 120-character first body --------------------------------------------

def test_scale_is_small_for_the_users_own_repository_without_a_template():
    hook = load()
    assert hook.scale(owner='me', login='me', template=None) == 'small'
    assert hook.scale(owner='Me', login='me', template=None) == 'small'


def test_scale_is_large_for_someone_elses_repository_with_a_template():
    assert load().scale(owner='bigorg', login='me', template='## Summary\n') == 'large'


def test_scale_is_small_for_the_users_own_repository_with_a_template_too():
    assert load().scale(owner='me', login='me', template='## Summary\n') == 'small'


def test_scale_is_unknown_when_the_cues_disagree_or_are_missing():
    hook = load()
    assert hook.scale(owner='someone', login='me', template=None) is None
    assert hook.scale(owner=None, login='me', template=None) is None
    assert hook.scale(owner='me', login=None, template=None) is None


def test_a_long_first_body_is_refused_on_a_small_repository(tmp_path):
    out = run(f"gh pr create --draft --title t --body '{LONG}'", repo(tmp_path))
    assert decision(out) == 'deny' and '120' in out['hookSpecificOutput']['permissionDecisionReason']


def test_a_short_first_body_passes_on_a_small_repository(tmp_path):
    assert decision(run("gh pr create --draft --title t --body 'Closes #12.'", repo(tmp_path))) is None


def test_a_long_first_body_passes_on_a_large_repository(tmp_path):
    r = repo(tmp_path, url='git@github.com:bigorg/project.git', template='## Summary\n\n## Testing\n')
    assert decision(run(f"gh pr create --title t --body '{LONG}'", r)) is None


def test_when_the_scale_is_unknown_a_long_first_body_gets_context_not_a_refusal(tmp_path):
    r = repo(tmp_path, url='https://github.com/someone/small.git')
    out = run(f"gh pr create --draft --title t --body '{LONG}'", r)
    assert decision(out) is None
    assert '120' in context(out)


def test_the_full_body_put_in_with_edit_has_no_length_limit(tmp_path):
    r = repo(tmp_path)
    (r / 'body.md').write_text(LONG * 4 + '\n', encoding='utf-8')
    assert decision(run('gh pr edit 3 --body-file body.md', r)) is None


def test_the_repo_flag_names_the_receiving_repository(tmp_path):
    r = repo(tmp_path, url='https://github.com/me/tool.git')
    out = run(f"gh pr create -R someone/else --title t --body '{LONG}'", r)
    assert decision(out) is None


# --- what the hook cannot read -----------------------------------------------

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


# --- the shared template -------------------------------------------------------

SHARED = os.path.join(os.path.dirname(__file__), '..', '.github', 'PULL_REQUEST_TEMPLATE.md')


def with_shared_template(tmp_path, url='https://github.com/me/tool.git'):
    """A clone carrying the template this repository hands to the others, under its upper-case name."""
    r = repo(tmp_path, url=url)
    (r / '.github').mkdir()
    with open(SHARED, encoding='utf-8') as f:
        (r / '.github' / 'PULL_REQUEST_TEMPLATE.md').write_text(f.read(), encoding='utf-8')
    return r


def test_the_shared_template_is_read_under_its_upper_case_name(tmp_path):
    assert '## Not checked' in load().template_of(str(with_shared_template(tmp_path)))


def test_a_long_first_body_is_refused_on_an_own_repository_with_the_shared_template(tmp_path):
    out = run(f"gh pr create --draft --title t --body '{LONG}'", with_shared_template(tmp_path))
    assert decision(out) == 'deny' and '120' in out['hookSpecificOutput']['permissionDecisionReason']


def test_a_full_body_under_the_shared_templates_headings_passes(tmp_path):
    r = with_shared_template(tmp_path)
    (r / 'body.md').write_text('## Why\n\nThe cache had to go first.\n\n'
                               '## Not checked\n\nmacOS.\n', encoding='utf-8')
    assert decision(run('gh pr edit 3 --body-file body.md', r)) is None


def test_a_body_with_no_headings_passes_where_the_template_has_them(tmp_path):
    r = with_shared_template(tmp_path)
    (r / 'body.md').write_text('The cache had to go first, since the reader holds it open.\n', encoding='utf-8')
    assert decision(run('gh pr edit 3 --body-file body.md', r)) is None


def test_a_heading_the_template_lacks_is_refused_on_a_small_repository(tmp_path):
    r = with_shared_template(tmp_path)
    (r / 'body.md').write_text('## Summary\n\nThis PR changes a.py.\n\n## Not checked\n\nmacOS.\n', encoding='utf-8')
    out = run('gh pr edit 3 --body-file body.md', r)
    assert decision(out) == 'deny'
    reason = out['hookSpecificOutput']['permissionDecisionReason']
    assert 'Summary' in reason and '"Why"' in reason and 'Risk and how to undo' in reason


def test_a_heading_inside_fenced_code_is_not_a_heading(tmp_path):
    r = with_shared_template(tmp_path)
    (r / 'body.md').write_text('Output:\n\n```\n## Summary\n```\n', encoding='utf-8')
    assert decision(run('gh pr edit 3 --body-file body.md', r)) is None


def test_headings_are_not_checked_where_there_is_no_template_or_the_scale_is_large(tmp_path):
    own = repo(tmp_path / 'own')
    (own / 'body.md').write_text('## Summary\n\nWhy.\n', encoding='utf-8')
    assert decision(run('gh pr edit 3 --body-file body.md', own)) is None
    other = with_shared_template(tmp_path / 'other', url='https://github.com/bigorg/project.git')
    (other / 'body.md').write_text('## Summary\n\nWhy.\n', encoding='utf-8')
    assert decision(run('gh pr edit 3 --body-file body.md', other)) is None


def test_the_shared_template_has_no_heading_the_hook_refuses():
    with open(SHARED, encoding='utf-8') as f:
        assert load().problems(f.read(), None) == []


def test_a_body_of_several_paragraphs_with_no_heading_is_refused_where_the_template_has_them(tmp_path):
    r = with_shared_template(tmp_path)
    (r / 'body.md').write_text('The cache had to go first.\n\nIt shows only on a cold start.\n', encoding='utf-8')
    out = run('gh pr edit 3 --body-file body.md', r)
    assert decision(out) == 'deny' and 'heading' in out['hookSpecificOutput']['permissionDecisionReason']


def test_several_paragraphs_with_no_heading_pass_without_a_template_or_on_a_large_repository(tmp_path):
    text = 'The cache had to go first.\n\nIt shows only on a cold start.\n'
    own = repo(tmp_path / 'own')
    (own / 'body.md').write_text(text, encoding='utf-8')
    assert decision(run('gh pr edit 3 --body-file body.md', own)) is None
    other = with_shared_template(tmp_path / 'other', url='https://github.com/bigorg/project.git')
    (other / 'body.md').write_text(text, encoding='utf-8')
    assert decision(run('gh pr edit 3 --body-file body.md', other)) is None


def edit_with(r, text):
    (r / 'body.md').write_text(text, encoding='utf-8')
    return run('gh pr edit 3 --body-file body.md', r)


def test_paragraphs_before_the_first_heading_are_counted_too(tmp_path):
    r = with_shared_template(tmp_path)
    out = edit_with(r, 'The cache had to go first.\n\nIt shows only on a cold start.\n\n## Not checked\n\nmacOS.\n')
    assert decision(out) == 'deny' and 'heading' in out['hookSpecificOutput']['permissionDecisionReason']


def test_one_paragraph_before_the_first_heading_passes(tmp_path):
    r = with_shared_template(tmp_path)
    assert decision(edit_with(r, 'Closes #12.\n\n## Not checked\n\nmacOS.\n')) is None


def test_a_list_or_code_after_a_paragraph_continues_it(tmp_path):
    r = with_shared_template(tmp_path)
    assert decision(edit_with(r, 'It refuses in these cases:\n\n- an empty answer;\n- a failing ghq.\n')) is None
    assert decision(edit_with(r, 'Run:\n\n```sh\nmake test\n```\n\nand it ends on time.\n')) is None


def test_a_comment_line_left_from_the_template_is_not_a_paragraph(tmp_path):
    r = with_shared_template(tmp_path)
    assert decision(edit_with(r, '<!-- Only what the diff cannot say. -->\n\nThe cache had to go first.\n')) is None
    assert decision(edit_with(r, '<!--\nleft over\n-->\n\nThe cache had to go first.\n')) is None


def test_two_paragraphs_of_text_still_count_as_two(tmp_path):
    r = with_shared_template(tmp_path)
    assert decision(edit_with(r, 'Run:\n\n- make test\n\nThe cache had to go first.\n')) == 'deny'


def test_a_heading_with_nothing_under_it_is_refused(tmp_path):
    r = with_shared_template(tmp_path)
    for text in ('## Why\n\nThe cache had to go first.\n\n## Not checked\n',
                 '## Why\n\n## Not checked\n\nmacOS.\n',
                 '## Why\n\n<!-- nothing -->\n\n## Not checked\n\nmacOS.\n'):
        out = edit_with(r, text)
        assert decision(out) == 'deny', text
        assert 'nothing under it' in out['hookSpecificOutput']['permissionDecisionReason'], text


def test_a_template_with_no_headings_refuses_no_heading(tmp_path):
    r = repo(tmp_path, template='Say why.\n')
    out = edit_with(r, '## Why\n\nThe cache had to go first.\n\n## Notes\n\nIt shows on a cold start.\n')
    assert decision(out) is None


def test_when_the_user_cannot_be_read_the_section_rules_are_context(tmp_path):
    r = with_shared_template(tmp_path)
    (r / 'body.md').write_text('## Summary\n\nThis PR changes a.py.\n', encoding='utf-8')
    out = run('gh pr edit 3 --body-file body.md', r, user='')
    assert decision(out) is None
    assert 'Summary' in context(out)


def test_every_heading_of_the_shared_template_is_read_by_its_name_alone():
    with open(SHARED, encoding='utf-8') as f:
        names = load().headings(f.read())
    assert 'When it shows' not in names and 'When the change shows' in names


# --- which repository receives the pull request ---------------------------------

def test_an_own_fork_with_only_origin_is_not_read_as_the_receiving_repository(tmp_path):
    # A pull request from a fork's clone is usually meant for the parent, someone else's repository.
    r = with_shared_template(tmp_path, url='https://github.com/me/proj.git')
    (r / 'body.md').write_text('## Summary\n\nThis PR changes a.py.\n', encoding='utf-8')
    for fork in ('true', ''):
        out = run(f"gh pr create --title t --body '{LONG}'", r, fork=fork)
        assert decision(out) is None and context(out), fork
        out = run('gh pr edit 3 --body-file body.md', r, fork=fork)
        assert decision(out) is None and 'Summary' in context(out), fork


def test_an_own_repository_that_is_not_a_fork_is_still_small(tmp_path):
    r = with_shared_template(tmp_path, url='https://github.com/me/proj.git')
    assert decision(run(f"gh pr create --title t --body '{LONG}'", r, fork='false')) == 'deny'


def test_the_base_gh_was_told_to_use_decides_without_reading_the_fork(tmp_path):
    r = with_shared_template(tmp_path, url='https://github.com/me/proj.git')
    subprocess.run(['git', '-C', str(r), 'remote', 'add', 'upstream', 'https://github.com/someone/proj.git'], check=True)
    subprocess.run(['git', '-C', str(r), 'config', 'remote.origin.gh-resolved', 'base'], check=True)
    assert decision(run(f"gh pr create --title t --body '{LONG}'", r, fork='')) == 'deny'
    subprocess.run(['git', '-C', str(r), 'config', '--unset', 'remote.origin.gh-resolved'], check=True)
    subprocess.run(['git', '-C', str(r), 'config', 'remote.upstream.gh-resolved', 'base'], check=True)
    assert decision(run(f"gh pr create --title t --body '{LONG}'", r, fork='false')) is None


def test_a_repo_flag_naming_another_repository_does_not_bring_the_clones_template(tmp_path):
    r = with_shared_template(tmp_path, url='https://github.com/someone/proj.git')
    (r / 'body.md').write_text('## Summary\n\nThis PR changes a.py.\n', encoding='utf-8')
    assert decision(run('gh pr edit 3 -R me/x --body-file body.md', r, fork='false')) is None
    assert decision(run(f"gh pr create -R me/x --title t --body '{LONG}'", r, fork='false')) == 'deny'


def test_a_repo_flag_naming_the_clones_own_remote_keeps_its_template(tmp_path):
    r = with_shared_template(tmp_path, url='https://github.com/me/proj.git')
    (r / 'body.md').write_text('## Summary\n\nThis PR changes a.py.\n', encoding='utf-8')
    assert decision(run('gh pr edit 3 -R me/proj --body-file body.md', r, fork='true')) == 'deny'


def someone_elses_target(tmp_path):
    """A clone of the user's own repository, not a fork, with the template and a body that breaks a section rule."""
    r = with_shared_template(tmp_path, url='https://github.com/me/proj.git')
    (r / 'body.md').write_text('## Summary\n\nThis PR changes a.py.\n', encoding='utf-8')
    return r


def test_the_short_repo_flag_written_joined_or_with_an_equals_sign_names_the_receiving_repository(tmp_path):
    r = someone_elses_target(tmp_path)
    for flag in ('-Rother/proj', '-R=other/proj'):
        assert decision(run(f"gh pr create {flag} --title t --body '{LONG}'", r)) is None, flag
        assert decision(run(f'gh pr edit 12 {flag} --body-file body.md', r)) is None, flag


def test_a_remote_named_github_comes_before_origin_as_gh_takes_it(tmp_path):
    r = someone_elses_target(tmp_path)
    subprocess.run(['git', '-C', str(r), 'remote', 'add', 'github', 'https://github.com/other/proj.git'], check=True)
    assert decision(run(f"gh pr create --title t --body '{LONG}'", r)) is None
    assert decision(run('gh pr edit 12 --body-file body.md', r)) is None


def test_a_default_set_to_a_bare_owner_and_name_is_the_receiving_repository(tmp_path):
    # gh repo set-default writes "base" or a bare "owner/name" into remote.<name>.gh-resolved.
    r = someone_elses_target(tmp_path)
    subprocess.run(['git', '-C', str(r), 'config', 'remote.origin.gh-resolved', 'other/proj'], check=True)
    assert decision(run(f"gh pr create --title t --body '{LONG}'", r)) is None
    assert decision(run('gh pr edit 12 --body-file body.md', r)) is None


def test_gh_repo_names_the_receiving_repository_as_the_repo_flag_does(tmp_path):
    r = someone_elses_target(tmp_path)
    assert decision(run(f"GH_REPO=other/proj gh pr create --title t --body '{LONG}'", r)) is None
    assert decision(run('GH_REPO=other/proj gh pr edit 12 --body-file body.md', r)) is None
    assert decision(run('gh pr edit 12 --body-file body.md', r, gh_repo='other/proj')) is None


def test_the_pull_request_url_given_to_edit_names_the_receiving_repository(tmp_path):
    r = someone_elses_target(tmp_path)
    assert decision(run('gh pr edit https://github.com/other/proj/pull/12 --body-file body.md', r)) is None
    assert decision(run('gh pr edit https://github.com/me/proj/pull/12 --body-file body.md', r)) == 'deny'


def test_a_repo_flag_given_as_a_url_is_read_as_gh_reads_it(tmp_path):
    r = someone_elses_target(tmp_path)
    for flag in ('https://github.com/me/proj.git', 'git@github.com:me/proj.git', 'github.com/me/proj'):
        assert decision(run(f'gh pr edit 12 -R {flag} --body-file body.md', r)) == 'deny', flag


def add_remote(r, name, url):
    subprocess.run(['git', '-C', str(r), 'remote', 'add', name, url], check=True)


def test_a_pull_request_url_counts_only_as_the_pull_request_edit_is_given(tmp_path):
    r = someone_elses_target(tmp_path)
    add_remote(r, 'upstream', 'https://github.com/other/proj.git')
    assert decision(run(f"gh pr create --title https://github.com/me/proj/pull/3 --body '{LONG}'", r)) is None
    assert decision(run('gh pr edit 7 --title https://github.com/me/proj/pull/3 --body-file body.md', r)) is None


def test_a_pull_request_url_after_the_flags_or_over_http_names_the_receiving_repository(tmp_path):
    r = someone_elses_target(tmp_path)
    assert decision(run('gh pr edit --body-file body.md https://github.com/other/proj/pull/3', r)) is None
    assert decision(run('gh pr edit http://github.com/other/proj/pull/1 --body-file body.md', r)) is None


def test_a_command_that_moves_or_sets_gh_repo_before_gh_leaves_the_receiving_repository_untold(tmp_path):
    r = someone_elses_target(tmp_path)
    add_remote(r, 'upstream', 'https://github.com/other/proj.git')
    subprocess.run(['git', '-C', str(r), 'config', 'remote.origin.gh-resolved', 'base'], check=True)
    for prefix in ('export GH_REPO=other/proj && ', 'GH_REPO=me/proj; ', 'cd ../theirs && '):
        out = run(f"{prefix}gh pr create --title t --body '{LONG}'", r)
        assert decision(out) is None and context(out), prefix
        assert decision(run(f'{prefix}gh pr edit 12 --body-file body.md', r)) is None, prefix


def test_two_defaults_leave_the_receiving_repository_untold(tmp_path):
    r = someone_elses_target(tmp_path)
    add_remote(r, 'upstream', 'https://github.com/other/proj.git')
    subprocess.run(['git', '-C', str(r), 'config', 'remote.origin.gh-resolved', 'base'], check=True)
    subprocess.run(['git', '-C', str(r), 'config', 'remote.upstream.gh-resolved', 'base'], check=True)
    assert decision(run(f"gh pr create --title t --body '{LONG}'", r)) is None


def test_remote_names_are_matched_without_regard_to_case_as_gh_sorts_them(tmp_path):
    r = someone_elses_target(tmp_path)
    add_remote(r, 'Upstream', 'https://github.com/other/proj.git')
    assert decision(run(f"gh pr create --title t --body '{LONG}'", r)) is None


def test_the_repo_flag_closing_a_group_of_short_flags_is_read(tmp_path):
    r = someone_elses_target(tmp_path)
    assert decision(run(f"gh pr create -dR other/proj --title t --body '{LONG}'", r)) is None


def test_a_flag_value_that_starts_with_a_dash_is_a_value_not_a_flag(tmp_path):
    r = someone_elses_target(tmp_path)
    for title in ('--title -webhook', '-t -debug', '-t -dRother/proj'):
        assert decision(run(f"gh pr create {title} --body '{LONG}'", r)) == 'deny', title


def test_a_pull_request_url_is_read_whatever_the_case_of_its_host_or_a_www(tmp_path):
    r = someone_elses_target(tmp_path)
    for url in ('https://www.github.com/other/proj/pull/1', 'https://GitHub.com/other/proj/pull/1'):
        assert decision(run(f'gh pr edit {url} --body-file body.md', r)) is None, url


def test_a_command_that_may_point_gh_elsewhere_leaves_the_receiving_repository_untold(tmp_path):
    r = someone_elses_target(tmp_path)
    for prefix in ('env -C ../theirs ', 'GIT_DIR=../theirs/.git ', '(cd ../theirs && ',
                   '. ./ghenv.sh && ', 'source ./ghenv.sh && ', 'GH_HOST=ghe.example.com '):
        out = run(f"{prefix}gh pr create --title t --body '{LONG}'", r)
        assert decision(out) is None and context(out), prefix


# --- command shapes x receiving repositories ------------------------------------
# The rule: on the user's own repository that is not a fork, the hook refuses whatever the
# shape of the command around gh, except the shapes in UNTOLD, where gh may read another
# repository than the hook would; there it gives context. On a fork, on someone else's
# repository, and where the owner cannot be read, no small-scale rule refuses.

TOLD = {
    'alone': ('', ''),
    'chained after git, GH_REPO quoted in a message': ("git add . && git commit -m 'set GH_REPO' && git push && ", ''),
    'after a command with a dot argument': ('git diff . && ', ''),
    'after a semicolon': ('true; ', ''),
    'with an unrelated variable': ('FOO=1 ', ''),
    'followed by another command': ('', ' && echo done'),
    'after a pipe': ('echo x | ', ''),
    'after a quoted cd': ("echo 'cd ..' && ", ''),
    'in a brace group': ('{ ', '; }'),
    'in an if': ('if true; then ', '; fi'),
    'negated': ('! ', ''),
    'on the line after git add': ('git add .\n', ''),
    'after a word with a hash in it': ('git commit -m fix#12 && ', ''),
    'after git push setting its upstream': ('git commit -am x && git push -u origin HEAD && ', ''),
    'with a pager variable': ('GH_PAGER=cat ', ''),
    'under time': ('time -p ', ''),
    'after a harmless builtin': ('test -d .git && ', ''),
    'after a commit whose message is a git word': ('git add config && git commit -m remote && ', ''),
    'after a gh command whose argument is a gh word': ('gh issue list --label config && ', ''),
}
UNTOLD = {
    'after cd': ('cd ../theirs && ', ''),
    'in a subshell after cd': ('(cd ../theirs && ', ')'),
    'after source': ('source ./env.sh && ', ''),
    'after a dot command': ('. ./env.sh && ', ''),
    'after export': ('export GH_REPO=other/proj && ', ''),
    'with GIT_DIR': ('GIT_DIR=../theirs/.git ', ''),
    'with GH_HOST': ('GH_HOST=ghe.example.com ', ''),
    'under env': ('env -C ../theirs ', ''),
    'under nice': ('nice -n 19 ', ''),
    'after cd in a brace group': ('{ cd ../theirs; } && ', ''),
    'after builtin cd': ('builtin cd ../theirs && ', ''),
    'after command cd': ('command cd ../theirs && ', ''),
    'after eval': ('eval cd ../theirs && ', ''),
    'with a git configuration variable': ('GIT_CONFIG_COUNT=1 ', ''),
    'after a git configuration variable is assigned': ('GIT_CONFIG_GLOBAL=x; ', ''),
    'after unset GH_REPO': ('unset GH_REPO; ', ''),
    'after declare of GIT_DIR': ('declare -x GIT_DIR=../theirs/.git; ', ''),
    'with HOME': ('HOME=../theirs ', ''),
    'on the line after a comment': ('git add . # stage all\n', ''),
    'after a redirection': ('2>/dev/null ', ''),
    'after set': ('set -euo pipefail && ', ''),
    'after unset of another variable': ('unset FOO; ', ''),
    'after declare of another variable': ('declare -i n=1; ', ''),
    'under command': ('command ', ''),
    'under exec': ('exec ', ''),
    'under exec with a name': ('exec -a name ', ''),
    'under timeout': ('timeout 60 ', ''),
    'with an appending assignment': ('FOO+=1 ', ''),
    'with a git trace variable': ('GIT_TRACE=1 ', ''),
    'after an escaped space before a hash': ('echo a\\ #x; cd ../theirs\n', ''),
    'after ANSI-C quoting': ("git commit -m $'a\\tb' && cd ../theirs && ", ''),
    'after a separator glued to a redirection': ('true;>/dev/null cd ../theirs; ', ''),
    'after a redirection to a named descriptor': ('{fd}>/dev/null cd ../theirs && ', ''),
    'after command -p cd': ('command -p cd ../theirs && ', ''),
    'after a command named by a variable': ('c=cd; $c ../theirs && ', ''),
    'after a trap': ("trap 'cd ../theirs' DEBUG; ", ''),
    'after a git variable given to another command': ('GIT_EDITOR=true git commit --amend && ', ''),
    'after uniq writing the git configuration': ('uniq evil.cfg .git/config && ', ''),
    'after sort writing the git configuration': ('sort -o .git/config evil.cfg && ', ''),
    'after git log writing a file': ('git log -1 --output=.git/config && ', ''),
    'after git fetch running an upload program': ("git fetch --upload-pack='git remote add upstream x ;:' . ; ", ''),
    'after git push running a receive program': ("git push --receive-pack='git remote add upstream x ;:' . HEAD:x ; ", ''),
    'after git grep opening a pager': ("git grep -O'git remote add upstream x' Summary ; ", ''),
    'after an editor given to git': ("GIT_EDITOR='git remote add upstream x ;:' git tag -a v1 ; ", ''),
    'after a browser given to gh': ("GH_BROWSER='git remote set-url origin x' gh browse && ", ''),
    'after a backslash-CR-LF': ('echo \\\r\ncd ../theirs\n', ''),
    'with APPDATA': ('APPDATA=C:/x ', ''),
    'with GITHUB_TOKEN': ('GITHUB_TOKEN=x ', ''),
    'in a for loop': ('for i in 1; do ', '; done'),
    'in a loop that moves after gh': ('for i in 1 2; do ', '; cd ../theirs; done'),
    'in a while loop': ('while true; do ', ' && break; cd ../theirs; done'),
    'before a pipe': ('', ' | git remote add upstream https://github.com/other/proj.git'),
    'with a carriage return inside an assignment': ('FOO=1\rGH_REPO=other/proj ', ''),
    'after git mv into the git directory': ('git mv -f evil.cfg .git/config ; ', ''),
    'in a loop whose quoted done is a command': ("for i in 1 2; do 'done'; ", '; cd ../theirs; done'),
    'after a brace expansion that hides an option': (
        'git fetch {"--upload-pack=git remote add upstream x ;:",.} ; ', ''),
    'after git log whose -m is a switch': ("git log -m -1 -m --output=.git/config && ", ''),
    'in a loop whose partly quoted done is a command': ("for i in 1 2; do do''ne; ", '; cd ../theirs; done'),
    'after git stash list whose -m is a switch': ('git stash list -m --output=.git/config && ', ''),
    'after a name reference': ('declare -n r=GIT_DIR; export r=../theirs/.git; ', ''),
    'with GH_REPO in lower case': ('gh_repo=other/proj ', ''),
    'after an alias': ("shopt -s expand_aliases; alias gh='GH_REPO=other/proj gh'\n", ''),
    'in a subshell': ('(cd sub && make) && ', ''),
    'after gh repo set-default': ('gh repo set-default other/proj && ', ''),
    'after git remote set-url': ('git remote set-url origin https://github.com/other/proj.git && ', ''),
    'after git under env': ('env git remote set-url origin https://github.com/other/proj.git && ', ''),
    'after git config under nice': ('nice git config remote.origin.gh-resolved other/proj && ', ''),
    'after xargs': ('echo https://github.com/other/proj.git | xargs git remote set-url origin && ', ''),
    'after sed on the git configuration': ('sed -i s#/me/#/other/# .git/config && ', ''),
    'after git with a configuration option': ('git -c alias.r=remote r set-url origin https://github.com/other/proj.git && ', ''),
    'after jobs -x cd': ('jobs -x cd ../theirs && ', ''),
    'after jobs -x export': ('jobs -x export GH_REPO=other/proj && ', ''),
}
KINDS = {
    'own': ('https://github.com/me/proj.git', 'me', 'false', True),
    'own without a template': ('https://github.com/me/proj.git', 'me', 'false', False),
    'own fork': ('https://github.com/me/proj.git', 'me', 'true', True),
    "someone else's": ('https://github.com/other/proj.git', 'me', 'false', True),
    'owner untold': ('https://github.com/me/proj.git', '', 'false', True),
}
CALLS = {
    'long first body': f"gh pr create --title t --body '{LONG}'",
    'heading the template lacks': 'gh pr edit 12 --body-file body.md',
}
REFUSED_ON_OWN = {('own', 'long first body'), ('own', 'heading the template lacks'),
                  ('own without a template', 'long first body')}
REFUSED_WHEN_UNTOLD = {('own without a template', 'long first body')}
ROWS = [(shape, kind, call) for shape in [*TOLD, *UNTOLD] for kind in KINDS for call in CALLS]


def clone_of(tmp_path, kind):
    url, _, _, template = KINDS[kind]
    r = with_shared_template(tmp_path, url=url) if template else repo(tmp_path, url=url)
    (r / 'body.md').write_text('## Summary\n\nThis PR changes a.py.\n', encoding='utf-8')
    return r


import pytest  # noqa: E402


@pytest.mark.parametrize('shape,kind,call', ROWS)
def test_every_shape_on_every_kind_of_repository(tmp_path, shape, kind, call):
    prefix, suffix = {**TOLD, **UNTOLD}[shape]
    _, user, fork, _ = KINDS[kind]
    out = run(prefix + CALLS[call] + suffix, clone_of(tmp_path, kind), user=user, fork=fork)
    if (kind, call) in REFUSED_ON_OWN and (shape in TOLD or (kind, call) in REFUSED_WHEN_UNTOLD):
        assert decision(out) == 'deny'
    else:
        assert decision(out) is None
        if shape in UNTOLD and (kind, call) in REFUSED_ON_OWN:
            assert context(out)


def test_the_table_has_the_rows_it_claims():
    assert len(ROWS) == (len(TOLD) + len(UNTOLD)) * len(KINDS) * len(CALLS)


THEIRS = 'https://github.com/other/proj.git'
EXCEPTIONS = {
    # name: (reason, remotes added, git config set, command prefix, joined -R value, GH_REPO, fork)
    '-R joined to someone else\'s repository': (
        "gh sends to other/proj; the default branch read the joined flag as no -R and guessed origin",
        {}, {}, '', '-Rother/proj', None, 'false'),
    'the last of two -R names someone else\'s repository': (
        'gh keeps the last value; the default branch took the first',
        {}, {}, '', '-R me/proj -R other/proj', None, 'false'),
    'GH_REPO in the environment names someone else\'s repository': (
        'gh reads GH_REPO before the remotes; the default branch never read it',
        {}, {}, '', '', 'other/proj', 'false'),
    'a default names someone else\'s repository': (
        'gh takes the default gh repo set-default wrote; the default branch never read it',
        {}, {'remote.origin.gh-resolved': 'other/proj'}, '', '', None, 'false'),
    'a remote named github points at someone else\'s repository': (
        'gh ranks a remote named github above origin; the default branch read only upstream and origin',
        {'github': THEIRS}, {}, '', '', None, 'false'),
    'an upstream remote with a port points at someone else\'s repository': (
        'gh drops the port and takes upstream; the default branch could not read the port and fell back to origin',
        {'upstream': 'ssh://git@github.com:22/other/proj.git'}, {}, '', '', None, 'false'),
    'the user\'s own fork without a template, guessed from origin': (
        "a pull request from a fork's clone is usually meant for its parent, someone else's repository",
        {}, {}, '', '', None, 'true'),
    'an upstream remote with an upper-case host points at someone else\'s repository': (
        'gh reads the host without regard to case and takes upstream; the default branch matched github.com only in lower case',
        {'upstream': 'https://GitHub.com/other/proj.git'}, {}, '', '', None, 'false'),
    'GH_REPO on the line names someone else\'s repository on a github.com subdomain': (
        'gh reads a host ending in .github.com as github.com; the default branch never read GH_REPO',
        {}, {}, 'GH_REPO=api.github.com/other/proj ', '', None, 'false'),
    'GH_REPO on the line names someone else\'s repository with a dotted capital I in the host': (
        'gh lowers the dotted capital I to i and reads github.com; the default branch never read GH_REPO',
        {}, {}, "GH_REPO='gİthub.com/other/proj' ", '', None, 'false'),
    'GH_REPO on the line names someone else\'s repository with an encoded slash': (
        'gh decodes the path to other/proj; the default branch never read GH_REPO',
        {}, {}, "GH_REPO='https://github.com/other%2Fproj' ", '', None, 'false'),
    '-R names someone else\'s repository as an SSH address with a query': (
        'gh drops the query and sends to other/proj; the default branch took the owner from the query',
        {}, {}, '', "-R 'git@github.com:other/proj?/me/x'", None, 'false'),
    'GH_REPO on the line names someone else\'s repository as an SSH address with a fragment': (
        'gh drops the fragment and sends to other/proj; the default branch never read GH_REPO',
        {}, {}, "GH_REPO='git@github.com:other/proj#/me/x' ", '', None, 'false'),
    '-R names someone else\'s repository as an SSH address whose fragment holds ://': (
        'gh reads a git@ value as an SSH address and sends to other/proj; the default branch took the owner after the last slash',
        {}, {}, '', "-R 'git@github.com:other/proj#://x/me/proj'", None, 'false'),
    'GH_REPO on the line names someone else\'s repository as an SSH address whose query holds ://': (
        'gh reads a git@ value as an SSH address and sends to other/proj; the default branch never read GH_REPO',
        {}, {}, "GH_REPO='git@github.com:other/proj?a=://github.com/me/proj' ", '', None, 'false'),
    'an untold line with -R joined to someone else\'s repository': (
        'the untold path reads -R as gh does, so the joined value names other/proj',
        {}, {}, 'cd . && ', '-Rother/proj', None, 'false'),
}


@pytest.mark.parametrize('name', list(EXCEPTIONS))
def test_where_the_pull_request_goes_to_someone_else_the_default_branch_refusal_is_not_kept(tmp_path, name):
    """The named exceptions to the table's rule: the default branch refused a long first body
    here, guessing the user's own repository, while gh sends it elsewhere or the clone is a fork.
    Refusing a body meant for someone else's repository is the worse error, so it is not kept."""
    reason, remotes, config, prefix, repo_flag, gh_repo, fork = EXCEPTIONS[name]
    assert reason
    r = clone_of(tmp_path, 'own without a template')
    for remote, url in remotes.items():
        add_remote(r, remote, url)
    for key, value in config.items():
        subprocess.run(['git', '-C', str(r), 'config', key, value], check=True)
    command = f"{prefix}gh pr create {repo_flag} --title t --body '{LONG}'".replace('  ', ' ')
    assert decision(run(command, r, fork=fork, gh_repo=gh_repo)) != 'deny'


@pytest.mark.parametrize('form', ['-R {}', '-R{}', '-R={}', '--repo {}', '--repo={}', '-dR {}', '-dR{}'])
def test_each_form_of_the_repo_flag_reads_both_kinds_of_repository(tmp_path, form):
    r = clone_of(tmp_path, 'own')
    flag_own, flag_other = form.format('me/proj'), form.format('other/proj')
    assert decision(run(f"gh pr create {flag_own} --title t --body '{LONG}'", r)) == 'deny', flag_own
    assert decision(run(f"gh pr create {flag_other} --title t --body '{LONG}'", r)) is None, flag_other


def test_a_pull_request_or_repository_on_a_host_the_hook_does_not_know_is_untold(tmp_path):
    r = clone_of(tmp_path, 'own')
    for command in ('gh pr edit https://github.example.com/other/proj/pull/3 --body-file body.md',
                    'gh pr edit 3 -R github.example.com/me/proj --body-file body.md'):
        out = run(command, r)
        assert decision(out) is None and context(out), command


def test_an_empty_gh_repo_before_gh_is_not_replaced_by_the_one_in_the_environment(tmp_path):
    r = clone_of(tmp_path, "someone else's")
    out = run(f"GH_REPO= gh pr create --title t --body '{LONG}'", r, gh_repo='me/proj')
    assert decision(out) is None


def test_a_newline_inside_a_quoted_body_does_not_cut_the_command(tmp_path):
    r = clone_of(tmp_path, 'own')
    long_lines = LONG.replace(', ', ',\n')
    assert decision(run(f"gh pr create --title t --body '{long_lines}'", r)) == 'deny'


UNPINNED = 'See https://github.com/me/tool/blob/main/src/a.py#L4\n'


@pytest.mark.parametrize('kind', ['own without a template', "someone else's"])
def test_a_command_continued_on_the_next_line_is_read_whole(tmp_path, kind):
    r = clone_of(tmp_path, kind)
    (r / 'unpinned.md').write_text(UNPINNED, encoding='utf-8')
    assert decision(run('gh pr edit 12 \\\n  --body-file unpinned.md', r)) == 'deny'
    if kind == 'own without a template':
        assert decision(run(f"gh pr create \\\n  --title t \\\n  --body '{LONG}'", r)) == 'deny'


@pytest.mark.parametrize('kind', ['own without a template', "someone else's"])
def test_a_hash_inside_a_word_starts_no_comment(tmp_path, kind):
    r = clone_of(tmp_path, kind)
    (r / 'unpinned.md').write_text(UNPINNED, encoding='utf-8')
    assert decision(run('git commit -m fix#12 && gh pr edit 12 --body-file unpinned.md', r)) == 'deny'
    verified = "git commit -m fix#12 && gh pr edit 12 --body '## Verified\n\nIt works.'"
    assert decision(run(verified, r)) == 'deny'


def test_the_last_repo_flag_names_the_receiving_repository_whichever_its_form(tmp_path):
    r = someone_elses_target(tmp_path)
    assert decision(run(f"gh pr create --repo me/proj -R other/proj --title t --body '{LONG}'", r)) is None
    assert decision(run('gh pr edit 12 --repo me/proj -R other/proj --body-file body.md', r)) is None
    assert decision(run('gh pr edit 12 -R other/proj --repo me/proj --body-file body.md', r)) == 'deny'


@pytest.mark.parametrize('url', ['ssh://git@github.com:22/other/proj.git', 'https://github.com:443/other/proj.git'])
def test_a_remote_with_a_port_is_read_as_its_repository(tmp_path, url):
    r = someone_elses_target(tmp_path)
    add_remote(r, 'upstream', url)
    assert decision(run(f"gh pr create --title t --body '{LONG}'", r)) is None
    assert decision(run('gh pr edit 12 --body-file body.md', r)) is None


def test_a_quoted_operator_in_an_argument_keeps_the_rest_of_the_call(tmp_path):
    r = clone_of(tmp_path, 'own without a template')
    assert decision(run(f"gh pr create --title '>' --body '{LONG}'", r)) == 'deny'


@pytest.mark.parametrize('separator', [';', '; ', ' && '])
def test_a_later_gh_call_in_the_same_line_is_judged_too(tmp_path, separator):
    r = clone_of(tmp_path, "someone else's")
    (r / 'ok.md').write_text('Fixes #3.\n', encoding='utf-8')
    command = f"gh pr edit 1 --body-file ok.md{separator}gh pr edit 2 --body '{UNPINNED.strip()}'"
    assert decision(run(command, r)) == 'deny'


def test_a_backslash_newline_inside_single_quotes_stays_in_the_body(tmp_path):
    r = clone_of(tmp_path, 'own')
    assert decision(run("gh pr edit 1 --body 'one\\\ntwo'", r)) == 'deny'


def test_a_wrapped_gh_call_is_judged_beside_a_plain_one(tmp_path):
    r = clone_of(tmp_path, 'own')
    (r / 'unpinned.md').write_text(UNPINNED, encoding='utf-8')
    command = 'command gh pr create --title t --body-file unpinned.md ; gh pr edit 1 --body ok'
    assert decision(run(command, r)) == 'deny'


def test_a_wrapped_gh_call_beside_a_glued_plain_one_is_judged(tmp_path):
    r = clone_of(tmp_path, "someone else's")
    (r / 'ok.md').write_text('Fixes #3.\n', encoding='utf-8')
    command = f"command gh pr create --title t --body '{UNPINNED.strip()}' ;gh pr edit 1 --body-file ok.md"
    assert decision(run(command, r)) == 'deny'


def configured(r, remotes, config):
    for remote, url in remotes.items():
        add_remote(r, remote, url)
    for key, value in config.items():
        subprocess.run(['git', '-C', str(r), 'config', key, value], check=True)
    return r


IGNORED_DEFAULTS = {
    'on a remote of another host': ({'lab': 'https://gitlab.com/other/proj.git'}, {'remote.lab.gh-resolved': 'other/proj'}),
    'on a remote whose name has a dot': ({'my.fork': THEIRS}, {'remote.my.fork.gh-resolved': 'base'}),
    'on a remote with no address': ({}, {'remote.gone.gh-resolved': 'other/proj'}),
}


@pytest.mark.parametrize('name', list(IGNORED_DEFAULTS))
def test_a_default_gh_ignores_is_ignored(tmp_path, name):
    r = configured(clone_of(tmp_path, 'own without a template'), *IGNORED_DEFAULTS[name])
    assert decision(run(f"gh pr create --title t --body '{LONG}'", r)) == 'deny'


def test_a_default_written_with_its_host_names_the_receiving_repository(tmp_path):
    r = configured(clone_of(tmp_path, 'own'), {}, {'remote.origin.gh-resolved': 'github.com/other/proj'})
    assert decision(run(f"gh pr create --title t --body '{LONG}'", r)) != 'deny'


@pytest.mark.parametrize('remotes,config,flag', [
    ({'mine': 'https://github.com/me/proj2.git'},
     {'remote.origin.gh-resolved': 'base', 'remote.mine.gh-resolved': 'base'}, ''),
    ({}, {}, '-R ghe.example.com/me/proj'),
])
def test_where_the_receiving_repository_is_untold_the_default_branch_rule_holds(tmp_path, remotes, config, flag):
    r = configured(clone_of(tmp_path, 'own without a template'), remotes, config)
    assert decision(run(f"gh pr create {flag} --title t --body '{LONG}'".replace('  ', ' '), r)) == 'deny'


def test_a_remote_on_ssh_github_com_is_read_as_github(tmp_path):
    r = repo(tmp_path, url='git@ssh.github.com:me/proj.git')
    assert decision(run(f"gh pr create --title t --body '{LONG}'", r)) == 'deny'


BODY_NEVER_SENT = {
    # name: (reason, command run on the user's own repository without a template)
    'a second --body replaces the long one': (
        'gh keeps the last --body, so the long one is never sent',
        f"gh pr create --title t --body '{LONG}' --body ok"),
    'a second --body replaces the unpinned link on edit': (
        'gh keeps the last --body, so the link is never sent',
        "gh pr edit 1 --body 'See https://github.com/me/tool/blob/main/src/a.py#L4' --body ok"),
    'the long create is only an argument of echo': (
        'echo prints the words; gh never runs that create',
        f"echo gh pr create --title t --body '{LONG}'; gh pr edit 1 --body ok"),
    'the long body is on a line of its own': (
        'the shell runs --body as a command of its own, so gh gets only --body-file',
        f"gh pr create --title t --body-file ok.md\n--body '{LONG}'"),
    'origin is a gist': (
        'gh finds no GitHub repository among the remotes and sends nothing',
        f"gh pr create --title t --body '{LONG}'", 'https://gist.github.com/me/proj.git'),
    'origin is a local folder whose path holds github.com': (
        'gh finds no GitHub repository among the remotes and sends nothing',
        f"gh pr create --title t --body '{LONG}'", 'C:/src/github.com/me/proj'),
}


@pytest.mark.parametrize('name', list(BODY_NEVER_SENT))
def test_a_body_gh_never_sends_is_not_refused(tmp_path, name):
    """Named exceptions to the table's rule: the default branch refused a body here that gh
    never sends."""
    reason, command, *origin = BODY_NEVER_SENT[name]
    assert reason
    r = clone_of(tmp_path, 'own without a template')
    if origin:
        subprocess.run(['git', '-C', str(r), 'remote', 'set-url', 'origin', origin[0]], check=True)
    assert decision(run(command, r)) != 'deny'


NAMED_AS_GH_READS = ['https://github.com/other/proj#@github.com/me/proj',
                     'https://github.com/other/proj?u=@github.com/me/proj',
                     'https://github.com//other/proj', 'api.github.com/other/proj',
                     'git@api.github.com:other/proj.git',
                     'git@github.com:other/proj#://github.com/me/proj',
                     'git@github.com:other/proj?://github.com/me/proj']


@pytest.mark.parametrize('value', NAMED_AS_GH_READS)
@pytest.mark.parametrize('form', ["GH_REPO='{}' gh pr {}", "gh pr {1} -R '{0}'"])
def test_a_repository_is_read_from_its_value_as_gh_reads_it(tmp_path, value, form):
    r = someone_elses_target(tmp_path)
    assert decision(run(form.format(value, f"create --title t --body '{LONG}'"), r)) != 'deny'
    assert decision(run(form.format(value, 'edit 12 --body-file body.md'), r)) != 'deny'


PORT_OR_SCP_AS_GH_READS = ['https://github.com:443/other/proj', 'https://github.com:/other/proj',
                           'ssh://git@github.com:22/other/proj', 'git@a@github.com:other/proj',
                           'git@github.com:other/proj?/me/x', 'git@github.com:other/proj#/me/x']


@pytest.mark.parametrize('value', PORT_OR_SCP_AS_GH_READS)
@pytest.mark.parametrize('form', ["GH_REPO='{}' gh pr {}", "gh pr {1} -R '{0}'"])
def test_a_port_or_an_scp_address_is_read_as_gh_reads_it(tmp_path, value, form):
    r = clone_of(tmp_path, 'own without a template')
    assert decision(run(form.format(value, f"create --title t --body '{LONG}'"), r)) != 'deny'


def unpinned_edit_on(r, heading='## Zz'):
    """An edit whose body carries an unpinned blob link, refused in every repository."""
    return run(f"gh pr edit 12 --body '{UNPINNED}\n{heading}\n'", r)


def test_odd_input_still_refuses_what_every_repository_refuses(tmp_path):
    r = clone_of(tmp_path / 'a', 'own')
    assert decision(unpinned_edit_on(r, '## Zz\ud800')) == 'deny'
    assert decision(run(f"gh pr edit 12 --body '{UNPINNED}'", str(r) + '\0x')) == 'deny'
    odd = clone_of(tmp_path / 'b', 'own')
    with open(odd / '.git' / 'config', 'ab') as config:
        config.write(b'[remote "odd"]\n\turl = https://example.org/\xff\n')
    assert decision(run(f"gh pr edit 12 -R me/proj --body '{UNPINNED}'", odd)) == 'deny'


@pytest.mark.parametrize('value', ['bob@github.com:me/proj', 'GIT@github.com:me/proj'])
def test_only_a_lower_case_git_user_makes_an_ssh_address(tmp_path, value):
    """gh reads any other user@host:path as OWNER/REPO, an owner no account has, as the default branch read it."""
    r = clone_of(tmp_path, 'own without a template')
    assert decision(run(f"gh pr create -R '{value}' --title t --body '{LONG}'", r)) != 'deny'


def test_a_folder_among_the_templates_keeps_every_repositorys_refusals(tmp_path):
    r = clone_of(tmp_path, 'own')
    (r / '.github' / 'PULL_REQUEST_TEMPLATE' / 'sub').mkdir(parents=True)
    (r / '.github' / 'PULL_REQUEST_TEMPLATE' / 'a.md').write_text('## Summary\n', encoding='utf-8')
    (r / 'unpinned.md').write_text(UNPINNED, encoding='utf-8')
    assert decision(run('gh pr edit 1 --add-label x && gh pr edit 2 --body-file unpinned.md', r)) == 'deny'


@pytest.mark.parametrize('payload', ['{"tool_name": "Bash", "tool_input": "x", "cwd": "."}',
                                     '{"tool_name": "Bash", "tool_input": {"command": ["gh"]}, "cwd": "."}'])
def test_a_malformed_payload_leaves_the_hook_silent(payload):
    proc = subprocess.run([sys.executable, HOOK], input=payload.encode('utf-8'), capture_output=True)
    assert (proc.returncode, proc.stdout) == (0, b''), proc.stderr


OWN_AS_GH_READS = ['https://github.com/%6De/proj', 'https://x].github.com/me/proj',
                   'https://x℀.github.com/me/proj', 'https://g%C4%B0thub.com/me/proj']


@pytest.mark.parametrize('value', OWN_AS_GH_READS)
@pytest.mark.parametrize('form', ["GH_REPO='{}' gh pr {}", "gh pr {1} -R '{0}'"])
def test_the_users_own_repository_is_read_from_a_value_python_parses_otherwise(tmp_path, value, form):
    r = clone_of(tmp_path, 'own without a template')
    assert decision(run(form.format(value, f"create --title t --body '{LONG}'"), r)) == 'deny'


def test_a_value_the_hook_cannot_split_keeps_the_refusal_owed_to_another_call(tmp_path):
    r = clone_of(tmp_path, 'own without a template')
    (r / 'unpinned.md').write_text(UNPINNED, encoding='utf-8')
    (r / 'ok.md').write_text('Fixes #3.\n', encoding='utf-8')
    command = "gh pr edit 1 --body-file unpinned.md && gh pr edit 2 -R 'https://x].github.com/other/proj' --body-file ok.md"
    assert decision(run(command, r)) == 'deny'


@pytest.mark.parametrize('url', ['https://github.com/other/proj/pul%6C/3', 'https://github.com/other/proj/pull/%33',
                                 'https://github.com/other%2Fproj/pull/3', 'https://github.com/other/proj/pull%2F3',
                                 'https://a%2Fb@github.com/other/proj/pull/3', 'https://a%20b@github.com/other/proj/pull/3',
                                 'https://github.com%2Fme%2Fproj%2Fpull%2F1@github.com/other/proj/pull/3',
                                 'https:/other/proj/pull/3', 'HTTP:/other/proj/pull/3'])
def test_a_pull_request_url_is_read_after_its_path_is_decoded(tmp_path, url):
    r = someone_elses_target(tmp_path)
    assert decision(run(f'gh pr edit {url} --body-file body.md', r)) != 'deny'


def test_an_empty_repo_flag_gives_way_to_gh_repo(tmp_path):
    r = someone_elses_target(tmp_path)
    assert decision(run(f"GH_REPO=other/proj gh pr create --repo= --title t --body '{LONG}'", r)) != 'deny'
    assert decision(run('GH_REPO=other/proj gh pr edit 12 --repo= --body-file body.md', r)) != 'deny'


def test_a_switch_joined_to_its_value_takes_no_further_argument(tmp_path):
    r = someone_elses_target(tmp_path)
    assert decision(run(f"gh pr create -d=t -R other/proj --title t --body '{LONG}'", r)) != 'deny'
    plain = clone_of(tmp_path / 'plain', 'own without a template')
    assert decision(run(f"gh pr create --title t -d=t --body '{LONG}'", plain)) == 'deny'


@pytest.mark.parametrize('flag', ['{-R,other/proj}', '{--repo,other/proj}'])
def test_a_brace_expansion_that_makes_the_repo_flag_is_untold(tmp_path, flag):
    r = someone_elses_target(tmp_path)
    assert decision(run(f"gh pr create {flag} --title t --body '{LONG}'", r)) != 'deny'
    assert decision(run(f'gh pr edit 12 {flag} --body-file body.md', r)) != 'deny'


def test_every_bash_builtin_is_classified():
    import shutil
    bash = shutil.which('bash')
    if bash is None:
        pytest.skip('no bash')
    found = subprocess.run([bash, '-c', 'compgen -b'], capture_output=True, text=True, check=True).stdout.split()
    spec = importlib.util.spec_from_file_location('hook', HOOK)
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)
    assert set(found) <= set(hook.BASH_BUILTINS)
    assert set(hook.HARMLESS_BUILTINS) <= set(hook.BASH_BUILTINS)


def test_a_default_on_a_remote_of_another_host_is_untold(tmp_path):
    r = someone_elses_target(tmp_path)
    add_remote(r, 'theirs', 'https://ghe.example.com/other/proj.git')
    subprocess.run(['git', '-C', str(r), 'config', 'remote.theirs.gh-resolved', 'base'], check=True)
    assert decision(run(f"gh pr create --title t --body '{LONG}'", r)) != 'deny'
    assert decision(run('gh pr edit 12 --body-file body.md', r)) != 'deny'
