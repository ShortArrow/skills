"""PreToolUse on Bash and PowerShell: stop a command shaped like a MITRE ATT&CK technique,
or an ssh or scp line outside the agreed form.

An agent's ssh, port probe or key read looks the same to an endpoint detector as an
intruder's, so these shapes are left to a person at their own terminal. Which shapes, and
under which technique id, is the table attack-techniques.json beside this file, which
other hooks may read as well. Its semantics:

  version      5: line rules may use commands_from_each, then_only and remote_command_of (2),
               runs_path with the lists it reads (3), and committed_files_pass (5).
  techniques   id -> ATT&CK name, as attack.mitre.org gives it today, or for an id that is not
               ATT&CK's (canary, ssh-chain, ssh-scp-same-line, claude-path) a name of its own.
  fixes        id -> how to do the same thing in the shape that is allowed; the reason gives it
               apart from the ATT&CK list.
  prefixes     words skipped before the command name, with the options and numbers after them.
  rules        a match is the first technique of every rule a command meets; regexes are
               searched case-insensitively unless "case_sensitive" is true, and use no
               lookaround or backreference, so a Rust or Go reader can compile them.
    A rule without "scope" is met by one simple command when all of these hold:
      commands           its name, lower-cased, without directory or .exe, is in the list;
      shells, or_exe     the shell is listed ("bash", "powershell"), or or_exe and .exe was written;
      stop_at            arguments from the first one matching are not read;
      first_argument     the first argument matches; not_first_argument: it does not;
      arguments          each regex matches some argument;
      flag_then_value    some argument matches the first regex and the next one the second.
    "always_deny": true refuses whatever the machine's setting is (the canary, claude-path); on a line rule too.
  runners      commands that run another command line, read with the same rules, up to three deep:
      commands, parse_as   the runner's names, and whether the line inside is read as bash or PowerShell;
      script_after         the line is the arguments after the first one matching (cmd /c, bash -c, pwsh -Command);
      file_flag, arguments_flag, switches   Start-Process's form: the file and its argument list, by flag
                           or by position, past flags that take a value unless they are switches.
    A rule with "scope": "line" is met by the whole command line when all of these hold:
      any_command        some simple command's name is in the list;
      any_piped_command  some simple command after a | has its name in the list;
      commands_from_each some simple command's name is in each of the lists;
      then_only          of the simple commands that run something, every one after the first
                         has its name in the list (a command after && or || counts, and so does
                         one on the next line or inside $( ), a double-quoted one included),
                         writes no file with > (a stream such as >&2, /dev/null or $null is
                         fine), and has no argument that "then_only_refused_arguments", a map
                         from a command to its regexes matched case-sensitively, finds for it
                         (rg --pre starts a program; sort -o writes a file);
      remote_command_of  for a command named here, the arguments it hands the remote shell are
                         read the same way, so ssh host "a && b" is a and b;
      runs_path          some simple command runs or sends a path this regex finds, after the
                         line's own variables (S=..., $S = ..., $S=..., $env:X=...) are put in:
                           the command itself, when "runnable" finds it; a value a PowerShell
                             assignment only stores is not run;
                           the script an "interpreters" command is given: the value after
                             "script_flags" wherever it stands, else its first word that is not
                             an option or the value of an "interpreter_value_flags" option,
                             unless a "stop_flags" option (a command line, a module) comes first;
                           any argument of a "sourcers" command;
                           any argument of a "senders" command (ssh, scp), or a file fed to it on
                             stdin, where "sent_path" finds a folder named for claude: the key,
                             the files sent or received, and paths on the other machine, in the
                             command ssh hands it or on scp's remote side;
                           a file fed on stdin with < to an interpreter;
                           a $( ) or backtick on a line with a sender that reads such a path;
                           after a "directory_changers" command moved into such a path, a
                             relative script, ./program or sourced file.
                         A file a > redirect writes is not run, and Start-Process's file is read
                         as a runner's line. The path found is what the reason names, put in
                         for {path} in the rule's fix.
      committed_files_pass  a path runs_path finds is passed over when, read against the call's
                         working directory, it is a file a git repository has committed and not
                         changed since, and the repository's own folder is not one runs_path
                         finds; what a sender sends still counts.
      line               the line matches.

Each word counts only where a shell runs it as a command: at the start of the line or
after &&, ||, ;, |, &, a newline, `$(`, a bash backtick, or the opening of a subshell,
group or block, past VAR=value, $var =, sudo, env, if, then and the like. The same word
in a quoted string, a heredoc, a here-string, a comment or an argument is text, and ssh
in a git URL or GIT_SSH_COMMAND is git's transport.

Whether a match is refused or asked about is the machine's, never the repository's:
  ATTACK_GUARD=deny|ask       decides outright;
  otherwise the JSON file at ATTACK_GUARD_CONFIG (default ~/.claude/attack-guard.json),
  {"deny_hosts": [glob...], "deny_remotes": [glob...]}, refuses on a host whose name
  matches, or in a clone with a remote URL that matches (case-insensitive globs);
  anything else asks. ATTACK_GUARD_HOSTNAME replaces the host name (tests).
  A command whose ids are all in the table's pass_when_only (a lone ssh or scp, or one
  followed only by a command that shows a result) passes with no verdict where the machine
  asks, and is asked about where the file refuses; any other id on the line, or an
  always_deny one, still decides. ATTACK_GUARD=deny refuses it as well.

Reads the hook input on stdin. Prints a deny or ask verdict, or nothing to allow. When the
guard cannot check the call (the input does not read, the table does not load, matching
raises), it refuses with a reason that says the guard is broken and how the user takes it out.
"""
import fnmatch
import json
import os
import re
import socket
import subprocess
import sys

TABLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'attack-techniques.json')
ASSIGNMENT = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*=')
SEPARATORS = set(';|&(){}\n')


def commands(text, powershell):
    """(operators before it, words) for each simple command in text, as the shell would split them.

    The operators are every one met since the previous simple command, in order: && and ||
    as two characters, and ;, |, &, a newline, (, ), {, }, a bash backtick or $( as one.
    A $( ) or bash backtick inside a double-quoted string runs too, so its commands follow the
    one the string belongs to, after a $(. A heredoc leaves the word << where it began."""
    escape = '`' if powershell else '\\'
    found, words, word, heredocs, substituted = [], [], [], [], []
    state = {'ops': []}
    i, n = 0, len(text)

    def end_word():
        if word:
            words.append(''.join(word))
            word.clear()

    def end_command(op):
        end_word()
        if words:
            found.append((tuple(state['ops']), list(words)))
            words.clear()
            state['ops'] = []
        for inner in substituted:
            found.extend((('$(',) + ops, inner_words) for ops, inner_words in commands(inner, powershell))
        substituted.clear()
        if op:
            state['ops'].append(op)

    while i < n:
        c = text[i]
        if c == escape and i + 1 < n:
            if text[i + 1] != '\n':
                word.append(text[i + 1])
            i += 2
        elif c == "'":
            close = text.find("'", i + 1)
            close = n if close < 0 else close
            word.append(text[i + 1:close])
            i = close + 1
        elif c == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == escape else 1
            word.append(text[i + 1:j])
            substituted.extend(substitutions(text[i + 1:j], powershell))
            i = j + 1
        elif powershell and text.startswith(("@'", '@"'), i):
            close = text.find('\n' + text[i + 1] + '@', i + 2)
            i = n if close < 0 else close + 3
        elif c == '#' and not word:
            newline = text.find('\n', i)
            i = n if newline < 0 else newline
        elif not powershell and text.startswith('<<', i) and not text.startswith('<<<', i):
            end_word()
            m = re.compile(r'<<(-?)\s*([\'"]?)([^\s\'";|&<>()]+)\2').match(text, i)
            if m:
                heredocs.append((m.group(3), m.group(1) == '-'))
                words.append('<<')
                i = m.end()
            else:
                i += 2
        elif c == '\n':
            end_command('\n')
            i += 1
            for delimiter, dash in heredocs:
                while i < n:
                    newline = text.find('\n', i)
                    line = text[i:n if newline < 0 else newline]
                    i = n if newline < 0 else newline + 1
                    if (line.lstrip('\t') if dash else line) == delimiter:
                        break
            heredocs.clear()
        elif c == '&' and (word[-1:] in (['>'], ['<']) or text.startswith('&>', i)):
            word.append(c)
            i += 1
        elif text.startswith(('&&', '||', '|&'), i):
            end_command(text[i:i + 2])
            i += 2
        elif c in SEPARATORS or (c == '`' and not powershell):
            end_command(c)
            i += 1
        elif c == '$' and text.startswith('${', i):
            close = text.find('}', i + 2)
            close = n - 1 if close < 0 else close
            word.append(text[i:close + 1])
            i = close + 1
        elif c == '$' and text.startswith('$(', i):
            end_command('$(')
            i += 2
        elif c in ' \t\r':
            end_word()
            i += 1
        else:
            word.append(c)
            i += 1
    end_command('')
    return found


