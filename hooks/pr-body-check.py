"""PreToolUse on `gh pr create` and `gh pr edit`: refuse a body that breaks pull-request's mechanical rules.

Refused in every repository, because each is wrong at either scale:
  - a github.com `blob/` link whose ref is not a full commit hash, since its line moves;
  - a line broken with two trailing spaces or a backslash, outside fenced code;
  - a heading named verified, confirmed or 検証, unless the repository's own
    pull request template has that heading.

The rest belongs to the small scale only, and is refused only when the scale is known:
small when the receiving repository's owner is the signed-in gh user, with or without
a pull request template; large when the owner is someone else and there is a template.
The receiving repository is the one a pull request URL given to `gh pr edit` names, else
-R/--repo, else GH_REPO, else the one `gh repo set-default` chose, else the first of the
upstream, github and origin remotes. gh without a terminal takes that remote; with one and
no default, it takes the one repository the remotes and their parents make, and stops to
ask for a default when they make more than one. The receiving repository is told only for
a line in the forms the hook recognises (recognised_commands) where gh is the command word,
no variable that may redirect gh is assigned for it, and no earlier command moves (moves);
and not for a host other than github.com or two defaults. An untold call keeps the default
branch's rule: a long first body to a repository it guesses is the user's own, with no
template, is refused, and the rest comes as context. A
repository of the user's own found among those remotes counts as theirs only when GitHub
says it is not a fork, since a pull request from a fork's clone is usually meant for its
parent, someone else's repository. The template is the clone's, and there is none when the
receiving repository is none of its remotes.
On the small scale a first body over 120 characters on `gh pr create` is refused
(pull-request's procedure, step 1). Where the clone's template also has headings, the
template names what the body may say beyond the diff and every heading in it may be
deleted, so these are refused too:
  - a heading the template does not have;
  - more than one paragraph before the first heading, or in a body with none, since a
    body that runs on without headings is the one the sections are there to divide;
  - a heading with nothing under it, since a section with nothing to say is deleted.
A list or a code block continues the paragraph before it, the text right after a code
block continues it too, and a comment line left from the template is not a paragraph.
A comment is a line that starts with `<!--`; one never closed hides the rest of the body
from these section rules, not from the rules refused in every repository, and a `<!--`
in the middle of a line starts no comment.
Someone else's repository without a template, an owner or user that cannot be read, or
a body the shell builds (`$(...)`, a heredoc) gets context instead of a refusal, because
the cues do not settle it: such a repository may be small or large. Where the scale is
not known, what the small scale would refuse is given as context.

Reads the hook input on stdin. Prints a deny verdict, a context, or nothing.
Environment: PR_BODY_CHECK_GH_USER replaces `gh config get user`, and PR_BODY_CHECK_FORK
('true', 'false', or empty for unreadable) replaces the fork lookup (tests).
"""
import json
import os
import re
import shlex
import subprocess
import sys
import urllib.parse

FIRST_BODY_LIMIT = 120
UNPINNED = re.compile(r'https://github\.com/[^/\s]+/[^/\s]+/blob/(?![0-9a-f]{40}/)[^\s)>\]]+')
HARD_BREAK = re.compile(r'( {2,}|\\)$')
VERIFIED = re.compile(r'^#{1,6}\s*(.*\b(?:verified|verification|confirmed)\b.*|.*(?:検証|確認済み).*)$', re.I)
HEADING = re.compile(r'^#{1,6}\s*(.+?)\s*#*\s*$')
TEMPLATES = ('.github/pull_request_template.md', 'pull_request_template.md', 'docs/pull_request_template.md')
TEMPLATE_DIRS = ('.github/PULL_REQUEST_TEMPLATE', 'PULL_REQUEST_TEMPLATE', 'docs/PULL_REQUEST_TEMPLATE')
REMOTE = re.compile(r'(?:^|//|@)(?:www\.|ssh\.)?github\.com(?::\d+)?[:/]([^/\s]+)/([^/\s]+?)(?:\.git)?/?$', re.I)
GITHUB_HOSTS = ('github.com', 'www.github.com')
VALUE_LETTERS = 'aBbFHlmprRTt'
LONG_SWITCHES = ('--draft', '--dry-run', '--editor', '--fill', '--fill-first', '--fill-verbose',
                 '--no-maintainer-edit', '--web', '--remove-milestone', '--help')
