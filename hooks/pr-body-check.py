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
ask for a default when they make more than one. The receiving repository is not told where
gh may read another one than the hook would: gh run under a command other than command or
exec, a variable that may redirect gh assigned for it (HOME, XDG_CONFIG_HOME, a GH_ or GIT_
variable other than GH_REPO and the pager, editor, browser, prompt and debug ones), an
earlier simple command that is cd, pushd, popd, source, . or eval (also behind builtin or
command), that declares, exports or unsets such a variable or GH_REPO, or that only assigns
one, a host other than github.com, or two defaults. The line is read without its comments
and backslash-newlines, cut at the control operators and newlines, with redirections taken
out and the reserved words that open a compound command passed over; only the command
position of each simple command is read, and the arguments of the declaring builtins. A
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

FIRST_BODY_LIMIT = 120
UNPINNED = re.compile(r'https://github\.com/[^/\s]+/[^/\s]+/blob/(?![0-9a-f]{40}/)[^\s)>\]]+')
HARD_BREAK = re.compile(r'( {2,}|\\)$')
VERIFIED = re.compile(r'^#{1,6}\s*(.*\b(?:verified|verification|confirmed)\b.*|.*(?:検証|確認済み).*)$', re.I)
HEADING = re.compile(r'^#{1,6}\s*(.+?)\s*#*\s*$')
TEMPLATES = ('.github/pull_request_template.md', 'pull_request_template.md', 'docs/pull_request_template.md')
TEMPLATE_DIRS = ('.github/PULL_REQUEST_TEMPLATE', 'PULL_REQUEST_TEMPLATE', 'docs/PULL_REQUEST_TEMPLATE')
REMOTE = re.compile(r'(?:^|//|@)(?:www\.)?github\.com(?::\d+)?[:/]([^/\s]+)/([^/\s]+?)(?:\.git)?/?$', re.I)
PULL_URL = re.compile(r'^https?://([^/\s]+)/([^/\s]+)/([^/\s]+)/pull/\d+', re.I)
GITHUB_HOSTS = ('github.com', 'www.github.com')
VALUE_LETTERS = 'aBbFHlmprRTt'
LONG_SWITCHES = ('--draft', '--dry-run', '--editor', '--fill', '--fill-first', '--fill-verbose',
                 '--no-maintainer-edit', '--web', '--remove-milestone', '--help')
ASSIGNMENT = re.compile(r'^([A-Za-z_][A-Za-z0-9_]*)=(.*)$', re.S)
RESERVED = ('{', '}', '!', 'if', 'then', 'elif', 'else', 'while', 'until', 'do', 'time')
WRAPPERS = ('builtin', 'command')
GH_WRAPPERS = ('command', 'exec')
MOVING_COMMANDS = ('cd', 'pushd', 'popd', 'source', '.', 'eval')
DECLARING_COMMANDS = ('export', 'declare', 'typeset', 'local', 'readonly', 'unset')
HARMLESS_VARIABLES = ('GH_PAGER', 'GH_EDITOR', 'GH_BROWSER', 'GH_DEBUG', 'GH_PROMPT_DISABLED',
                      'GH_NO_UPDATE_NOTIFIER', 'GH_SPINNER_DISABLED', 'GIT_EDITOR', 'GIT_PAGER',
                      'GIT_TERMINAL_PROMPT')


def redirecting(name):
    """Whether a variable may change which repository, host, account or configuration gh or
    git reads: HOME, XDG_CONFIG_HOME, and every GH_ and GIT_ variable but a pager, an editor,
    a browser, a prompt or a debug switch."""
    return (name in ('HOME', 'XDG_CONFIG_HOME')
            or name.startswith(('GH_', 'GIT_')) and name not in HARMLESS_VARIABLES)


