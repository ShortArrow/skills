"""Tests for skills/guard-private-names/scripts/repo-names.py, written before the hook exists.

The pre-push hook refuses a push whose commits carry the name of a repository
the user belongs to privately or keeps a clone of. Each case fixes one decision:
what counts as a hit, what is never printed, and when not knowing the names
must stop the push rather than let it through.
"""
import hashlib
import importlib.util
import os
import subprocess

HOOK = os.path.join(os.path.dirname(__file__), '..', 'skills', 'guard-private-names', 'scripts', 'repo-names.py')
spec = importlib.util.spec_from_file_location('repo_names', HOOK)
hook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hook)

ZERO = '0' * 40


def git(cwd, *args):
    return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.com',
                           '-c', 'commit.gpgsign=false', '-c', 'tag.gpgsign=false', *args],
                          cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def commit(path, files, message='c'):
    for name, text in files.items():
        target = path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if text is None:
            target.unlink()
        else:
            target.write_text(text, encoding='utf-8')
    git(path, 'add', '-A')
    git(path, 'commit', '-q', '-m', message)
    return git(path, 'rev-parse', 'HEAD')


def repo(path):
    git(path, 'init', '-q', '-b', 'main')
    return path


def ident(name):
    return hashlib.sha256(name.lower().encode('utf-8')).hexdigest()[:8]


# --- what reaches the check ------------------------------------------------

def test_stdin_lines_become_pushes():
    pushes = hook.parse_pushes('refs/heads/a 1111 refs/heads/main 2222\n\n')
    assert pushes == [('refs/heads/a', '1111', 'refs/heads/main', '2222')]


def test_a_deleted_ref_is_not_scanned(tmp_path):
    r = repo(tmp_path)
    commit(r, {'a.md': 'secretproj\n'})
    found = hook.scan(str(r), [('(delete)', ZERO, 'refs/heads/x', '1' * 40)], {'secretproj': 'private'}, 'origin')
    assert found == []


# --- what counts as a hit --------------------------------------------------

def test_a_private_name_in_the_pushed_tree_is_found_at_its_line(tmp_path):
    r = repo(tmp_path)
    tip = commit(r, {'docs/a.md': 'one\ntwo SecretProj three\n'})
    found = hook.scan(str(r), [('refs/heads/main', tip, 'refs/heads/main', ZERO)], {'secretproj': 'private'}, 'origin')
    assert [(f['path'], f['line'], f['id']) for f in found] == [('docs/a.md', 2, ident('secretproj'))]


def test_a_name_inside_a_longer_word_is_not_a_hit(tmp_path):
    r = repo(tmp_path)
    tip = commit(r, {'a.md': 'profiles and filesystem\n'})
    found = hook.scan(str(r), [('refs/heads/main', tip, 'refs/heads/main', ZERO)], {'files': 'private'}, 'origin')
    assert found == []


def test_a_name_joined_by_a_hyphen_is_a_hit(tmp_path):
    r = repo(tmp_path)
    tip = commit(r, {'a.md': 'session files-5b\n'})
    found = hook.scan(str(r), [('refs/heads/main', tip, 'refs/heads/main', ZERO)], {'files': 'private'}, 'origin')
    assert len(found) == 1


def test_a_name_added_then_removed_in_pushed_history_is_found(tmp_path):
    r = repo(tmp_path)
    commit(r, {'a.md': 'clean\n'})
    commit(r, {'b.md': 'secretproj leaked\n'})
    tip = commit(r, {'b.md': None})
    found = hook.scan(str(r), [('refs/heads/main', tip, 'refs/heads/main', ZERO)], {'secretproj': 'private'}, 'origin')
    assert [(f['path'], f['line']) for f in found] == [('b.md', None)]
    assert found[0]['commit'] != tip[:7]