ASSIGNMENT = re.compile(r'^([A-Za-z_][A-Za-z0-9_]*)=(.*)$', re.S)
RESERVED = ('{', '}', '!', 'if', 'then', 'elif', 'else', 'fi', 'while', 'until', 'do', 'done', 'time')
PUNCTUATION = '();<>|&\n'
SEPARATORS = ('&&', '||', ';', '|')
BASH_BUILTINS = ('.', ':', '[', 'alias', 'bg', 'bind', 'break', 'builtin', 'caller', 'cd', 'command',
                 'compgen', 'complete', 'compopt', 'continue', 'declare', 'dirs', 'disown', 'echo', 'enable',
                 'eval', 'exec', 'exit', 'export', 'false', 'fc', 'fg', 'getopts', 'hash', 'help', 'history',
                 'jobs', 'kill', 'let', 'local', 'logout', 'mapfile', 'popd', 'printf', 'pushd', 'pwd', 'read',
                 'readarray', 'readonly', 'return', 'set', 'shift', 'shopt', 'source', 'suspend', 'test',
                 'times', 'trap', 'true', 'type', 'typeset', 'ulimit', 'umask', 'unalias', 'unset', 'wait')
HARMLESS_BUILTINS = (':', '[', 'bg', 'break', 'caller', 'continue', 'dirs', 'disown', 'echo', 'exit', 'false',
                     'fg', 'help', 'kill', 'logout', 'pwd', 'return', 'shift', 'suspend', 'test', 'times', 'true',
                     'type', 'ulimit', 'umask', 'wait')
HARMLESS_GIT = ('add', 'commit', 'push', 'pull', 'fetch', 'diff', 'status', 'log', 'show', 'restore', 'switch',
                'checkout', 'stash', 'rm', 'reset', 'branch', 'tag', 'merge')
HARMLESS_GIT_OPTIONS = ('-m', '-a', '-am', '--amend', '--no-edit', '-A', '--all', '-u', '--set-upstream', '-q',
                        '--quiet', '-s', '--short', '--stat', '--cached', '--staged', '-v', '--verbose', '-p',
                        '--patch', '-n', '--oneline', '-f', '--force-with-lease', '-b', '-c', '-d', '-D', '--hard',
                        '--soft', '--no-verify', '--')
HARMLESS_GH = {'pr': ('view', 'list', 'status', 'checks', 'diff', 'create', 'edit', 'comment'),
               'issue': ('view', 'list', 'status', 'create', 'comment')}
HARMLESS_PROGRAMS = ('ls', 'cat', 'wc', 'sleep')
HARMLESS_VARIABLES = ('GH_PAGER', 'GH_EDITOR', 'GH_BROWSER', 'GH_DEBUG', 'GH_PROMPT_DISABLED',
                      'GH_NO_UPDATE_NOTIFIER', 'GH_SPINNER_DISABLED', 'GIT_EDITOR', 'GIT_PAGER',
                      'GIT_TERMINAL_PROMPT')


def redirecting(name):
    """Whether a variable may change which repository, host, account or configuration gh or
    git reads: the home and configuration directories, a GitHub token, and every GH_ and GIT_
    variable but a pager, an editor, a browser, a prompt or a debug switch."""
    return (name in ('HOME', 'XDG_CONFIG_HOME', 'APPDATA', 'LOCALAPPDATA', 'USERPROFILE', 'GITHUB_TOKEN',
                     'GITHUB_ENTERPRISE_TOKEN')
            or name.startswith(('GH_', 'GIT_')) and name not in HARMLESS_VARIABLES)


def comments_removed(text):
    """text without its comments: a # that starts a word outside quotes runs to the end of its line."""
    out, quote = [], None
    i = 0
    while i < len(text):
        char = text[i]
        if quote:
            quote = None if char == quote else quote
        elif char in '"\'':
            quote = char
        elif char == '#' and (not out or out[-1] in ' \t\n' + PUNCTUATION):
            while i < len(text) and text[i] != '\n':
                i += 1
            continue
        out.append(char)
        i += 1
    return ''.join(out)


def unquoted_operators(text):
    """The runs of operator characters outside quotes, in order, as shlex groups them."""
    runs, run, quote = [], '', None
    for char in text:
        if quote:
            quote = None if char == quote else quote
        elif char in '"\'':
            quote = char
        elif char in PUNCTUATION:
            run += char
            continue
        if run:
            runs.append(run)
            run = ''
    return runs + [run] if run else runs