def substitutions(quoted, powershell):
    """The command lines a double-quoted string runs: each $( ) in it, and in bash each backtick pair."""
    escape = '`' if powershell else '\\'
    found, k, n = [], 0, len(quoted)
    while k < n:
        if quoted[k] == escape:
            k += 2
        elif quoted.startswith('$(', k):
            depth, m = 1, k + 2
            while m < n and depth:
                depth += {'(': 1, ')': -1}.get(quoted[m], 0)
                m += 1
            found.append(quoted[k + 2:m - 1] if depth == 0 else quoted[k + 2:])
            k = m
        elif quoted[k] == '`' and not powershell:
            close = quoted.find('`', k + 1)
            close = n if close < 0 else close
            found.append(quoted[k + 1:close])
            k = close + 1
        else:
            k += 1
    return found


def name_and_arguments(words, prefixes):
    """The command a simple command runs, lower-cased without path or .exe, whether .exe was written, and its arguments."""
    rest = list(words)
    while rest:
        head = rest[0]
        if ASSIGNMENT.match(head):
            rest.pop(0)
        elif head.startswith('$') and (head.endswith('=') or rest[1:2] == ['=']):
            rest = rest[1:] if head.endswith('=') else rest[2:]
        elif head.lower() in prefixes:
            rest.pop(0)
            while rest and (rest[0].startswith('-') or rest[0].isdigit()):
                rest.pop(0)
        else:
            break
    if not rest:
        return '', False, []
    name = re.split(r'[\\/]', rest[0])[-1].lower()
    exe = name.endswith('.exe')
    return (name[:-4] if exe else name), exe, rest[1:]


def load_table():
    with open(TABLE, encoding='utf-8') as f:
        table = json.load(f)
    flags = lambda rule: 0 if rule.get('case_sensitive') else re.I
    for rule in table['rules']:
        f = flags(rule)
        rule['_arguments'] = [re.compile(p, f) for p in rule.get('arguments', [])]
        for key in ('first_argument', 'not_first_argument', 'stop_at', 'line', 'runs_path', 'sent_path', 'runnable',
                    'script_flags', 'interpreter_value_flags', 'stop_flags'):
            if key in rule:
                rule['_' + key] = re.compile(rule[key], f)
        if 'flag_then_value' in rule:
            rule['_flag_then_value'] = [re.compile(p, f) for p in rule['flag_then_value']]
    return table


def command_matches(rule, name, exe, arguments, powershell):
    """Whether one simple command meets a command rule."""
    if name not in rule['commands']:
        return False
    if 'shells' in rule and ('powershell' if powershell else 'bash') not in rule['shells']             and not (rule.get('or_exe') and exe):
        return False
    if '_stop_at' in rule:
        cut = next((i for i, a in enumerate(arguments) if rule['_stop_at'].search(a)), len(arguments))
        arguments = arguments[:cut]
    first = arguments[0] if arguments else None
    if '_first_argument' in rule and (first is None or not rule['_first_argument'].search(first)):
        return False
    if '_not_first_argument' in rule and first is not None and rule['_not_first_argument'].search(first):
        return False
    if not all(any(p.search(a) for a in arguments) for p in rule['_arguments']):
        return False
    if '_flag_then_value' in rule:
        flag, value = rule['_flag_then_value']
        if not any(flag.search(a) and value.search(b) for a, b in zip(arguments, arguments[1:])):
            return False
    return True