def test_a_name_inside_a_longer_word_in_pushed_history_is_not_a_hit(tmp_path):
    r = repo(tmp_path)
    commit(r, {'a.md': 'clean\n'})
    commit(r, {'b.md': 'profiles and filesystem\n'})
    tip = commit(r, {'b.md': None})
    found = hook.scan(str(r), [('refs/heads/main', tip, 'refs/heads/main', ZERO)], {'files': 'private'}, 'origin')
    assert found == []


def test_history_already_on_the_remote_is_not_scanned_again(tmp_path):
    r = repo(tmp_path)
    old = commit(r, {'b.md': 'secretproj leaked\n'})
    commit(r, {'b.md': None})
    tip = commit(r, {'a.md': 'clean\n'})
    found = hook.scan(str(r), [('refs/heads/main', tip, 'refs/heads/main', old)], {'secretproj': 'private'}, 'origin')
    assert found == []


def test_history_is_scanned_when_the_remote_tip_was_never_fetched(tmp_path):
    """A force push over a remote commit this clone lacks: git cannot list remote..local,
    and an empty list would pass the history unread."""
    r = repo(tmp_path)
    commit(r, {'a.md': 'clean\n'})
    commit(r, {'b.md': 'secretproj leaked\n'})
    tip = commit(r, {'b.md': None})
    unfetched = '1' * 40
    found = hook.scan(str(r), [('refs/heads/main', tip, 'refs/heads/main', unfetched)],
                      {'secretproj': 'private'}, 'origin')
    assert [(f['path'], f['line']) for f in found] == [('b.md', None)]


def test_a_name_in_a_pushed_commit_message_is_found(tmp_path):
    r = repo(tmp_path)
    commit(r, {'a.md': 'clean\n'})
    commit(r, {'b.md': 'clean\n'}, message='port the parser from SecretProj')
    tip = commit(r, {'c.md': 'clean\n'}, message='tip mentions secretproj too')
    found = hook.scan(str(r), [('refs/heads/main', tip, 'refs/heads/main', ZERO)], {'secretproj': 'private'}, 'origin')
    assert sorted((f['path'], f['line']) for f in found) == [('(commit message)', None)] * 2
    assert {f['commit'] for f in found} == {tip[:7], git(r, 'rev-parse', 'HEAD~1')[:7]}


def test_a_name_in_a_pushed_tag_message_is_found(tmp_path):
    r = repo(tmp_path)
    commit(r, {'a.md': 'clean\n'})
    git(r, 'tag', '-a', 'v1', '-m', 'built for secretproj')
    tag = git(r, 'rev-parse', 'v1')
    found = hook.scan(str(r), [('refs/tags/v1', tag, 'refs/tags/v1', ZERO)], {'secretproj': 'private'}, 'origin')
    assert [(f['path'], f['id']) for f in found] == [('(tag message)', ident('secretproj'))]


def test_a_git_failure_while_scanning_refuses_the_push(tmp_path):
    """git grep exits 128 on an object it cannot read; reading that as no match would pass the push."""
    r = repo(tmp_path)
    commit(r, {'a.md': 'clean\n'})
    missing = '2' * 40
    try:
        hook.scan(str(r), [('refs/heads/main', missing, 'refs/heads/main', ZERO)], {'secretproj': 'private'}, 'origin')
    except hook.ScanFailed:
        return
    raise AssertionError('a tip git cannot read was passed as clean')


# --- how a name is matched, by whether its words are in the dictionary ------

def test_a_name_splits_into_words_at_case_changes_separators_and_digits():
    assert hook.words_of('SampleRepoName') == ['sample', 'repo', 'name']
    assert hook.words_of('sample-repo_name') == ['sample', 'repo', 'name']
    assert hook.words_of('HTTPServer2') == ['http', 'server', '2']


def scan_text(tmp_path, text, names, words):
    r = repo(tmp_path)
    tip = commit(r, {'a.md': text})
    return hook.scan(str(r), [('refs/heads/main', tip, 'refs/heads/main', ZERO)], names, 'origin', words)