def quotes_whole(command):
    """Whether every quote in command opens at the start of a word or after its = and closes at
    its end, so that no quote joins with plain text into one word the hook cannot see whole."""
    quote, edges = None, ' \t\n' + PUNCTUATION
    for at, char in enumerate(command):
        if quote:
            if char == quote:
                quote = None
                if command[at + 1:at + 2] not in ('', *edges):
                    return False
        elif char in '"\'':
            if at and command[at - 1] not in edges + '=':
                return False
            quote = char
    return True


def continuations_only(command):
    """Whether every backslash in command is outside quotes and right before a newline, the
    one place every bash reads it as joining two lines."""
    quote = None
    for at, char in enumerate(command):
        if quote:
            quote = None if char == quote else quote
            if char == '\\':
                return False
        elif char in '"\'':
            quote = char
        elif char == '\\' and command[at + 1:at + 2] != '\n':
            return False
    return True


QUOTED_RESERVED = re.compile(r"""(['"])(?:%s)\1""" % '|'.join(re.escape(w) for w in (*RESERVED, 'for', 'in', 'case', 'esac')))


def expands(command):
    """Whether bash would expand or reread a word the hook reads as it stands: a brace, a
    glob or a tilde outside quotes (a lone { or } excepted), or a reserved word in quotes,
    which bash runs as a command where the hook would close a compound command."""
    if QUOTED_RESERVED.search(command):
        return True
    quote = None
    for at, char in enumerate(command):
        if quote:
            quote = None if char == quote else quote
        elif char in '"\'':
            quote = char
        elif char in '*?[]~':
            return True
        elif char in '{}':
            before, after = command[at - 1:at] if at else ' ', command[at + 1:at + 2] or ' '
            if not (before in ' \t\n;&|' and after in ' \t\n;&|'):
                return True
    return False


def recognised_commands(command):
    """The simple commands of command, each as (assignments, words), or None where the line
    holds a form the hook does not model.

    Recognised: words, single and double quotes with no expansion in them, backslash-newline,
    the separators &&, ||, ;, | and newline, the reserved words that open and close a compound
    command, `time -p`, and NAME=value assignments. Anything else (a $, a backslash, a
    comment, a redirection, a subshell, a background &, a quoted word made only of operator
    characters, an assignment in a form the shell spells otherwise, or a variable gh reads
    written in another case) makes the line unrecognised."""
    if '\r' in command or not continuations_only(command) or not quotes_whole(command) or expands(command):
        return None
    text = command.replace('\\\n', '')
    if any(char in text for char in '$\\`') or comments_removed(text) != text:
        return None
    lexer = shlex.shlex(text, posix=True, punctuation_chars=PUNCTUATION)
    lexer.whitespace = ' \t\r'
    lexer.whitespace_split = True
    lexer.commenters = ''
    tokens = list(lexer)
    operators = [token for token in tokens if set(token) <= set(PUNCTUATION)]
    if operators != unquoted_operators(text):
        return None
    found, current = [], []
    for token in tokens:
        if token in operators:
            if token.replace('\n', '') not in ('', *SEPARATORS):
                return None
            found.append((current, token == '|'))
            current = []
        else:
            current.append(token)
    found.append((current, False))
    commands, depth = [], 0
    for words, piped in found:
        at = 0
        while at < len(words) and words[at] in RESERVED:
            depth += {'while': 1, 'until': 1, 'done': -1}.get(words[at], 0)
            at += 1
            if words[at - 1] == 'time' and words[at:at + 1] == ['-p']:
                at += 1
        depth += words[at:at + 1] == ['for']
        first = at
        while at < len(words) and ASSIGNMENT.match(words[at]):
            at += 1
        assignments = dict(ASSIGNMENT.match(w).groups() for w in words[first:at])
        if any(name != name.upper() and redirecting(name.upper()) for name in assignments):
            return None
        if at < len(words) and '=' in words[at]:
            return None
        commands.append((assignments, words[at:], depth > 0, piped))
    return commands


def moves(assignments, words):
    """Whether a simple command run before gh may change which repository gh reads.

    Nothing moves only where the hook can vouch for it: an assignment alone of a variable
    that does not redirect, a bash builtin in HARMLESS_BUILTINS, a `for` loop over a variable
    that does not redirect, a program in HARMLESS_PROGRAMS with no option, git with a
    subcommand in HARMLESS_GIT straight after it and only HARMLESS_GIT_OPTIONS, or gh with a
    pair in HARMLESS_GH. Everything else may move the directory, the environment, the
    remotes or the account (cd, export, jobs -x, env, xargs, sort -o, git -c, git fetch
    --upload-pack, an editor assigned to git), so it moves."""
    if not words:
        return any(map(redirecting, assignments))
    if assignments:
        return True
    if words[0] in BASH_BUILTINS:
        return words[0] not in HARMLESS_BUILTINS
    if words[0] == 'for':
        return len(words) < 2 or redirecting(words[1].upper())
    if words[0] == 'git':
        return words[1:2] == [] or words[1] not in HARMLESS_GIT or not harmless_git_options(words[1], words[2:])
    if words[0] == 'gh':
        return words[1:2] == [] or words[2:3] == [] or words[2] not in HARMLESS_GH.get(words[1], ())
    return words[0] not in HARMLESS_PROGRAMS or any(word.startswith('-') for word in words[1:])


