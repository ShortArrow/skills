"""Gate: a living document follows the surface it describes, in the same commit.

clean-docs sets the rule this enforces — a living document follows its source, a
record freezes when written — and the moment it is missed is the push, because a
surface change and its documentation are correct separately and wrong together.

    docs-follow.py   PreToolUse on Bash: refuse git push while an outgoing commit
                     changes a surface (a skill body, a hook, a script, the
                     marketplace) and no living document changed with it.

A surface is code or configuration a reader depends on. A .json file is one only
where Claude Code or a hook reads it: under hooks/, scripts/ or .claude-plugin/, a
plugin.json, hooks.json, marketplace.json or .mcp.json, or .claude/settings.json;
editor settings and a package manifest are not. A document is a living
document that can follow one: a README, a CONTRIBUTING, a skill, anything under docs/. A record
(CHANGELOG, release notes) is frozen when written, so touching one never
satisfies the gate. Tests and fixtures are neither: they follow the code by
being run, not by being read. A test is one under a folder named tests, test,
__tests__ or spec at any depth, or one named the way a test runner finds it, so
a commit that adds only a test passes wherever the repository keeps its tests.

Staleness is judged from commits rather than mtime, after i18n-parity: a
checkout does not preserve modification times, so an mtime comparison passes on
a fresh clone whatever the state. For the same reason the exception is declared
as a full commit sha in docs-follow-exceptions.txt, never as a path — a path
would be a permanent hole, while a sha stops matching as soon as the next commit
touches the file.

A push is judged by what it sends: the source side of each refspec it names,
or the branch checked out when it names none. A branch with no upstream is
judged by the commits no remote has yet, and `git -C <dir> push` by <dir>. An unreadable repository lets the call through. The gate is a check on the agent,
not a lock on the user.
"""
import json
import ntpath
import os
import re
import shlex
import subprocess
import sys

PUSH = re.compile(r'\bgit\b(?:\s+(?:-[cC]\s+\S+|-(?![cC]\s|-)[\w-]+(?:=\S+)?|--[\w-]+(?:=\S+)?))*\s+push\b')
FULL_SHA = re.compile(r'^([0-9a-f]{40})\s+(\S.*)$')

SURFACE = ('hooks/', 'scripts/', '.claude-plugin/')
DOCUMENT = ('readme', 'docs/', 'contributing')
RECORDS = ('changelog.md', 'release-notes.md')
SURFACE_JSON = ('plugin.json', 'hooks.json', 'marketplace.json', '.mcp.json')
EXCEPTIONS = 'hooks/docs-follow-exceptions.txt'
TEST_FOLDERS = {'tests', 'test', '__tests__', 'spec'}
TEST_NAME = re.compile(r'^(test_.+\.py|.+_test\.(py|go)|conftest\.py|.+\.(test|spec)\.(js|mjs|cjs|ts)|.+\.tests\.ps1)$')

REASON = (
    'Not yet: {count} outgoing commit(s) change a surface with no living document following in the '
    'same commit ({names}). clean-docs: a living document follows its source, so the skill body, '
    'README or docs/ page that describes the changed behaviour belongs in the commit that changes '
    'it. Amend the commit to carry the document, or, when nothing needs to follow (an internal '
    'rename, wiring only), add the full 40-character sha and the reason to '
    'hooks/docs-follow-exceptions.txt and push again.'
)


SPENT = (
    ' Spent entries in hooks/docs-follow-exceptions.txt, matching no outgoing commit ({names}): '
    'delete them, since an expired entry reads exactly like a working one.'
)


def classify(path):
    """Surface, document, record, or neither. Order matters: a record looks like a document."""
    p = path.replace('\\', '/').lower()
    if os.path.basename(p) in RECORDS:
        return 'record'
    if p.startswith('tests/') or p == EXCEPTIONS:
        return None
    if not p.endswith('.md') and is_test(p):
        return None
    if p.startswith(SURFACE):
        return 'surface'
    if p.startswith('skills/') and p.endswith('.md'):
        return 'document'
    if any(k in p for k in DOCUMENT) and p.endswith('.md'):
        return 'document'
    if p.endswith(('.py', '.sh', '.ps1')):
        return 'surface'
    if p.endswith('.json') and (os.path.basename(p) in SURFACE_JSON or p.endswith('.claude/settings.json')):
        return 'surface'
    return None


def is_test(path):
    """A test or its fixture wherever the repository keeps it: under a folder named for
    tests at any depth, or named the way a test runner finds it."""
    *folders, name = path.split('/')
    return bool(TEST_FOLDERS & set(folders)) or bool(TEST_NAME.match(name))