def test_a_name_with_a_word_outside_the_dictionary_is_found_however_it_is_joined(tmp_path):
    text = 'my-qzx-tool\nmy_qzx_tool\nMy Qzx Tool\nMyQzxTool\nmyqzxtool\n'
    found = scan_text(tmp_path, text, {'MyQzxTool': 'private'}, {'my', 'tool'})
    assert [f['line'] for f in found] == [1, 2, 3, 4, 5]


def test_a_name_of_dictionary_words_is_found_only_as_written(tmp_path):
    text = 'sample-repo-name\nSample Repo Name\nSample-Repo-Name\nsamplereponame\n'
    found = scan_text(tmp_path, text, {'sample-repo-name': 'private'}, {'sample', 'repo', 'name'})
    assert [f['line'] for f in found] == [1]


def test_a_name_of_one_dictionary_word_is_not_checked(tmp_path):
    assert scan_text(tmp_path, 'see the docs\n', {'docs': 'private'}, {'docs'}) == []


def test_a_number_counts_as_a_word_of_the_name(tmp_path):
    found = scan_text(tmp_path, 'project-01\nproject\nproject01\n', {'project-01': 'private'}, {'project'})
    assert [f['line'] for f in found] == [1]


def test_the_dictionary_is_read_after_its_license_header(tmp_path):
    path = tmp_path / 'words.txt'
    path.write_text('Copyright notice\nwith words in it\n---\nalpha\nbeta\n', encoding='utf-8')
    assert hook.load_words(str(path)) == {'alpha', 'beta'}


# --- which names are checked -----------------------------------------------

def run_returning(outputs):
    def run(*args):
        for prefix, out in outputs.items():
            if ' '.join(args).startswith(prefix):
                if isinstance(out, Exception):
                    raise out
                return out
        return ''
    return run


def test_public_names_are_dropped_and_private_ones_kept():
    run = run_returning({
        'gh api --paginate': 'secretproj\tprivate\nopenproj\tpublic\nworkthing\tinternal\n',
        'ghq list': '',
    })
    assert hook.load_names(run) == {'secretproj': 'private', 'workthing': 'private'}


def test_a_ghq_clone_confirmed_public_on_github_is_dropped():
    run = run_returning({
        'gh api --paginate': '',
        'ghq list': 'github.com/someone/openclone\ngithub.com/other/hidden\nexample.org/x/selfhosted\n',
        'gh api graphql': '{"data":{"r0":{"isPrivate":false},"r1":null}}',
    })
    assert hook.load_names(run) == {'hidden': 'ghq', 'selfhosted': 'ghq'}


def test_a_worktree_under_a_clone_is_not_a_repository_name():
    """ghq lists github.com/<owner>/<repo>.worktrees/<folder> for a worktree of <repo>.

    The folder is named for a branch or a task, such as zod-4, and was kept as a name
    because the line is not an owner/repo pair; it refused a package version in a
    lockfile. The worktree's repository is the one checked, public or not.
    """
    run = run_returning({
        'gh api --paginate': '',
        'ghq list': 'github.com/me/tool\ngithub.com/me/tool.worktrees/zod-4\n'
                    'github.com/me/hidden.worktrees/fix-x\ngithub.com/me/tool.worktrees/a/deeper\n'
                    'github.com/me/Tool.Worktrees/zod-5\n',
        'gh api graphql': '{"data":{"r0":{"isPrivate":false},"r1":null}}',
    })
    assert hook.load_names(run) == {'hidden': 'ghq'}


def test_every_spelling_of_an_unconfirmed_clone_is_kept():
    """GitHub is asked once per repository, but a name of listed words matches only as written."""
    run = run_returning({
        'gh api --paginate': '',
        'ghq list': 'github.com/me/big-cat\ngithub.com/me/Big-Cat.worktrees/x\n',
        'gh api graphql': '{"data":{"r0":null}}',
    })
    assert hook.load_names(run) == {'big-cat': 'ghq', 'Big-Cat': 'ghq'}


def test_names_shorter_than_three_characters_are_ignored():
    run = run_returning({'gh api --paginate': 'ab\tprivate\nabc\tprivate\n', 'ghq list': ''})
    assert hook.load_names(run) == {'abc': 'private'}