def harmless_git_options(subcommand, words):
    """Whether every option in a git subcommand's words is in HARMLESS_GIT_OPTIONS; the word
    after -m is a message only where -m takes one: commit, tag, merge, stash push and stash save."""
    after_message = False
    for word in words:
        if after_message:
            after_message = False
        elif word.startswith('-'):
            if word not in HARMLESS_GIT_OPTIONS:
                return False
            after_message = word in ('-m', '-am') and (
                subcommand in ('commit', 'tag', 'merge') or subcommand == 'stash' and words[:1] in (['push'], ['save']))
    return True


def whole_line_calls(command):
    """[(subcommand, arguments)] of every `gh pr create|edit` read the default branch's way:
    the whole line split as one, gh found anywhere, its arguments up to the next separator."""
    tokens = shlex.split(command)
    calls = []
    for i in range(len(tokens) - 2):
        if tokens[i] == 'gh' and tokens[i + 1] == 'pr' and tokens[i + 2] in ('create', 'edit'):
            rest = []
            for token in tokens[i + 3:]:
                if token in SEPARATORS:
                    break
                rest.append(token)
            calls.append((tokens[i + 2], rest))
    return calls


def gh_pr_calls(command):
    """[(subcommand, arguments, variables)] of every `gh pr create|edit` in command.

    variables holds the assignments of gh's own simple command, and is None where the
    receiving repository is untold: the line is not one recognised_commands reads, gh is not
    the command word of its simple command, gh's assignments set a redirecting variable other
    than GH_REPO, or an earlier simple command moves (see moves). An untold call is read the
    default branch's way (whole_line_calls).

    Raises ValueError when the shell builds the command in a way shlex cannot split."""
    if not re.search(r'\bgh\s+pr\s+(create|edit)\b', command):
        return []
    if '$(' in command or '`' in command or '<<' in command:
        raise ValueError('the shell builds this command')
    commands = recognised_commands(command)
    calls, wrapped = [], False
    for index, (assignments, words, in_loop, piped) in enumerate(commands or []):
        if words[:2] == ['gh', 'pr'] and words[2:3] in (['create'], ['edit']):
            told = (not in_loop and not piped
                    and not any(redirecting(name) and name != 'GH_REPO' for name in assignments)
                    and not any(moves(a, w) for a, w, _, _ in commands[:index]))
            calls.append((words[2], words[3:], assignments if told else None))
        elif words[:1] and words[0] not in HARMLESS_BUILTINS and any(
                words[i:i + 2] == ['gh', 'pr'] and words[i + 2:i + 3] in (['create'], ['edit'])
                for i in range(1, len(words))):
            wrapped = True
    whole = whole_line_calls(command)
    if calls and not wrapped and len(calls) >= len(whole):
        return calls
    return [(*call, None) for call in whole] + [(sub, args, None) for sub, args, _ in calls]


def read_flags(args):
    """({flag: value}, positional arguments), read as gh's flag parser reads args.

    A flag that takes a value takes the next argument whatever it starts with, so a title
    such as `-webhook` is a value. Forms: `--x v`, `--x=v`, `-x v`, `-xv`, `-x=v`, and a
    group of switches closed by a flag that takes a value, such as `-dx v`."""
    values, positionals, i = {}, [], 0
    while i < len(args):
        arg, i = args[i], i + 1
        if arg == '--':
            positionals.extend(args[i:])
            break
        if arg.startswith('--'):
            name, equals, value = arg.partition('=')
            if not equals and name not in LONG_SWITCHES and i < len(args):
                value, i = args[i], i + 1
            values.pop(name, None)
            values[name] = value
        elif arg.startswith('-') and len(arg) > 1:
            for at, letter in enumerate(arg[1:]):
                if letter in VALUE_LETTERS:
                    value = arg[2 + at:]
                    if value.startswith('='):
                        value = value[1:]
                    elif not value and i < len(args):
                        value, i = args[i], i + 1
                    values.pop('-' + letter, None)
                    values['-' + letter] = value
                    break
                values.pop('-' + letter, None)
                values['-' + letter] = ''
                if arg[2 + at:3 + at] == '=':
                    values['-' + letter] = arg[3 + at:]
                    break
        else:
            positionals.append(arg)
    return values, positionals