def parse_exceptions(text):
    """Full shas only, each with a reason beside it. An entry with no reason is a silenced check."""
    out = set()
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        m = FULL_SHA.match(line)
        if m:
            out.add(m.group(1))
    return out


def unfollowed(commits, excused=frozenset()):
    """The commits that change a surface with no living document in the same commit."""
    left = []
    for commit in commits:
        if commit['sha'] in excused:
            continue
        kinds = {classify(p) for p in commit['paths']}
        if 'surface' in kinds and 'document' not in kinds:
            left.append(commit)
    return left


def spent(commits, excused):
    """Entries that match no outgoing commit, so the reader can delete them.

    An expired entry does nothing and reads exactly like a working one, so every
    refusal names the ones no longer in use.
    """
    outgoing_shas = {c['sha'] for c in commits}
    return {sha for sha in excused if sha not in outgoing_shas}


def paths_of(name_only):
    """The paths in a `git show --name-only` output, dropping what is not one.

    git writes the signature banner for a signed commit to stdout on some
    platforms, so the output of a verified commit begins with `gpg:` lines. They
    classify as neither surface nor document and are harmless on their own, but a
    line that is not a path has no business being counted as one.
    """
    out = []
    for line in name_only.split('\n'):
        line = line.strip()
        if not line or line.startswith('gpg:') or line.startswith('Primary key fingerprint'):
            continue
        out.append(line)
    return out


CD_WORDS = ('cd', 'chdir', 'pushd', 'set-location', 'sl', 'push-location')
SEPARATORS = ('&&', '||', ';', '|', '&', '(', ')', ';;')
ASSIGNMENT = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*=')
DRIVE = re.compile(r'^/([A-Za-z])(?=/|$)')