def test_when_gh_cannot_list_the_names_the_push_is_refused():
    run = run_returning({'gh api --paginate': hook.NamesUnknown('gh: not logged in')})
    try:
        hook.load_names(run)
    except hook.NamesUnknown:
        return
    raise AssertionError('load_names returned while gh had failed')


def test_a_failing_command_raises_and_keeps_what_it_printed():
    import sys
    try:
        hook.run(sys.executable, '-c', 'print("partial"); raise SystemExit(1)')
    except hook.NamesUnknown as error:
        assert error.stdout.strip() == 'partial'
        return
    raise AssertionError('run returned for a command that exited 1')


def test_the_pushed_repositorys_own_name_and_allowed_names_are_dropped():
    names = {'skills': 'ghq', 'docs': 'private', 'secretproj': 'private'}
    kept = hook.drop(names, allowed={'docs'}, own='https://github.com/ShortArrow/skills.git')
    assert kept == {'secretproj': 'private'}


# --- what is printed -------------------------------------------------------

def test_the_report_never_prints_a_name(tmp_path):
    r = repo(tmp_path)
    tip = commit(r, {'a.md': 'SecretProj here\n'})
    found = hook.scan(str(r), [('refs/heads/main', tip, 'refs/heads/main', ZERO)], {'secretproj': 'private'}, 'origin')
    text = hook.report(found, allowed_path='.git/info/repo-names-allowed', script='x')
    assert 'secretproj' not in text.lower()
    assert 'a.md:1:' in text and ident('secretproj') in text


def test_the_report_counts_every_id_even_past_the_shown_places():
    found = [{'commit': 'c', 'path': f'f{i}.md', 'line': 1, 'col': 1, 'id': 'aaaaaaaa', 'kind': 'private'}
             for i in range(hook.SHOWN + 5)]
    found.append({'commit': 'c', 'path': 'z.md', 'line': 1, 'col': 1, 'id': 'bbbbbbbb', 'kind': 'ghq'})
    text = hook.report(found, allowed_path='x', script='x')
    assert f'aaaaaaaa  private  {hook.SHOWN + 5}' in text
    assert 'bbbbbbbb  ghq  1' in text


def test_the_report_names_the_script_where_it_was_installed():
    found = [{'commit': 'c', 'path': 'a.md', 'line': 1, 'col': 1, 'id': 'aaaaaaaa', 'kind': 'private'}]
    text = hook.report(found, allowed_path='x', script='.git/hooks/repo-names.py')
    assert 'python .git/hooks/repo-names.py --explain ID' in text


def test_explain_maps_an_id_back_to_its_name():
    assert hook.explain(ident('secretproj'), {'secretproj': 'private', 'other': 'ghq'}) == ['secretproj']


# --- IPv4 addresses ----------------------------------------------------------

def addr(*octets):
    """An address put together at run time: the source then holds no four dotted numbers
    for the guard to refuse when this file is pushed."""
    return '.'.join(map(str, octets))


DB, PROXY = addr(10, 20, 30, 40), addr(172, 16, 5, 9)
LOOKS_LIKE_A_MASK, NEXT = addr(255, 255, 0, 255), addr(128, 0, 0, 1)


def test_an_ipv4_address_in_the_pushed_tree_is_refused_by_id(tmp_path):
    found = scan_text(tmp_path, f'db at {DB} and\nproxy {PROXY}:8080\n', {}, set())
    assert [(f['line'], f['id'], f['kind']) for f in found] == [
        (1, ident(DB), 'ipv4'), (2, ident(PROXY), 'ipv4')]
    text = hook.report(found, allowed_path='x', script='x')
    assert DB not in text and PROXY not in text


def test_an_ipv4_address_added_then_removed_is_refused(tmp_path):
    r = repo(tmp_path)
    commit(r, {'a.md': 'clean\n'})
    commit(r, {'b.md': f'host {DB}\n'})
    tip = commit(r, {'b.md': None})
    found = hook.scan(str(r), [('refs/heads/main', tip, 'refs/heads/main', ZERO)], {}, 'origin')
    assert [(f['path'], f['kind']) for f in found] == [('b.md', 'ipv4')]


