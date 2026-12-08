"""Run hooks/pr-body-check.py at a git ref and in the working tree over one table, and count violations.

    python tools/pr-body-matrix.py [ref]        (default ref: origin/main)

The table is every combination of how the receiving repository is given (origin alone, a
remote named upstream or github, a default from `gh repo set-default`, -R, --repo, --repo=,
-Rx, -R=x, GH_REPO= in front of gh, GH_REPO in the environment, an exported GH_REPO, a pull
request URL), whose it is, whose origin is, GitHub's fork answer (fork, not a fork,
unreadable), the template (with headings, without headings, none), the body (a long first
paragraph, a heading the template lacks, an empty section, two paragraphs under no heading,
one that breaks nothing), how the body is passed (--body, -b, --body-file, -F), create or
edit, and the way a person writes the call (alone, after git add, commit and push, before
another gh command, continued over lines with a backslash).

Each row's expected answer is worked out from its parameters alone, not from either hook:
  - the small-scale rules a body breaks: over 120 characters on create; where the template
    has headings, a heading it lacks, an empty section, or more than one paragraph under no
    heading;
  - where gh sends, in gh's order: a URL, -R or --repo, GH_REPO, the default, then the
    remotes upstream, github, origin;
  - the rule before this change's owner: the value after `-R `, `--repo ` or `--repo=`, else
    the upstream remote's, else origin's;
  - refused when the body breaks a rule and gh sends to the user's own repository that GitHub
    answers is not a fork, or, where the fork answer is unreadable, when gh sends to the
    user's own, the earlier owner is the user, and there is no template; context otherwise.

The three counts:
  Y1  the working tree's hook refuses a row whose expected answer is context or nothing;
  Y2  the ref's hook refuses a row gh sends to the user's own repository that GitHub does not
      record as a fork, and the working tree's hook does not;
  Y3  the working tree's hook does not refuse a row whose expected answer is a refusal.
The login and the fork answer are fixed with PR_BODY_CHECK_GH_USER and PR_BODY_CHECK_FORK, as
the tests fix them; the clones are real, made in a temporary folder. Exits 1 when any count is
not 0, and prints the first rows of each.
"""
import importlib.util
import itertools
import os
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
HOOK = 'hooks/pr-body-check.py'
TEMPLATES = {
    'headings': '## Why\n\n## When the change shows\n',
    'no headings': 'Say why the change is needed.\n',
    'none': None,
}
LONG = ('This body explains every file the diff touches, one by one, and then repeats '
        'it again for good measure, padding past the limit.')
# name: (text, rules it breaks: 'long' needs create, the others need a template with headings)
BODIES = {
    'long first body': (LONG, {'long'}),
    'heading the template lacks': ('## Summary\n\nIt changes a.py.\n', {'headings'}),
    'empty section': ('## Why\n\n## When the change shows\n\nOn a retry.\n', {'headings'}),
    'two paragraphs under no heading': ('It retries.\n\nOnly on a timeout.\n', {'headings'}),
    'breaks nothing': ('Closes #1.', set()),
}
PASSING = ('--body', '-b', '--body-file', '-F')
CHAINS = {
    'alone': ('', '', ' '),
    'after git add, commit and push': ("git add . && git commit -m 'x' && git push -u origin HEAD && ", '', ' '),
    'before another gh command': ('', ' && gh pr view --web', ' '),
    'continued with a backslash': ('', '', ' \\\n  '),
}
# name: (remotes besides origin, git config, words before gh, words after the subcommand, GH_REPO in the environment)
GIVEN = {
    'origin alone': ((), (), '', '', None),
    'upstream remote': ((('upstream', '{d}'),), (), '', '', None),
    'github remote': ((('github', '{d}'),), (), '', '', None),
    'default': ((('theirs', '{d}'),), (('remote.theirs.gh-resolved', 'base'),), '', '', None),
    '-R x': ((), (), '', '-R {d}/proj', None),
    '--repo x': ((), (), '', '--repo {d}/proj', None),
    '--repo=x': ((), (), '', '--repo={d}/proj', None),
    '-Rx': ((), (), '', '-R{d}/proj', None),
    '-R=x': ((), (), '', '-R={d}/proj', None),
    'GH_REPO= in front': ((), (), 'GH_REPO={d}/proj ', '', None),
    'GH_REPO in the environment': ((), (), '', '', '{d}/proj'),
    'export GH_REPO': ((), (), 'export GH_REPO={d}/proj && ', '', None),
    'pull request URL': ((), (), '', 'https://github.com/{d}/proj/pull/12', None),
}
EARLIER_FROM_OPTION = ('-R x', '--repo x', '--repo=x')


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def hook_at(ref, folder):
    text = subprocess.run(['git', '-C', ROOT, 'show', f'{ref}:{HOOK}'], capture_output=True, check=True).stdout
    path = os.path.join(folder, 'hook_at_ref.py')
    with open(path, 'wb') as handle:
        handle.write(text)
    return load(path, 'hook_at_ref')