def option(args, *names):
    """The value of the last of names that args carry, as gh's parser keeps the last, or None."""
    found = [value for name, value in read_flags(args)[0].items() if name in names]
    return found[-1] if found else None


def positional(args):
    """The first argument that is neither a flag nor a flag's value, or None."""
    positionals = read_flags(args)[1]
    return positionals[0] if positionals else None


def body_of(args, cwd):
    """The body the call carries, or None when it carries none."""
    text = option(args, '--body', '-b')
    if text is not None:
        return text
    path = option(args, '--body-file', '-F')
    if path is None:
        return None
    if path == '-':
        raise ValueError('the body comes from standard input')
    with open(os.path.join(cwd, path), encoding='utf-8') as handle:
        return handle.read()


def git(cwd, *args):
    """git's output in cwd, its bytes read as UTF-8 with replacement, or '' when git fails or
    cannot be started there."""
    try:
        proc = subprocess.run(['git', '-C', cwd, *args], capture_output=True, timeout=10)
    except (OSError, ValueError, subprocess.SubprocessError):
        return ''
    return proc.stdout.decode('utf-8', 'replace').strip() if proc.returncode == 0 else ''


def remote_repo(cwd, remote):
    """(owner, name) of a remote on github.com, or None."""
    found = REMOTE.search(git(cwd, 'remote', 'get-url', remote))
    return (found.group(1), found.group(2)) if found else None


def go_lower(text):
    """text lowered rune by rune as Go's strings.ToLower does: the dotted capital I becomes i,
    where Python's lower() gives two characters."""
    return ''.join('i' if char == 'İ' else char.lower() for char in text)


def on_github(host):
    """Whether gh reads host as github.com: github.com or a name ending in .github.com, after
    percent-decoding and lowering it as Go does; a port makes it another host."""
    host = go_lower(urllib.parse.unquote(host))
    return host in GITHUB_HOSTS or host.endswith('.github.com')


def repository(text):
    """(owner, name) on github.com from a value gh reads as a repository, read as gh parses it,
    or None when it names another host or cannot be read. Never raises.

    OWNER/REPO and HOST/OWNER/REPO are split at their slashes; a URL or an SSH address is split
    by hand into authority and path after a git@ address is rewritten as an ssh URL, as gh does for that user only, its query
    and fragment dropped, its user taken off at the last @, its port dropped, and its host and
    path percent-decoded. The path, trimmed of slashes, holds exactly
    the owner and the name, the name without .git."""
    value = text.strip()
    if value.startswith('git@'):
        value = 'ssh://' + value.replace(':', '/', 1)
    if '://' in value:
        rest = value.split('://', 1)[1].split('#', 1)[0].split('?', 1)[0]
        authority, _, path = rest.partition('/')
        host = authority.rpartition('@')[2]
        if ':' in host and not host.startswith('['):
            host = host.rpartition(':')[0]
    else:
        parts = value.split('/')
        if len(parts) == 2:
            host, path = 'github.com', value
        elif len(parts) == 3:
            host, path = parts[0], '/'.join(parts[1:])
        else:
            return None
    if not on_github(host):
        return None
    segments = urllib.parse.unquote(path).strip('/').split('/')
    if len(segments) != 2:
        return None
    owner, name = segments[0], segments[1][:-len('.git')] if segments[1].endswith('.git') else segments[1]
    return (owner, name) if owner and name else None


def pull_request(text):
    """(host, owner, name) of a pull request URL, split as Go's url.Parse splits it, or None.

    The authority ends at the first /, ? or #, and the user is taken off at its last @ before
    anything is decoded; then the host and the path are percent-decoded, and the path must start
    /OWNER/NAME/pull/NUMBER."""
    found = re.match(r'^https?://([^/?#]*)([^?#]*)', text, re.I)
    if not found:
        return None
    host = go_lower(urllib.parse.unquote(found.group(1).rpartition('@')[2]))
    parts = urllib.parse.unquote(found.group(2)).split('/')
    if len(parts) < 5 or parts[0] or parts[3].lower() != 'pull' or not re.match(r'\d', parts[4]):
        return None
    owner, name = parts[1], parts[2]
    if not owner or not name or re.search(r'\s', owner + name):
        return None
    return host, owner, name