def test_documentation_addresses_and_loopback_pass(tmp_path):
    text = '192.0.2.10\n198.51.100.7\n203.0.113.250\n127.0.0.1\n'
    assert scan_text(tmp_path, text, {}, set()) == []


def test_an_address_in_the_allow_file_passes(tmp_path):
    r = repo(tmp_path)
    tip = commit(r, {'a.md': f'db at {DB}\n'})
    found = hook.scan(str(r), [('refs/heads/main', tip, 'refs/heads/main', ZERO)], {}, 'origin',
                      allowed={DB})
    assert found == []


def test_what_is_not_an_address_passes(tmp_path):
    text = 'version 1.2.3\nbuild 10.0.26300.1\n256.1.1.1\n1.2.3.4.5\nv10.20.30.40x\n'
    assert scan_text(tmp_path, text, {}, set()) == []


def test_a_version_number_joined_to_a_tilde_or_a_letter_is_not_an_address(tmp_path):
    """Windows capability names carry their version after ~~~~, as in hyperv-clean-vm's
    `OpenSSH.Server~~~~0.0.1.0`; a letter in front marks a version just the same."""
    version = addr(0, 0, 1, 0)
    text = f'Add-WindowsCapability -Name OpenSSH.Server~~~~{version}\nrelease v{addr(10, 20, 30, 40)}\n'
    assert scan_text(tmp_path, text, {}, set()) == []


def test_any_address_netmasks_and_the_whole_loopback_block_pass(tmp_path):
    text = 'listen 0.0.0.0\nmask 255.0.0.0\nmask 255.255.255.0\nmask 255.255.255.255\n127.0.1.1\n127.255.255.254\n'
    assert scan_text(tmp_path, text, {}, set()) == []


def test_an_address_that_only_looks_like_a_netmask_is_refused(tmp_path):
    found = scan_text(tmp_path, f'mask {LOOKS_LIKE_A_MASK}\nnext {NEXT}\n', {}, set())
    assert [(f['line'], f['kind']) for f in found] == [(1, 'ipv4'), (2, 'ipv4')]


# --- names from ~/.ssh/config -------------------------------------------------

SSH_CONFIG = f'''# a comment naming commentqzx
Host qzxbox
    HostName qzxbox.lab.example.invalid
    User me
Host alpha-qzx beta-qzx
  hostname {DB}
Host=eqzx
Host github.com
    HostName ssh.github.com
Host nas
    HostName nas.qzx.local
Host build
    HostName build.qzx.LAN
Host db
    HostName db.qzx.internal
Host media
    HostName media.qzx.home
Host tail
    HostName tail-qzx.ts.net
Host *
    ForwardAgent no
Host qz?x wildqzx
Match host matchqzx
'''


def test_ssh_config_aliases_internal_names_and_addresses_are_read(tmp_path):
    path = tmp_path / 'config'
    path.write_text(SSH_CONFIG, encoding='utf-8')
    assert hook.load_ssh_names(str(path)) == {
        'qzxbox', 'alpha-qzx', 'beta-qzx', DB, 'eqzx',
        'nas', 'nas.qzx.local', 'build', 'build.qzx.LAN', 'db', 'db.qzx.internal',
        'media', 'media.qzx.home', 'tail', 'tail-qzx.ts.net'}


def test_a_public_name_from_ssh_config_is_not_read(tmp_path):
    path = tmp_path / 'config'
    path.write_text(SSH_CONFIG, encoding='utf-8')
    names = hook.load_ssh_names(str(path))
    assert not {'github.com', 'ssh.github.com', 'qzxbox.lab.example.invalid'} & names


def test_an_ssh_config_address_is_reported_once(tmp_path):
    found = scan_text(tmp_path, f'ssh to {DB}\n', {DB: 'ssh'}, set())
    assert [(f['line'], f['id'], f['kind']) for f in found] == [(1, ident(DB), 'ssh')]