def clone(folder, origin, remotes, config, template):
    """A git clone with the given remotes and template, made once per combination."""
    path = os.path.join(folder, f'clone{len(os.listdir(folder))}')
    subprocess.run(['git', 'init', '-q', path], check=True)
    for name, owner in (('origin', origin), *remotes):
        subprocess.run(['git', '-C', path, 'remote', 'add', name, f'https://github.com/{owner}/proj.git'], check=True)
    for key, value in config:
        subprocess.run(['git', '-C', path, 'config', key, value], check=True)
    if TEMPLATES[template] is not None:
        os.makedirs(os.path.join(path, '.github'))
        with open(os.path.join(path, '.github', 'pull_request_template.md'), 'w', encoding='utf-8') as handle:
            handle.write(TEMPLATES[template])
    for i, (body, _) in enumerate(BODIES.values()):
        with open(os.path.join(path, f'body{i}.md'), 'w', encoding='utf-8') as handle:
            handle.write(body)
    return path


def remembered(run):
    """subprocess.run that answers a repeated call from memory; the clones do not change.

    The key holds the arguments and the cwd keyword, so a call that names its folder only
    through cwd is not answered with another folder's result."""
    seen = {}

    def call(args, *rest, **kwargs):
        key = (tuple(args), kwargs.get('cwd'))
        if key not in seen:
            seen[key] = run(args, *rest, **kwargs)
        return seen[key]
    return call


def rows():
    for given, origin, d, fork, template, body, passing, sub, chain in itertools.product(
            GIVEN, ('me', 'other'), ('me', 'other'), ('true', 'false', ''), TEMPLATES,
            BODIES, PASSING, ('create', 'edit'), CHAINS):
        if given == 'origin alone' and d != origin or given == 'pull request URL' and sub == 'create':
            continue
        yield given, origin, d, fork, template, body, passing, sub, chain


def command(given, d, body, passing, sub, chain):
    _, _, before, words, _ = GIVEN[given]
    head, tail, gap = CHAINS[chain]
    target = '' if sub == 'create' or given == 'pull request URL' else '12'
    if passing in ('--body', '-b'):
        carried = f"{passing} '{BODIES[body][0]}'"
    else:
        carried = f'{passing} body{list(BODIES).index(body)}.md'
    parts = [f'{head}{before.format(d=d)}gh pr {sub}', target, words.format(d=d)]
    return ' '.join(part for part in parts if part) + gap + '--title t ' + carried + tail


def expected_refusal(given, origin, d, fork, template, body, sub):
    """Whether the row must be refused, from its parameters alone (see the module's docstring)."""
    rules = BODIES[body][1]
    broken = 'long' in rules and sub == 'create' or 'headings' in rules and template == 'headings'
    if not broken or d != 'me':
        return False
    if fork == 'false':
        return True
    if fork == 'true':
        return False
    earlier = d if given in EARLIER_FROM_OPTION or given == 'upstream remote' else origin
    return earlier == 'me' and template == 'none'


def decided(hook, command_line, cwd, fork, gh_repo):
    os.environ.update({'PR_BODY_CHECK_GH_USER': 'me', 'PR_BODY_CHECK_FORK': fork})
    os.environ.pop('GH_REPO', None)
    if gh_repo:
        os.environ['GH_REPO'] = gh_repo
    out = hook.verdict({'tool_name': 'Bash', 'tool_input': {'command': command_line}, 'cwd': cwd}) or {}
    return out.get('hookSpecificOutput', {}).get('permissionDecision')


def main():
    ref = sys.argv[1] if len(sys.argv) > 1 else 'origin/main'
    subprocess.run = remembered(subprocess.run)
    with tempfile.TemporaryDirectory() as folder:
        clones = os.path.join(folder, 'clones')
        os.makedirs(clones)
        earlier, current = hook_at(ref, folder), load(os.path.join(ROOT, HOOK), 'hook_in_tree')
        made, total = {}, 0
        found = {'Y1': [], 'Y2': [], 'Y3': []}
        for row in rows():
            given, origin, d, fork, template, body, passing, sub, chain = row
            remotes, config, _, _, gh_repo = GIVEN[given]
            key = (origin, given, d, template)
            if key not in made:
                made[key] = clone(clones, origin, tuple((n, o.format(d=d)) for n, o in remotes), config, template)
            line = command(given, d, body, passing, sub, chain)
            env = gh_repo.format(d=d) if gh_repo else None
            before, after = (decided(h, line, made[key], fork, env) for h in (earlier, current))
            total += 1
            must = expected_refusal(given, origin, d, fork, template, body, sub)
            if after == 'deny' and not must:
                found['Y1'].append((row, line))
            if d == 'me' and fork != 'true' and before == 'deny' and after != 'deny':
                found['Y2'].append((row, line))
            if must and after != 'deny':
                found['Y3'].append((row, line))
    print(f'rows {total}; Y1 (refused where context is expected) {len(found["Y1"])}; '
          f'Y2 (a refusal at {ref} on the user\'s own repository lost) {len(found["Y2"])}; '
          f'Y3 (not refused where a refusal is expected) {len(found["Y3"])}')
    for label, cases in found.items():
        for row, line in cases[:10]:
            print(f'  {label} {row}\n     {line!r}')
    return 1 if any(found.values()) else 0


if __name__ == '__main__':
    sys.exit(main())