def line_matches(rule, command, parsed, powershell=False, prefixes=(), cwd=None):
    """Whether a whole command line meets a line rule: False, True, or for a runs_path rule the
    path it found."""
    names = [name for _, _, (name, _, _) in parsed]
    if 'any_command' in rule and not set(rule['any_command']) & set(names):
        return False
    if 'any_piped_command' in rule and not any(ops[-1:] in (('|',), ('||',)) and name in rule['any_piped_command']
                                               for ops, _, (name, _, _) in parsed):
        return False
    if 'commands_from_each' in rule and not all(set(group) & set(names) for group in rule['commands_from_each']):
        return False
    if 'then_only' in rule and only_results_follow(rule, parsed):
        return False
    committed = (lambda p: committed_file(rule, p, cwd)) if rule.get('committed_files_pass') and cwd else (lambda p: False)
    hit = runs_path(rule, command, powershell, prefixes, committed) if 'runs_path' in rule else ''
    if 'runs_path' in rule and not hit:
        return False
    if '_line' in rule and not rule['_line'].search(command):
        return False
    return hit or True


VARIABLE = re.compile(r'\$\{?([A-Za-z_][A-Za-z0-9_]*)\}?')
POWERSHELL_ASSIGNMENT = re.compile(r'^\$(?:env:)?([A-Za-z_][A-Za-z0-9_]*)=')


def runs_path(rule, command, powershell, prefixes, committed=lambda path: False):
    """The path a simple command on the line runs or sends that rule['_runs_path'] finds (or, for
    ssh and scp, rule['_sent_path'] anywhere in their arguments, the other machine's side too),
    or '' when there is none. A path committed(path) is true for is not run from a folder for
    claude, so it is passed over; what ssh and scp send is not."""
    path, sent_path, variables, moved_in = rule['_runs_path'], rule['_sent_path'], {}, ''
    sender_on_line, substitution_reads, changed_directory = False, '', False
    kept = committed

    def committed(p):
        """After any cd the shell resolves a relative path somewhere the hook cannot follow."""
        return not changed_directory and kept(p)

    def expanded(word):
        return VARIABLE.sub(lambda m: variables.get(m.group(1).lower(), m.group(0)), word)

    def here(word):
        return bool(moved_in) and not re.match(r'^([\\/~$]|[A-Za-z]:)', word)

    def found(texts, pattern=path):
        """The whitespace- or quote-delimited path in texts that pattern finds, or ''."""
        for text in texts:
            for token in re.split(r'[\s\'"]+', text):
                if pattern.search(token + ' '):
                    return token
        return ''

    for ops, words in commands(command, powershell):
        for word in words:
            if ASSIGNMENT.match(word):
                key, value = word.split('=', 1)
                variables[key.lower()] = expanded(value)
        stored_only = len(words) == 3 and words[0].startswith('$') and words[1] == '='
        if len(words) > 2 and words[0].startswith('$') and words[1] == '=':
            variables[words[0][1:].lower()] = expanded(words[2])
        joined = POWERSHELL_ASSIGNMENT.match(words[0]) if powershell and len(words) == 1 else None
        if joined:
            variables[joined.group(1).lower()] = expanded(words[0][joined.end():])
            continue
        words = [expanded(w) for w in words]
        name, _, arguments = name_and_arguments(words, prefixes)
        if not name:
            continue
        written = words[len(words) - len(arguments) - 1]
        arguments = not_written_to(arguments)
        stdin = [b for a, b in zip(arguments, arguments[1:]) if a == '<'] + [a[1:] for a in arguments if a.startswith('<') and len(a) > 1]
        if name in rule['directory_changers']:
            changed_directory = True
            moved_in = arguments[0] if arguments and path.search(arguments[0] + '/') else ''
            continue
        if set(ops) & {'$(', '`'}:
            substitution_reads = substitution_reads or found(arguments + stdin)
        runnable = rule['_runnable'].search(written) and not stored_only
        if runnable and path.search(written) and not committed(written):
            return written
        if runnable and here(written) and re.search(r'[\\/]', written) and not committed(os.path.join(moved_in, written)):
            return moved_in
        if name in rule['senders']:
            sender_on_line = True
            hit = found(arguments + stdin, sent_path)
            if hit:
                return hit
            continue
        if name in rule['sourcers']:
            if any(here(a) for a in arguments):
                return moved_in
            hit = found(arguments)
        else:
            hit = found(stdin) if name in rule['interpreters'] else ''
        if hit and not committed(hit):
            return hit
        if name in rule['interpreters']:
            script = interpreter_script(rule, arguments)
            if script and path.search(script) and not committed(script):
                return script
            if script and here(script) and not committed(os.path.join(moved_in, script)):
                return moved_in
    return substitution_reads if sender_on_line else ''