def test_a_missing_ssh_config_gives_no_names(tmp_path):
    assert hook.load_ssh_names(str(tmp_path / 'absent')) == set()


def test_an_ssh_config_name_in_the_pushed_tree_is_refused_by_id(tmp_path):
    found = scan_text(tmp_path, 'deploy to qzxbox tonight\n', {'qzxbox': 'ssh'}, set())
    assert [(f['line'], f['id'], f['kind']) for f in found] == [(1, ident('qzxbox'), 'ssh')]
    assert 'qzxbox' not in hook.report(found, allowed_path='x', script='x')


def test_an_ssh_config_name_in_the_allow_file_passes():
    assert hook.drop({'qzxbox': 'ssh', 'secretproj': 'private'}, allowed={'QZXBOX'}, own='') == {
        'secretproj': 'private'}


# --- a fork: what its upstream already published is not the push's to answer for

def fork(tmp_path):
    """(upstream tip, fork clone): upstream publishes a manifest naming another author's
    tool, which is also the name of a ghq clone, and the fork tracks it as `upstream`."""
    (tmp_path / 'up').mkdir()
    up = repo(tmp_path / 'up')
    base = commit(up, {'manifests/j/jdx/secretproj/a.yaml': 'name: secretproj\n',
                       'manifests/o/other/c.yaml': 'x\n'})
    clone = tmp_path / 'fork'
    git(tmp_path, 'clone', '-q', '-o', 'upstream', str(up), str(clone))
    return base, clone


NAMES = {'secretproj': 'ghq', 'hiddenrepo': 'private'}


def test_a_fork_is_not_refused_for_a_name_in_a_file_the_same_as_upstream(tmp_path):
    base, f = fork(tmp_path)
    tip = commit(f, {'manifests/m/mine/b.yaml': 'clean\n'})
    found = hook.scan(str(f), [('refs/heads/b', tip, 'refs/heads/b', ZERO)], NAMES, 'origin', bases=[base])
    assert found == []


def test_a_fork_is_refused_for_a_private_name_in_a_line_it_added_to_an_upstream_file(tmp_path):
    base, f = fork(tmp_path)
    tip = commit(f, {'manifests/o/other/c.yaml': 'x\nhiddenrepo\n'})
    found = hook.scan(str(f), [('refs/heads/b', tip, 'refs/heads/b', ZERO)], NAMES, 'origin', bases=[base])
    assert found and {(x['path'], x['id']) for x in found} == {('manifests/o/other/c.yaml', ident('hiddenrepo'))}


def test_a_fork_is_refused_for_a_private_name_in_a_file_upstream_does_not_have(tmp_path):
    base, f = fork(tmp_path)
    tip = commit(f, {'manifests/m/mine/d.yaml': 'hiddenrepo\n'})
    found = hook.scan(str(f), [('refs/heads/b', tip, 'refs/heads/b', ZERO)], NAMES, 'origin', bases=[base])
    assert found and {(x['path'], x['id']) for x in found} == {('manifests/m/mine/d.yaml', ident('hiddenrepo'))}


def test_a_repository_that_is_not_a_fork_has_no_bases_and_asks_github_nothing(tmp_path):
    r = repo(tmp_path)
    tip = commit(r, {'a.md': 'secretproj\n'})
    git(r, 'remote', 'add', 'origin', 'https://github.com/someone/thing.git')
    git(r, 'update-ref', 'refs/remotes/origin/main', tip)

    def run(*args):
        raise AssertionError(f'asked: {args}')
    assert hook.public_bases(str(r), 'origin', run) == []
    found = hook.scan(str(r), [('refs/heads/main', tip, 'refs/heads/main', ZERO)], NAMES, 'origin', bases=[])
    assert [x['id'] for x in found] == [ident('secretproj')]