def receiving(subcommand, args, cwd, variables):
    """(owner, name, named) of the repository the pull request goes to, or None.

    named is True for a pull request URL given to edit as its argument, -R/--repo, GH_REPO
    (written before the command or in the environment), and the one default
    `gh repo set-default` wrote into remote.<name>.gh-resolved: "base" for that remote's
    repository, or owner/name with or without its host; as gh does, a default on a remote
    whose name has a dot or that has no address is passed over. Otherwise it is the first of the upstream, github and
    origin remotes, their names matched without regard to case, which gh takes without a
    terminal, and named is False. None where the command moves or sets GH_REPO before gh
    (variables is None), where there are two defaults or one on another host's remote, or
    where no remote is on github.com, and where an edit names a web address that does not split
    as a pull request URL. A None is judged by the default branch's rule."""
    if variables is None:
        return None
    pull = (positional(args) or '') if subcommand == 'edit' else ''
    found = pull_request(pull)
    if found:
        return (found[1], found[2], True) if found[0] in GITHUB_HOSTS else None
    if re.match(r'https?:', pull, re.I):
        return None
    named = option(args, '--repo', '-R')
    if not named:
        named = variables['GH_REPO'] if 'GH_REPO' in variables else os.environ.get('GH_REPO')
    if named:
        found = repository(named)
        return (*found, True) if found else None
    defaults = []
    for line in git(cwd, 'config', '--get-regexp', r'^remote\..*\.gh-resolved$').splitlines():
        key, _, value = line.partition(' ')
        remote = key[len('remote.'):-len('.gh-resolved')]
        if '.' in remote or not git(cwd, 'remote', 'get-url', remote):
            continue
        found = remote_repo(cwd, remote)
        defaults.append((found if value == 'base' else repository(value)) if found else None)
    if len(defaults) > 1:
        return None
    if defaults:
        return (*defaults[0], True) if defaults[0] else None
    names = {name.lower(): name for name in git(cwd, 'remote').split()}
    for remote in ('upstream', 'github', 'origin'):
        found = remote_repo(cwd, names[remote]) if remote in names else None
        if found:
            return (*found, False)
    return None