def committed_file(rule, path, cwd):
    """Whether path, read against cwd, is a file a git repository has committed and that has not
    changed since, in a repository whose own folder the rule's runs_path does not find: a script
    kept in a repository's claude/ folder, not one written for the moment in a folder for claude."""
    msys = re.match(r'^/([a-zA-Z])(/.*)?$', path)
    if os.name == 'nt' and msys:
        path = msys.group(1) + ':' + (msys.group(2) or '/')
    full = os.path.join(cwd, os.path.expanduser(path))
    if not os.path.isfile(full):
        return False
    folder, name = os.path.split(os.path.abspath(full))

    def git(*args):
        try:
            done = subprocess.run(['git', '-c', 'core.fsmonitor=false', '-C', folder, *args],
                                  capture_output=True, timeout=3)
        except (OSError, subprocess.SubprocessError):
            return None
        return done.stdout if done.returncode == 0 else None

    top = (git('rev-parse', '--show-toplevel') or b'').decode('utf-8', 'replace').strip()
    if not top or rule['_runs_path'].search(top + '/'):
        return False
    # The bytes are compared here with HEAD's blob, so a file marked skip-worktree or assume-unchanged
    # and then rewritten is not taken for the committed one, and no clean filter git would run
    # (a program named in .git/config) runs. A checkout with CRLF line endings matches its LF blob.
    blob = git('cat-file', 'blob', 'HEAD:./' + name)
    if blob is None:
        return False
    with open(full, 'rb') as f:
        data = f.read()
    return data == blob or data.replace(b'\r\n', b'\n') == blob


OUTPUT_REDIRECT = re.compile(r'^(\d*|&)>>?(&\d*)?$')


def not_written_to(arguments):
    """The arguments without the files a > redirect writes, given apart (> x) or joined (>x, 2>x)."""
    kept, skip = [], False
    for a in arguments:
        if skip:
            skip = False
        elif OUTPUT_REDIRECT.match(a):
            skip = not a.endswith(('&1', '&2'))
        elif not re.match(r'^(\d*|&)>', a):
            kept.append(a)
    return kept


def interpreter_script(rule, arguments):
    """The script an interpreter is given, or None when it is given a command line or a module:
    the value of a script flag wherever it stands, else the first word that is neither an
    option nor the value of one."""
    for i, a in enumerate(arguments[:-1]):
        if rule['_script_flags'].search(a):
            return arguments[i + 1]
    skip = False
    for a in arguments:
        if skip:
            skip = False
        elif rule['_stop_flags'].search(a):
            return None
        elif rule['_interpreter_value_flags'].search(a) or a == '<':
            skip = True
        elif not a.startswith(('-', '<')):
            return a
    return None


REDIRECT_OUT = re.compile(r'^(\d|\*|&)?>>?(.*)$')
DISCARD = ('/dev/null', '$null', 'nul')


def writes_a_file(arguments):
    """Whether a > redirect among the arguments writes a file: not a stream (>&2) or a discard (/dev/null, $null)."""
    for i, a in enumerate(arguments):
        m = REDIRECT_OUT.match(a)
        if not m:
            continue
        target = m.group(2) or (arguments[i + 1] if i + 1 < len(arguments) else '')
        if target and not target.startswith('&') and target.lower() not in DISCARD:
            return True
    return False