def upstream_at(tmp_path, url='https://github.com/microsoft/winget-pkgs.git'):
    r = repo(tmp_path)
    tip = commit(r, {'a.md': 'clean\n'})
    git(r, 'remote', 'add', 'origin', 'https://github.com/someone/winget-pkgs.git')
    git(r, 'remote', 'add', 'upstream', url)
    git(r, 'update-ref', 'refs/remotes/upstream/master', tip)
    return r, tip


def graphql(answer):
    return run_returning({'gh api graphql': answer})


def test_an_upstream_commit_github_shows_in_a_public_repository_is_a_base(tmp_path):
    r, tip = upstream_at(tmp_path)
    run = graphql('{"data":{"r0":{"isPrivate":false,"object":{"oid":"%s"}}}}' % tip)
    assert hook.public_bases(str(r), 'origin', run) == [tip]


def test_an_upstream_that_is_private_is_not_a_base(tmp_path):
    r, tip = upstream_at(tmp_path)
    run = graphql('{"data":{"r0":{"isPrivate":true,"object":{"oid":"%s"}}}}' % tip)
    assert hook.public_bases(str(r), 'origin', run) == []


def test_a_tracking_ref_set_to_a_commit_github_does_not_have_is_not_a_base(tmp_path):
    r, tip = upstream_at(tmp_path)
    run = graphql('{"data":{"r0":{"isPrivate":false,"object":null}}}')
    assert hook.public_bases(str(r), 'origin', run) == []


def test_when_github_cannot_be_asked_there_is_no_base(tmp_path):
    r, tip = upstream_at(tmp_path)
    run = run_returning({'gh api graphql': hook.NamesUnknown('gh: not logged in')})
    assert hook.public_bases(str(r), 'origin', run) == []


def test_an_upstream_outside_github_is_not_a_base_and_is_not_asked_about(tmp_path):
    r, tip = upstream_at(tmp_path, url=str(tmp_path / 'elsewhere'))

    def run(*args):
        raise AssertionError(f'asked: {args}')
    assert hook.public_bases(str(r), 'origin', run) == []


def test_the_remote_pushed_to_is_never_a_base(tmp_path):
    r, tip = upstream_at(tmp_path)
    git(r, 'update-ref', 'refs/remotes/origin/main', tip)
    asked = []

    def run(*args):
        asked.append(' '.join(args))
        return '{"data":{"r0":{"isPrivate":false,"object":{"oid":"%s"}}}}' % tip
    assert hook.public_bases(str(r), 'origin', run) == [tip]
    assert len(asked) == 1 and 'someone' not in asked[0]


def test_a_fork_behind_its_upstream_is_not_refused_for_an_older_upstream_file(tmp_path):
    """Upstream changed the file after the fork's branch started: the tip holds the older
    version, which the upstream published too, as part of the commit the branch started from."""
    base, f = fork(tmp_path)
    tip = commit(f, {'manifests/m/mine/b.yaml': 'clean\n'})
    up = tmp_path / 'up'
    commit(up, {'manifests/j/jdx/secretproj/a.yaml': 'name: secretproj\nversion: 2\n'})
    git(f, 'fetch', '-q', 'upstream')
    newer = git(f, 'rev-parse', 'refs/remotes/upstream/main')
    found = hook.scan(str(f), [('refs/heads/b', tip, 'refs/heads/b', ZERO)], NAMES, 'origin', bases=[newer])
    assert found == []


# --- the push's own destination, long path lists, odd answers, and main

def test_a_push_to_a_url_does_not_count_its_own_repository_as_upstream(tmp_path):
    r, tip = upstream_at(tmp_path)
    git(r, 'update-ref', 'refs/remotes/origin/main', tip)
    asked = []

    def run(*args):
        asked.append(' '.join(args))
        return '{"data":{"r0":{"isPrivate":false,"object":{"oid":"%s"}}}}' % tip
    bases = hook.public_bases(str(r), 'https://github.com/someone/winget-pkgs.git', run,
                              url='https://github.com/someone/winget-pkgs.git')
    assert bases == [tip]
    assert len(asked) == 1 and 'someone' not in asked[0]


