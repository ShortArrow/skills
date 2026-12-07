"""PreToolUse on `gh pr create` and `gh pr edit`: refuse a body that breaks pull-request's mechanical rules.

Refused in every repository, because each is wrong at either scale:
  - a github.com `blob/` link whose ref is not a full commit hash, since its line moves;
  - a line broken with two trailing spaces or a backslash, outside fenced code;
  - a heading named verified, confirmed or 検証, unless the repository's own
    pull request template has that heading.

Refused on the small scale only:
  - a first body over 120 characters on `gh pr create` (pull-request's procedure, step 1);
  - where the clone's template has headings, a heading the template does not have, more
    than one paragraph before the first heading or in a body with none, and a heading
    with nothing under it.

The scale is small when every repository the call can go to is the signed-in gh user's own
and GitHub records it as not a fork. The hook does not parse the shell. The repositories are
those the line names after -R, --repo or GH_REPO= or in a pull request URL, outside the body,
with GH_REPO from the environment; where none is named, every github.com remote and every
default `gh repo set-default` chose. The fork lookup asks about the first named repository,
else origin. Where it cannot be read, a clone without a template whose repositories are all
the user's is small, so a long first body is refused there. Anything else the small scale
would refuse comes as context, and so does a body the shell builds (`$(...)`, a heredoc).

The login and the fork lookup share LOOKUP_SECONDS, below the client's hook timeout.

Reads the hook input on stdin. Prints a deny verdict, a context, or nothing.
Environment (tests): PR_BODY_CHECK_GH_USER replaces `gh config get user`, and
PR_BODY_CHECK_FORK the fork lookup: 'true', 'false', or '' for an answer that cannot be read.
"""
import json
import os
import re
import shlex
import subprocess
import sys
import time

FIRST_BODY_LIMIT = 120
LOOKUP_SECONDS = 8
UNPINNED = re.compile(r'https://github\.com/[^/\s]+/[^/\s]+/blob/(?![0-9a-f]{40}/)[^\s)>\]]+')
HARD_BREAK = re.compile(r'( {2,}|\\)$')
VERIFIED = re.compile(r'^#{1,6}\s*(.*\b(?:verified|verification|confirmed)\b.*|.*(?:検証|確認済み).*)$', re.I)
HEADING = re.compile(r'^#{1,6}\s*(.+?)\s*#*\s*$')
LIST_ITEM = re.compile(r'^\s*(?:[-*+]|\d+[.)])\s')
TEMPLATES = ('.github/pull_request_template.md', 'pull_request_template.md', 'docs/pull_request_template.md')
TEMPLATE_DIRS = ('.github/PULL_REQUEST_TEMPLATE', 'PULL_REQUEST_TEMPLATE', 'docs/PULL_REQUEST_TEMPLATE')
NAMED = re.compile(r"""(?:^|(?<=\s))(?:--repo(?:=|\s+)|-[A-Za-z]*R=?\s*|GH_REPO=)['"]?([^\s'"]*)""")
PULL_URL = re.compile(r"""https?://[^\s'"]+/pull/\d+""", re.I)
GITHUB_HOSTS = ('github.com', 'www.github.com', 'ssh.github.com')
_started = [0.0]


def gh_pr_call(command):
    """(subcommand, arguments) of the first `gh pr create|edit` in command, or None.

    Raises ValueError when the shell builds the command in a way shlex cannot split."""
    if not re.search(r'\bgh\s+pr\s+(create|edit)\b', command):
        return None
    if '$(' in command or '`' in command or '<<' in command:
        raise ValueError('the shell builds this command')
    tokens = shlex.split(command)
    for i in range(len(tokens) - 2):
        if tokens[i] == 'gh' and tokens[i + 1] == 'pr' and tokens[i + 2] in ('create', 'edit'):
            rest = []
            for token in tokens[i + 3:]:
                if token in ('&&', '||', ';', '|'):
                    break
                rest.append(token)
            return tokens[i + 2], rest
    return None


def option(args, *names):
    """The value of the first of names in args, in `--x v`, `--x=v` or `-x v` form, or None."""
    for i, arg in enumerate(args):
        for name in names:
            if arg == name and i + 1 < len(args):
                return args[i + 1]
            if name.startswith('--') and arg.startswith(name + '='):
                return arg[len(name) + 1:]
    return None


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


def start_clock():
    _started[0] = time.monotonic()


def remaining():
    """Seconds left of LOOKUP_SECONDS since start_clock."""
    return LOOKUP_SECONDS - (time.monotonic() - _started[0])


def login():
    """The signed-in gh user, read from gh's own configuration within half the lookup time, or None."""
    if 'PR_BODY_CHECK_GH_USER' in os.environ:
        return os.environ['PR_BODY_CHECK_GH_USER'] or None
    try:
        proc = subprocess.run(['gh', 'config', 'get', 'user', '-h', 'github.com'], capture_output=True,
                              text=True, timeout=min(remaining(), LOOKUP_SECONDS / 2))
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return proc.stdout.strip() or None if proc.returncode == 0 else None