def only_results_follow(rule, parsed):
    """Whether every simple command after the first that runs something is one then_only lists,
    on this line and in what a command named in remote_command_of hands the remote shell."""
    running = [(name, arguments) for _, _, (name, _, arguments) in parsed if name]
    refused = {name: [re.compile(p) for p in patterns]
               for name, patterns in rule.get('then_only_refused_arguments', {}).items()}

    def shows_only(name, arguments):
        return (name in rule['then_only'] and not writes_a_file(arguments)
                and not any(p.search(a) for p in refused.get(name, []) for a in arguments))

    if not all(shows_only(name, arguments) for name, arguments in running[1:]):
        return False
    for name, arguments in running:
        if name in rule.get('remote_command_of', []):
            remote = [n for _, words in commands(' '.join(arguments), False)
                      for n, _, _ in [name_and_arguments(words, [])] if n]
            if any(n not in rule['then_only'] for n in remote[1:]):
                return False
    return True


def inner_command(runner, arguments):
    """The command line a runner such as cmd /c, pwsh -Command or Start-Process is handed, or None."""
    if 'script_after' in runner:
        flag = re.compile(runner['script_after'], re.I)
        at = next((i for i, a in enumerate(arguments) if flag.search(a)), None)
        return None if at is None else ' '.join(arguments[at + 1:]) or None
    file_flag, list_flag = re.compile(runner['file_flag'], re.I), re.compile(runner['arguments_flag'], re.I)
    switch = re.compile(runner['switches'], re.I)
    file, listed, positional, i = None, [], [], 0
    while i < len(arguments):
        a = arguments[i]
        if file_flag.search(a) and i + 1 < len(arguments):
            file, i = arguments[i + 1], i + 2
        elif list_flag.search(a) and i + 1 < len(arguments):
            listed.append(arguments[i + 1].replace(',', ' ')); i += 2
        elif a.startswith('-'):
            i += 1 if switch.search(a) else 2
        else:
            positional.append(a); i += 1
    if file is None and positional:
        file = positional.pop(0)
    listed += [p.replace(',', ' ') for p in positional[:1]]
    return None if file is None else ' '.join([file] + listed)


def matches(tool, command, table=None, depth=0, cwd=None):
    """[(technique id, the simple command or the line)] for every rule command meets, in order;
    a command a runner is handed (cmd /c, bash -c, pwsh -Command, Start-Process) is read as well."""
    table = table or TABLE_RULES
    powershell = tool == 'PowerShell'
    parsed = [(ops, words, name_and_arguments(words, table['prefixes']))
              for ops, words in commands(command, powershell)]
    found = []
    for _, words, (name, exe, arguments) in parsed:
        for rule in table['rules']:
            if rule.get('scope') != 'line' and command_matches(rule, name, exe, arguments, powershell):
                found.append((rule['technique'], ' '.join(words)))
                if rule.get('always_deny'):
                    found.append(('!deny', ''))
        for runner in table.get('runners', []) if depth < 3 else []:
            if name in runner['commands']:
                inner = inner_command(runner, arguments)
                if inner:
                    tool_inside = 'PowerShell' if runner['parse_as'] == 'powershell' else 'Bash'
                    found += matches(tool_inside, inner, table, depth + 1, cwd)
    for rule in table['rules']:
        hit = rule.get('scope') == 'line' and line_matches(rule, command, parsed, powershell, table['prefixes'], cwd)
        if hit:
            found.append((rule['technique'], hit if isinstance(hit, str) else command.strip()))
            if rule.get('always_deny'):
                found.append(('!deny', ''))
    return found


def host_name():
    return (os.environ.get('ATTACK_GUARD_HOSTNAME') or os.environ.get('COMPUTERNAME')
            or os.environ.get('HOSTNAME') or socket.gethostname())