def test_a_second_name_for_the_repository_pushed_to_is_not_upstream(tmp_path):
    r = repo(tmp_path)
    tip = commit(r, {'a.md': 'clean\n'})
    git(r, 'remote', 'add', 'origin', 'https://github.com/someone/winget-pkgs.git')
    git(r, 'remote', 'add', 'mine', 'git@github.com:Someone/winget-pkgs.git')
    git(r, 'update-ref', 'refs/remotes/mine/master', tip)

    def run(*args):
        raise AssertionError(f'asked: {args}')
    assert hook.public_bases(str(r), 'origin', run, url='https://github.com/someone/winget-pkgs.git') == []


def test_a_destination_that_is_not_a_github_url_gives_no_upstream(tmp_path):
    r, tip = upstream_at(tmp_path)

    def run(*args):
        raise AssertionError(f'asked: {args}')
    assert hook.public_bases(str(r), 'origin', run, url='gh-alias:someone/winget-pkgs') == []


def fast_import(r, script):
    subprocess.run(['git', 'fast-import', '--quiet'], cwd=r, input=script.encode('utf-8'), check=True,
                   capture_output=True)


def test_a_fork_with_many_long_changed_paths_is_scanned_without_failing(tmp_path):
    """Two hundred paths of two hundred characters overflow Windows' 32767-character command line."""
    r = repo(tmp_path)
    paths = [('d' * 120) + f'/{i:03d}' + ('f' * 80) + '.yaml' for i in range(300)]

    def tree(text_of):
        return ''.join(f'M 100644 inline {p}\ndata {len(text_of(p).encode())}\n{text_of(p)}\n' for p in paths)
    who = 'committer t <t@example.com> 0 +0000\n'
    fast_import(r, f'commit refs/heads/up\n{who}data 2\nup\n{tree(lambda p: "x")}\n'
                   f'commit refs/heads/main\n{who}data 3\nme\nfrom refs/heads/up\n'
                   f'{tree(lambda p: "hiddenrepo" if p == paths[7] else "y")}\n')
    base, tip = git(r, 'rev-parse', 'refs/heads/up'), git(r, 'rev-parse', 'refs/heads/main')
    found = hook.scan(str(r), [('refs/heads/main', tip, 'refs/heads/main', base)], NAMES, 'origin', bases=[base])
    assert {(x['path'], x['id']) for x in found} == {(paths[7], ident('hiddenrepo'))}


import pytest


@pytest.mark.parametrize('answer', ['not json', '[1]', '"text"', '{"data":"text"}', '{"data":{"r0":"text"}}',
                                    '{"data":{"r0":{"isPrivate":false,"object":"text"}}}'])
def test_an_answer_of_an_unexpected_shape_gives_no_upstream(tmp_path, answer):
    r, tip = upstream_at(tmp_path)
    assert hook.public_bases(str(r), 'origin', graphql(answer)) == []


def test_main_hands_the_pushed_remote_and_url_to_the_upstream_check(tmp_path, monkeypatch):
    import io
    import sys
    base, f = fork(tmp_path)
    tip = commit(f, {'manifests/m/mine/b.yaml': 'clean\n'})
    calls = []

    def bases(repo, remote, run=None, url=''):
        calls.append((remote, url))
        return answer
    monkeypatch.setattr(hook, 'load_names', lambda: dict(NAMES))
    monkeypatch.setattr(hook, '_ssh_kinds', lambda: {})
    monkeypatch.setattr(hook, 'public_bases', bases)
    monkeypatch.chdir(f)
    push = f'refs/heads/b {tip} refs/heads/b {ZERO}\n'
    argv = ['repo-names.py', 'origin', 'https://github.com/someone/fork.git']
    for answer, expected in (([base], 0), ([], 1)):
        monkeypatch.setattr(sys, 'stdin', io.StringIO(push))
        assert hook.main(argv) == expected
    assert calls == [('origin', 'https://github.com/someone/fork.git')] * 2