def shell_text(command):
    """command with its comments and backslash-newlines taken out, as the shell reads it.

    A comment is a # that starts a word outside quotes and runs to the end of its line; a
    # inside a word or in quotes is the word's. A backslash-newline outside single quotes
    joins the two lines."""
    out, quote, i = [], None, 0
    while i < len(command):
        char = command[i]
        if char == '\\' and quote != "'":
            if command[i + 1:i + 2] != '\n':
                out.append(command[i:i + 2])
            i += 2
            continue
        if quote:
            quote = None if char == quote else quote
        elif char in '"\'':
            quote = char
        elif char == '#' and (not out or out[-1][-1] in ' \t\n;&|()<>'):
            while i < len(command) and command[i] != '\n':
                i += 1
            continue
        out.append(char)
        i += 1
    return ''.join(out)


def simple_commands(command):
    """The simple commands of a shell command line, each as (assignments, words).

    The line is read as the shell reads it: comments and backslash-newlines taken out, words
    split with quoted text kept as one word, cut at the control operators (`&&`, `||`, `;`,
    `|`, `&`, `(`, `)`, a newline), with each redirection and its target taken out. The
    reserved words that open a compound command (`{`, `!`, `if`, `then`, `do`, `time` and
    the like) are passed over, the NAME=value words after them are the assignments, and the
    rest are the words, the first of which is the command."""
    lexer = shlex.shlex(shell_text(command), posix=True, punctuation_chars='();<>|&\n')
    lexer.whitespace = ' \t\r'
    lexer.whitespace_split = True
    lexer.commenters = ''
    found, current, target = [], [], False
    for token in lexer:
        if token and set(token) <= set('();<>|&\n'):
            if '<' in token or '>' in token:
                if current and current[-1].isdigit():
                    current.pop()
                target = True
            else:
                found.append(current)
                current, target = [], False
        elif target:
            target = False
        else:
            current.append(token)
    found.append(current)
    commands = []
    for words in found:
        at = 0
        while at < len(words) and words[at] in RESERVED:
            at += 1
            if words[at - 1] == 'time' and words[at:at + 1] == ['-p']:
                at += 1
        first = at
        while at < len(words) and ASSIGNMENT.match(words[at]):
            at += 1
        assignments = dict(ASSIGNMENT.match(w).groups() for w in words[first:at])
        commands.append((assignments, words[at:]))
    return commands


def command_at(words):
    """The index of the command a simple command runs, looking through `builtin` and `command`."""
    at = 0
    while at < len(words) - 1 and words[at] in WRAPPERS:
        at += 1
    return at


def moves(assignments, words):
    """Whether a simple command run before gh may change which repository gh reads.

    It does when it only assigns a variable that redirects, when it is cd, pushd, popd,
    source, . or eval, or when it is export, declare, typeset, local, readonly or unset with
    an argument that names such a variable or that the shell expands. Assignments before a
    command are that command's alone and move nothing."""
    if not words:
        return any(map(redirecting, assignments))
    at = command_at(words)
    if words[at] in MOVING_COMMANDS:
        return True
    return words[at] in DECLARING_COMMANDS and any(
        '$' in word or redirecting(word.split('=', 1)[0]) for word in words[at + 1:])


def gh_pr_call(command):
    """(subcommand, arguments, variables) of the first `gh pr create|edit` in command, or None.

    variables holds the assignments of gh's own simple command. It is None where gh may read
    another repository than the hook would: gh runs under a command other than `command` or
    `exec` (`env`, `nice`), its assignments set a redirecting variable other than GH_REPO, or
    an earlier simple command moves (see moves). Only the command position is read, and the
    arguments of export, declare, typeset, local, readonly and unset, so a word in another
    command's arguments or in quoted text changes nothing.

    Raises ValueError when the shell builds the command in a way shlex cannot split."""
    if not re.search(r'\bgh\s+pr\s+(create|edit)\b', command):
        return None
    if '$(' in command or '`' in command or '<<' in command:
        raise ValueError('the shell builds this command')
    commands = simple_commands(command)
    for index, (assignments, words) in enumerate(commands):
        at = next((i for i in range(len(words) - 2) if words[i] == 'gh' and words[i + 1] == 'pr'
                   and words[i + 2] in ('create', 'edit')), None)
        if at is None:
            continue
        told = (all(word in GH_WRAPPERS for word in words[:at])
                and not any(redirecting(name) and name != 'GH_REPO' for name in assignments)
                and not any(moves(*earlier) for earlier in commands[:index]))
        return words[at + 2], words[at + 3:], assignments if told else None
    return None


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
    proc = subprocess.run(['git', '-C', cwd, *args], capture_output=True, text=True, timeout=10)
    return proc.stdout.strip() if proc.returncode == 0 else ''