def is_fork(owner, name):
    """Whether GitHub records the repository as a fork, or None when that cannot be read."""
    if 'PR_BODY_CHECK_FORK' in os.environ:
        answer = os.environ['PR_BODY_CHECK_FORK']
    else:
        try:
            proc = subprocess.run(['gh', 'api', f'repos/{owner}/{name}', '--jq', '.fork'],
                                  capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            return None
        answer = proc.stdout.strip() if proc.returncode == 0 else ''
    return {'true': True, 'false': False}.get(answer)


def settled_owner(target, user):
    """The receiving repository's owner, or None where the pull request may go elsewhere.

    A guessed repository of the user's own that is a fork, or may be one, is not settled:
    a pull request from a fork's clone is usually meant for its parent, someone else's
    repository, even where gh without a terminal would send it to the fork itself."""
    if target is None:
        return None
    owner, name, named = target
    if named or not user or owner.lower() != user.lower():
        return owner
    return owner if is_fork(owner, name) is False else None


def receives_clone(target, cwd):
    """Whether the receiving repository is one of the clone's remotes, so its template is the clone's."""
    if target is None or not target[2]:
        return True
    repos = filter(None, (remote_repo(cwd, remote) for remote in git(cwd, 'remote').split()))
    return (target[0].lower(), target[1].lower()) in {(o.lower(), n.lower()) for o, n in repos}


def login():
    """The signed-in gh user, read from gh's own configuration, or None."""
    if 'PR_BODY_CHECK_GH_USER' in os.environ:
        return os.environ['PR_BODY_CHECK_GH_USER'] or None
    try:
        proc = subprocess.run(['gh', 'config', 'get', 'user', '-h', 'github.com'],
                              capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.stdout.strip() or None if proc.returncode == 0 else None


def template_of(cwd):
    """The text of the clone's pull request template(s), or None when it has none."""
    texts = []
    for path in TEMPLATES:
        for candidate in (path, path.upper(), path.replace('pull_request_template', 'PULL_REQUEST_TEMPLATE')):
            full = os.path.join(cwd, candidate)
            if os.path.isfile(full):
                texts.append(readable(full))
                break
    for folder in TEMPLATE_DIRS:
        full = os.path.join(cwd, folder)
        if os.path.isdir(full):
            try:
                names = sorted(os.listdir(full))
            except OSError:
                names = []
            texts.extend(readable(os.path.join(full, name)) for name in names
                         if os.path.isfile(os.path.join(full, name)))
    return '\n'.join(texts) if texts else None


def readable(path):
    """The text of a template file, or '' when it cannot be read; a template that cannot be read
    still marks the clone as one with a template."""
    try:
        with open(path, encoding='utf-8', errors='replace') as handle:
            return handle.read()
    except OSError:
        return ''


def scale(owner, login, template):
    """'small', 'large', or None when the two cues do not settle it."""
    if not owner or not login:
        return None
    own = owner.lower() == login.lower()
    if own:
        return 'small'
    if not own and template is not None:
        return 'large'
    return None


def guessed_owner(args, cwd):
    """The owner the default branch guessed: -R/--repo read as gh reads it where it can be, else
    as the default branch read it, else the upstream remote, else origin."""
    named = option(args, '--repo', '-R')
    if named:
        found = repository(named)
        if found:
            return found[0]
        return named.split('/')[-2] if '/' in named else None
    for remote in ('upstream', 'origin'):
        found = REMOTE.search(git(cwd, 'remote', 'get-url', remote))
        if found:
            return found.group(1)
    return None


def guessed_scale(owner, login, template):
    """The default branch's scale, kept for an untold call so that its refusal of a long first
    body stands: 'small' for the user's own repository without a template, 'large' for
    someone else's with one, otherwise None."""
    if not owner or not login:
        return None
    own = owner.lower() == login.lower()
    if own and template is None:
        return 'small'
    return 'large' if not own and template is not None else None


def outside_code(body):
    """(line number, line) for each line outside fenced code blocks."""
    fenced = False
    for number, line in enumerate(body.splitlines(), 1):
        if line.lstrip().startswith(('```', '~~~')):
            fenced = not fenced
            continue
        if not fenced:
            yield number, line


def headings(text):
    """The headings of text outside fenced code."""
    return [h.group(1) for h in (HEADING.match(line) for _, line in outside_code(text or '')) if h]


LIST_ITEM = re.compile(r'^\s*(?:[-*+]|\d+[.)])\s')


def sections(body):
    """[(heading or None, line number, kinds of its blocks)] for body, split at its headings.

    A block is a run of lines between blank lines: 'text', 'list', or 'code' for a fenced
    block, whose inside is never read. Comment lines (<!-- ... -->) are left out."""
    found = [(None, 0, [])]
    fenced = commented = False
    previous_blank = True
    for number, line in enumerate(body.splitlines(), 1):
        stripped = line.strip()
        if fenced:
            fenced = not stripped.startswith(('```', '~~~'))
            continue
        if commented or stripped.startswith('<!--'):
            commented = '-->' not in stripped
            continue
        heading = HEADING.match(line)
        if heading:
            found.append((heading.group(1), number, []))
            previous_blank = True
        elif stripped.startswith(('```', '~~~')):
            found[-1][2].append('code')
            fenced, previous_blank = True, False
        elif not stripped:
            previous_blank = True
        elif previous_blank:
            found[-1][2].append('list' if LIST_ITEM.match(line) else 'text')
            previous_blank = False
    return found


def paragraphs(kinds):
    """How many paragraphs a section's blocks make: a list or a code block continues the one
    before it, and so does the text right after a code block."""
    count = 0
    for i, kind in enumerate(kinds):
        continues = i > 0 and (kind in ('list', 'code') or kinds[i - 1] == 'code')
        count += not continues
    return count


def section_problems(body, template):
    """What the small scale refuses about the body's sections, when the template has headings."""
    names = headings(template)
    if not names:
        return []
    allowed = {h.lower() for h in names}
    listed = ', '.join(f'"{h}"' for h in names)
    found = []
    parts = sections(body)
    lead = paragraphs(parts[0][2])
    if lead > 1:
        where = 'before the first heading' if len(parts) > 1 else 'under no heading'
        found.append(f'{lead} paragraphs {where}; put each under the template\'s heading it answers '
                     'and delete the sections with nothing under them')
    for heading, number, kinds in parts[1:]:
        if heading.lower() not in allowed:
            found.append(f'line {number}: a "{heading}" section the pull request template does not have; '
                         f'the body takes only its headings ({listed}), or none')
        elif not kinds:
            found.append(f'line {number}: "{heading}" has nothing under it; delete the heading with the section')
    return found


def problems(body, template):
    allowed = {h.group(1).lower() for h in map(HEADING.match, (template or '').splitlines()) if h}
    found = []
    for number, line in outside_code(body):
        link = UNPINNED.search(line)
        if link:
            found.append(f'line {number}: {link.group(0)} is not pinned to a full commit hash; '
                         'link the line at the commit it was read at (press y on the file view)')
        if HARD_BREAK.search(line):
            found.append(f'line {number}: ends in two spaces or a backslash; '
                         'a newline already breaks the line in a pull request body')
        heading = HEADING.match(line)
        if heading and VERIFIED.match(line) and heading.group(1).lower() not in allowed:
            found.append(f'line {number}: a "{heading.group(1)}" section; '
                         'one line naming the condition and the result, the evidence in the commit, the test or a linked run')
    return found


def deny(reasons):
    return {'hookSpecificOutput': {
        'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
        'permissionDecisionReason': 'pull-request: ' + ' '.join(reasons)}}


def note(text):
    return {'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'additionalContext': 'pull-request: ' + text}}


def verdict(payload):
    """The hook's output for the whole command: the first refusal among its gh pr calls,
    else the first note, else None. Calls are judged in order and judging stops at the first
    refusal, so a slow read in a later call cannot hold back a refusal already found."""
    tool_input = payload.get('tool_input')
    command = tool_input.get('command') if isinstance(tool_input, dict) else None
    if not isinstance(command, str):
        return None
    cwd = payload.get('cwd') or os.getcwd()
    try:
        calls = gh_pr_calls(command)
    except ValueError as error:
        return note(f'the body could not be read ({error}), so its links, line breaks and headings were not checked; '
                    'write it to a file and pass it with --body-file.')
    first = None
    for call in calls:
        output = judged_safely(*call, cwd)
        if output and output['hookSpecificOutput'].get('permissionDecision') == 'deny':
            return output
        first = first or output
    return first


def judged_safely(subcommand, args, variables, cwd):
    """judged, and where reading the clone or the body raises, the call judged as untold, the
    way the default branch judged every call; a call that raises even then is judged in the
    folder the hook runs in, so the refusals owed in every repository stay."""
    try:
        return judged(subcommand, args, variables, cwd)
    except Exception:
        pass
    try:
        return judged(subcommand, args, None, cwd)
    except Exception:
        return judged(subcommand, args, None, os.getcwd())


def judged(subcommand, args, variables, cwd):
    """The hook's output for one gh pr call, or None."""
    try:
        body = body_of(args, cwd)
    except (ValueError, OSError) as error:
        return note(f'the body could not be read ({error}), so its links, line breaks and headings were not checked; '
                    'write it to a file and pass it with --body-file.')
    if body is None:
        return None
    target = receiving(subcommand, args, cwd, variables)
    template = template_of(cwd) if receives_clone(target, cwd) else None
    found = problems(body, template)
    sectioning = section_problems(body, template)
    long_first = subcommand == 'create' and len(body.strip()) > FIRST_BODY_LIMIT
    user = login() if sectioning or long_first else None
    if variables is None or target is None:
        size = 'small' if long_first and guessed_scale(guessed_owner(args, cwd), user, template) == 'small' else None
    else:
        size = scale(settled_owner(target, user), user, template) if sectioning or long_first else None
    if sectioning and size == 'small':
        found.extend(sectioning)
    elif sectioning and size is None and not found and not long_first:
        return note('the scale could not be told from the owner and the template; on a small repository '
                    'these would be refused: ' + ' '.join(sectioning))
    if long_first:
        if size == 'small':
            found.append(f'the first body is {len(body.strip())} characters; on a small repository open the draft '
                         f'with at most {FIRST_BODY_LIMIT} (the one thing the diff cannot say, or the issue it closes), '
                         'then put the full body in with gh pr edit --body-file')
        elif size is None and not found:
            return note(f'the first body is over {FIRST_BODY_LIMIT} characters and the scale could not be told '
                        'from the owner and the template; on a small repository open the draft with a short body, '
                        "on a large one fill the project's template in full.")
    return deny(found) if found else None


def main():
    try:
        payload = json.loads(sys.stdin.buffer.read().decode('utf-8'))
    except ValueError:
        return
    out = verdict(payload) if isinstance(payload, dict) else None
    if out:
        sys.stdout.buffer.write(json.dumps(out, ensure_ascii=False).encode('utf-8', 'replace'))


if __name__ == '__main__':
    main()