def is_fork(owner, name):
    """Whether GitHub records the repository as a fork, within the lookup time left, or None
    when that cannot be read."""
    if 'PR_BODY_CHECK_FORK' in os.environ:
        answer = os.environ['PR_BODY_CHECK_FORK']
    elif remaining() <= 0:
        return None
    else:
        try:
            proc = subprocess.run(['gh', 'api', f'repos/{owner}/{name}', '--jq', '.fork'],
                                  capture_output=True, text=True, timeout=remaining())
        except (OSError, ValueError, subprocess.SubprocessError):
            return None
        answer = proc.stdout.strip() if proc.returncode == 0 else ''
    return {'true': True, 'false': False}.get(answer)


def repository(value):
    """(owner, name) on github.com from OWNER/REPO, HOST/OWNER/REPO, a URL or a git@ address,
    or None when it names another host or cannot be read."""
    text = value.strip().split('#')[0].split('?')[0]
    if '://' in text:
        host, _, path = text.split('://', 1)[1].partition('/')
    elif text.startswith('git@'):
        host, _, path = text[len('git@'):].partition(':')
    elif text.count('/') == 2:
        host, _, path = text.partition('/')
    else:
        host, path = 'github.com', text
    if host.rpartition('@')[2].split(':')[0].lower() not in GITHUB_HOSTS:
        return None
    parts = [part for part in path.split('/') if part]
    if len(parts) < 2:
        return None
    return parts[0], parts[1][:-len('.git')] if parts[1].endswith('.git') else parts[1]


def named(command, body):
    """The repositories the line names outside the body, and GH_REPO from the environment;
    None for each that cannot be read."""
    text = command.replace(body, ' ') if body else command
    values = [found.group(1) for found in NAMED.finditer(text)]
    values += [found.group(0) for found in PULL_URL.finditer(text)]
    values.append(os.environ.get('GH_REPO', ''))
    return [repository(value) for value in values if value]


def remotes(cwd):
    """The repositories of the clone's github.com remotes and defaults, origin's first."""
    found = []
    for line in git(cwd, 'config', '--get-regexp', r'^remote\..*\.(url|pushurl|gh-resolved)$').splitlines():
        key, _, value = line.partition(' ')
        if key.endswith('.gh-resolved') and value != 'base' or 'github.com' in value.lower():
            found.insert(0, repository(value)) if key == 'remote.origin.url' else found.append(repository(value))
    return found


def small(command, body, cwd, template):
    """Whether the call goes to a repository the user owns that is not a fork, as far as the
    line, the remotes and the fork lookup tell."""
    start_clock()
    user = login()
    repositories = named(command, body) or remotes(cwd)
    if not user or not repositories or any(r is None or r[0].lower() != user.lower() for r in repositories):
        return False
    fork = is_fork(*repositories[0])
    return fork is False or fork is None and template is None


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
                if os.path.isfile(os.path.join(full, name)):
                    with open(os.path.join(full, name), encoding='utf-8', errors='replace') as handle:
                        texts.append(handle.read())
    return '\n'.join(texts) if texts else None


def outside_code(body):
    """(line number, line) for each line outside fenced code blocks."""
    fenced = False
    for number, line in enumerate(body.splitlines(), 1):
        if line.lstrip().startswith(('```', '~~~')):
            fenced = not fenced
            continue
        if not fenced:
            yield number, line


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
    return sum(not (i > 0 and (kind in ('list', 'code') or kinds[i - 1] == 'code')) for i, kind in enumerate(kinds))


def section_problems(body, template):
    """What the small scale refuses about the body's sections, when the template has headings."""
    names = [h.group(1) for h in (HEADING.match(line) for _, line in outside_code(template or '')) if h]
    if not names:
        return []
    allowed = {name.lower() for name in names}
    listed = ', '.join(f'"{name}"' for name in names)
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
    """What every repository refuses about the body."""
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
    tool_input = payload.get('tool_input')
    command = tool_input.get('command') if isinstance(tool_input, dict) else None
    if not isinstance(command, str):
        return None
    cwd = payload.get('cwd') or os.getcwd()
    try:
        call = gh_pr_call(command)
        if call is None:
            return None
        subcommand, args = call
        body = body_of(args, cwd)
    except (ValueError, OSError) as error:
        return note(f'the body could not be read ({error}), so its links, line breaks and headings were not checked; '
                    'write it to a file and pass it with --body-file.')
    if body is None:
        return None
    template = template_of(cwd)
    found = problems(body, template)
    small_rules = section_problems(body, template)
    if subcommand == 'create' and len(body.strip()) > FIRST_BODY_LIMIT:
        small_rules.append(f'the first body is {len(body.strip())} characters; on a small repository open the draft '
                           f'with at most {FIRST_BODY_LIMIT} (the one thing the diff cannot say, or the issue it closes), '
                           'then put the full body in with gh pr edit --body-file')
    if small_rules and small(command, body, cwd, template):
        found.extend(small_rules)
    elif small_rules and not found:
        return note('the receiving repository is not known to be the user\'s own and not a fork; on a small '
                    'repository these would be refused: ' + ' '.join(small_rules))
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