def remote_repo(cwd, remote):
    """(owner, name) of a remote on github.com, or None."""
    found = REMOTE.search(git(cwd, 'remote', 'get-url', remote))
    return (found.group(1), found.group(2)) if found else None


def repository(text):
    """(owner, name) on github.com from OWNER/REPO, github.com/OWNER/REPO, a URL or an SSH
    address, or None when it names another host or cannot be read."""
    found = REMOTE.search(text)
    if found:
        return found.group(1), found.group(2)
    if '://' in text or '@' in text:
        return None
    parts = text.strip('/').split('/')
    if len(parts) == 3 and parts[0].lower() in GITHUB_HOSTS:
        parts = parts[1:]
    return (parts[0], parts[1]) if len(parts) == 2 and all(parts) else None


def receiving(subcommand, args, cwd, variables):
    """(owner, name, named) of the repository the pull request goes to, or None.

    named is True for a pull request URL given to edit as its argument, -R/--repo, GH_REPO
    (written before the command or in the environment), and the one default
    `gh repo set-default` wrote into remote.<name>.gh-resolved: "base" for that remote's
    repository, or a bare owner/name. Otherwise it is the first of the upstream, github and
    origin remotes, their names matched without regard to case, which gh takes without a
    terminal, and named is False. None where the command moves or sets GH_REPO before gh
    (variables is None), where there are two defaults, or where no remote is on github.com."""
    if variables is None:
        return None
    found = PULL_URL.match(positional(args) or '') if subcommand == 'edit' else None
    if found:
        return (found.group(2), found.group(3), True) if found.group(1).lower() in GITHUB_HOSTS else None
    named = option(args, '--repo', '-R')
    if named is None:
        named = variables['GH_REPO'] if 'GH_REPO' in variables else os.environ.get('GH_REPO')
    if named:
        found = repository(named)
        return (*found, True) if found else None
    defaults = git(cwd, 'config', '--get-regexp', r'^remote\..*\.gh-resolved$').splitlines()
    if len(defaults) > 1:
        return None
    for line in defaults:
        key, _, value = line.partition(' ')
        if value == 'base':
            found = remote_repo(cwd, key[len('remote.'):-len('.gh-resolved')])
            return (*found, True) if found else None
        elif value.count('/') == 1:
            return (*value.split('/'), True)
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
                with open(full, encoding='utf-8', errors='replace') as handle:
                    texts.append(handle.read())
                break
    for folder in TEMPLATE_DIRS:
        full = os.path.join(cwd, folder)
        if os.path.isdir(full):
            for name in sorted(os.listdir(full)):
                with open(os.path.join(full, name), encoding='utf-8', errors='replace') as handle:
                    texts.append(handle.read())
    return '\n'.join(texts) if texts else None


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
    command = (payload.get('tool_input') or {}).get('command') or ''
    cwd = payload.get('cwd') or os.getcwd()
    try:
        call = gh_pr_call(command)
        if call is None:
            return None
        subcommand, args, variables = call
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
        sys.stdout.buffer.write(json.dumps(out, ensure_ascii=False).encode('utf-8'))


if __name__ == '__main__':
    main()