def remotes(cwd):
    try:
        out = subprocess.run(['git', '-C', cwd, 'remote', '-v'], capture_output=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return []
    return [line.split()[1] for line in out.stdout.decode('utf-8', 'replace').splitlines() if len(line.split()) > 1]


def mode(cwd):
    """'deny' or 'ask' for this machine and this clone."""
    setting = os.environ.get('ATTACK_GUARD', '').strip().lower()
    if setting in ('deny', 'ask'):
        return setting
    path = os.environ.get('ATTACK_GUARD_CONFIG') or os.path.join(os.path.expanduser('~'), '.claude', 'attack-guard.json')
    try:
        with open(path, encoding='utf-8') as f:
            config = json.load(f)
    except (OSError, ValueError):
        return 'ask'

    def matching(value, patterns):
        return any(fnmatch.fnmatch(value.lower(), p.lower()) for p in patterns or [])

    if matching(host_name(), config.get('deny_hosts')):
        return 'deny'
    if config.get('deny_remotes') and any(matching(url, config['deny_remotes']) for url in remotes(cwd)):
        return 'deny'
    return 'ask'


def passes_alone(found):
    """Whether every id found is one the table lets through on its own (a lone ssh or scp);
    ATTACK_GUARD=deny refuses them all the same."""
    if os.environ.get('ATTACK_GUARD', '').strip().lower() == 'deny':
        return False
    return {t for t, _ in found} <= set(TABLE_RULES.get('pass_when_only', []))


def reason(found, command, decision):
    seen = []
    for technique, words in found:
        if technique not in [t for t, _ in seen]:
            seen.append((technique, words))
    fixes = TABLE_RULES.get('fixes', {})
    listed = '、'.join(f'{t}（{TABLE_RULES["techniques"][t]}）：{w}' for t, w in seen if t not in fixes)
    head = ''.join(f'{t}（{TABLE_RULES["techniques"][t]}）：{fixes[t].replace("{path}", w)}' for t, w in seen if t in fixes)
    head += f'MITRE ATT&CK の技術に当てはまる形のコマンド：{listed}。' if listed else ''
    if decision == 'deny' and any(t in fixes for t, _ in seen):
        return head + 'このマシンの設定にかかわらず、エージェントからは実行しない。上のとおり書き直してから、もう一度実行する。'
    if decision == 'deny':
        return (head + 'このマシンでは、エージェントからは実行しない。要るなら、ユーザーに頼んで、'
                f'ユーザー自身の端末で手で打ってもらう：{command.strip()}')
    return head + '実行してよいか、ユーザーに確かめる。'


def verdict(decision, why):
    text = json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': decision,
                                              'permissionDecisionReason': why}}, ensure_ascii=False)
    # Bytes, not print: a console code page such as cp1252 cannot encode the Japanese reason.
    sys.stdout.buffer.write(text.encode('utf-8') + b'\n')


def refuse_as_broken(what):
    """Refuses the call because the guard cannot check it; the same words as run-python.sh's."""
    verdict('deny', f'attack-guard 自体が壊れていて、このコマンドを確かめられない（{what}）。確かめずに通すことはしない。'
                    'ユーザーに伝えて、直すか外してもらう。外すには、ユーザーが自分の端末で '
                    '! claude plugin disable attack-guard@shortarrow-skills を打ち、/reload-plugins で読み直す。')


def decide(data):
    tool, command = data.get('tool_name', ''), data['tool_input']['command']
    found = matches(tool, command, cwd=data.get('cwd') or os.getcwd())
    if not found:
        return
    refused = ('!deny', '') in found
    found = [f for f in found if f[0] != '!deny']
    machine = mode(data.get('cwd') or os.getcwd())
    if not refused and passes_alone(found):
        if machine == 'ask':
            return
        machine = 'ask'
    decision = 'deny' if refused else machine
    verdict(decision, reason(found, command, decision))


def main():
    """A guard that cannot check a call refuses it: unreadable input, a table that did not load
    and an exception while matching each end in a deny that says so."""
    try:
        data = json.loads(sys.stdin.buffer.read().decode('utf-8', 'replace'))
    except ValueError:
        return refuse_as_broken('フックの入力を JSON として読めない')
    if not isinstance(data, dict) or not isinstance((data.get('tool_input') or {}).get('command'), str):
        return refuse_as_broken('フックの入力に tool_input.command がない')
    if TABLE_RULES is None:
        return refuse_as_broken(f'表 attack-techniques.json を読み込めない：{TABLE_ERROR}')
    try:
        decide(data)
    except Exception as error:
        refuse_as_broken(f'判定の途中で {type(error).__name__} が出た')


try:
    TABLE_RULES, TABLE_ERROR = load_table(), None
except (OSError, ValueError, KeyError, TypeError, re.error) as error:
    TABLE_RULES, TABLE_ERROR = None, type(error).__name__

if __name__ == '__main__':
    main()