def _simple_commands(command):
    """The command line cut into its simple commands, each a list of words."""
    lexer = shlex.shlex(command.replace('\r', '').replace('\n', ';'),
                        posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    current = []
    for token in lexer:
        if token in SEPARATORS or set(token) <= set('&|;()'):
            if current:
                yield current
            current = []
        else:
            current.append(token)
    if current:
        yield current


def _move(base, arg, windows):
    """Where `arg` leads from `base`; a Git Bash `/v/...` is drive V: on Windows, and Windows
    paths are joined by Windows' rules whichever system reads them."""
    arg = os.path.expanduser(arg)
    if windows:
        arg = DRIVE.sub(lambda m: m.group(1).upper() + ':', arg)
    paths = ntpath if windows else os.path
    return paths.normpath(paths.join(base, arg))


def push_target(command, cwd, windows=os.name == 'nt'):
    """The directory the first `git push` in `command` runs in, or None.

    The hook's cwd is the session's. A `cd` earlier in the line and git's own -C
    move the push elsewhere, and the commits to read are that repository's. None
    when the line has no push or names a place this cannot follow (`cd -`).
    """
    found = first_push(command, cwd, windows)
    return found[0] if found else None


def first_push(command, cwd, windows=os.name == 'nt'):
    """(directory, words after `push`) for the first `git push` in `command`, or None."""
    here = os.path.normpath(cwd)
    for words in _simple_commands(command):
        while words and ASSIGNMENT.match(words[0]):
            words = words[1:]
        if not words:
            continue
        head = words[0].lower()
        if head in CD_WORDS:
            args = [w for w in words[1:] if not (w.startswith('-') and len(w) > 1)]
            if args and args[0] == '-':
                return None
            here = _move(here, args[0], windows) if args else os.path.expanduser('~')
            continue
        if head not in ('git', 'git.exe'):
            continue
        where, rest = here, words[1:]
        while rest and rest[0].startswith('-'):
            option = rest.pop(0)
            if option in ('-C', '-c') and rest:
                value = rest.pop(0)
                if option == '-C':
                    where = _move(where, value, windows)
        if rest and rest[0] == 'push':
            return where, rest[1:]
    return None


def git(cwd, *args):
    proc = subprocess.run(('git',) + args, cwd=cwd, capture_output=True, text=True, timeout=20)
    if proc.returncode != 0:
        raise OSError(proc.stderr.strip() or 'git failed')
    return proc.stdout


PUSH_VALUE_OPTIONS = ('--repo', '-o', '--push-option', '--receive-pack', '--exec')


def pushed_sources(args):
    """(remote, sources) for the words after `push`: the remote it names, and the
    rev-list arguments for what it sends.

    sources is None when no refspec is named, so the push sends the branch checked
    out; it is empty when the push only deletes (`--delete`, `:branch`). A refspec is
    judged by its source side, without a leading `+`."""
    positional, every, deleting = [], None, False
    words = list(args)
    while words:
        word = words.pop(0)
        if word == '--':
            positional += words
            break
        if word.startswith('-') and len(word) > 1:
            name = word.split('=', 1)[0]
            if name in ('--all', '--branches'):
                every = '--branches'
            elif name == '--mirror':
                every = '--all'
            elif name == '--tags' and not every:
                every = '--tags'
            elif name in ('-d', '--delete'):
                deleting = True
            elif '=' not in word and name in PUSH_VALUE_OPTIONS and words:
                words.pop(0)
            continue
        positional.append(word)
    remote, refspecs = (positional[0] if positional else None), positional[1:]
    if deleting:
        return remote, []
    if every:
        return remote, [every]
    if not refspecs:
        return remote, None
    sources = []
    for spec in refspecs:
        source = spec.lstrip('+').split(':', 1)[0]
        if '*' in source:
            sources.append('--glob=' + (source if source.startswith('refs/') else 'refs/heads/' + source))
        elif source:
            sources.append(source)
    return remote, sources


def outgoing(cwd, args=()):
    """The commits a push would send, newest first, each with the paths it touched.

    `args` are the words after `push`. A push that names a refspec sends its source,
    whatever branch is checked out; one that names none sends the branch checked out.
    Without an upstream, as on a branch's first push, that is every commit no
    remote has yet. A commit any branch of the remote already has is not sent,
    so it is left out: a branch that merged main does not answer for main's commits."""
    remote, sources = pushed_sources(args)
    if sources is not None:
        if not sources:
            return []
        known = git(cwd, 'remote').split()
        exclude = f'--remotes={remote}' if remote in known else '--remotes'
        shas = git(cwd, 'rev-list', *sources, '--not', exclude, '--').split()
        return [{'sha': sha, 'paths': commit_paths(cwd, sha)} for sha in shas]
    try:
        upstream = git(cwd, 'rev-parse', '--abbrev-ref', '--symbolic-full-name', '@{upstream}').strip()
        branch = git(cwd, 'rev-parse', '--abbrev-ref', 'HEAD').strip()
        remote = git(cwd, 'config', '--get', f'branch.{branch}.remote').strip()
        shas = git(cwd, 'rev-list', f'{upstream}..HEAD', '--not', f'--remotes={remote}').split()
    except OSError:
        shas = git(cwd, 'rev-list', 'HEAD', '--not', '--remotes').split()
    return [{'sha': sha, 'paths': commit_paths(cwd, sha)} for sha in shas]


def commit_paths(cwd, sha):
    """The paths a commit changed itself.

    For a merge that is what its combined diff (--cc) shows: a file the merge only
    took from one side or combined from both has no hunk there, though --name-only
    lists it, and a line the merge wrote while resolving a conflict has one."""
    parents = git(cwd, 'rev-list', '--parents', '-n', '1', sha).split()[1:]
    if len(parents) < 2:
        return paths_of(git(cwd, 'show', '--no-show-signature', '--pretty=format:', '--name-only', sha))
    combined = git(cwd, 'show', '--no-show-signature', '--pretty=format:', '--cc', sha)
    return [line[len('diff --cc '):].strip() for line in combined.splitlines() if line.startswith('diff --cc ')]


def exceptions(cwd):
    path = os.path.join(cwd, *EXCEPTIONS.split('/'))
    try:
        with open(path, encoding='utf-8') as f:
            return parse_exceptions(f.read())
    except OSError:
        return set()


def push_verdict(payload, commits, excused=frozenset()):
    command = (payload.get('tool_input') or {}).get('command') or ''
    if not PUSH.search(command):
        return None
    left = unfollowed(commits, excused)
    if not left:
        return None
    names = ', '.join(c['sha'][:7] for c in left)
    reason = REASON.format(count=len(left), names=names)
    stale = spent(commits, excused)
    if stale:
        reason += SPENT.format(names=', '.join(sorted(s[:7] for s in stale)))
    return {'hookSpecificOutput': {
        'hookEventName': 'PreToolUse',
        'permissionDecision': 'deny',
        'permissionDecisionReason': reason,
    }}


def main():
    """Read git only when the call is a push; every other Bash call passes here."""
    try:
        payload = json.loads(sys.stdin.buffer.read().decode('utf-8'))
        if not isinstance(payload, dict):
            return
        command = (payload.get('tool_input') or {}).get('command') or ''
        if not PUSH.search(command):
            return
        found = first_push(command, payload.get('cwd') or os.getcwd())
        if found is None:
            return
        cwd, args = found
        commits = outgoing(cwd, args)
        excused = exceptions(cwd)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        return
    out = push_verdict(payload, commits, excused)
    if out:
        sys.stdout.buffer.write(json.dumps(out, ensure_ascii=False).encode('utf-8'))


if __name__ == '__main__':
    main()
