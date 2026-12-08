"""Run hooks/pr-body-check.py at a git ref and in the working tree over one table, and count violations.

    python tools/pr-body-matrix.py [ref]        (default ref: origin/main)

The table is every combination of how the receiving repository is given (origin alone, a
remote named upstream or github, a default from `gh repo set-default`, -R, --repo, --repo=,
-Rx, -R=x, GH_REPO= in front of gh, GH_REPO in the environment, an exported GH_REPO, a pull
request URL), whose it is, whose origin is, GitHub's fork answer (fork, not a fork,
unreadable), a template with headings or none, a body that breaks a small-scale rule (a long
first paragraph, a heading the template lacks), the body passed with --body or --body-file,
create or edit, and the way a person chains the call (alone, after git add, commit and push,
before another gh command). Where gh sends each row follows gh's order: a URL, -R, GH_REPO,
the default, then the remotes upstream, github, origin.

The two counts:
  Y1  the working tree's hook refuses a row gh sends to someone else's repository, or to a
      repository GitHub records as a fork;
  Y2  the ref's hook refuses a row gh sends to the user's own repository that GitHub does not
      record as a fork, and the working tree's hook does not.
The login and the fork answer are fixed with PR_BODY_CHECK_GH_USER and PR_BODY_CHECK_FORK, as
the tests fix them; the clones are real, made in a temporary folder. Exits 1 when either count
is not 0, and prints the first rows of each.
"""
import importlib.util
import itertools
import os
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
HOOK = 'hooks/pr-body-check.py'
TEMPLATE = '## Why\n\n## When the change shows\n'
BODIES = {
    'long first body': 'This body explains every file the diff touches, one by one, and then repeats '
                       'it again for good measure, padding past the limit.',
    'heading the template lacks': '## Summary\n\nIt changes a.py.\n',
}
CHAINS = {
    'alone': ('', ''),
    'after git add, commit and push': ("git add . && git commit -m 'x' && git push -u origin HEAD && ", ''),
    'before another gh command': ('', ' && gh pr view --web'),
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
    if template:
        os.makedirs(os.path.join(path, '.github'))
        with open(os.path.join(path, '.github', 'pull_request_template.md'), 'w', encoding='utf-8') as handle:
            handle.write(TEMPLATE)
    for i, body in enumerate(BODIES.values()):
        with open(os.path.join(path, f'body{i}.md'), 'w', encoding='utf-8') as handle:
            handle.write(body)
    return path


def remembered(run):
    """subprocess.run that answers a repeated git call from memory; the clones do not change."""
    seen = {}

    def call(args, *rest, **kwargs):
        key = tuple(args)
        if key not in seen:
            seen[key] = run(args, *rest, **kwargs)
        return seen[key]
    return call


def rows():
    for given, origin, d, fork, template, body, passing, sub, chain in itertools.product(
            GIVEN, ('me', 'other'), ('me', 'other'), ('true', 'false', ''), (True, False),
            BODIES, ('--body', '--body-file'), ('create', 'edit'), CHAINS):
        if given == 'origin alone' and d != origin or given == 'pull request URL' and sub == 'create':
            continue
        yield given, origin, d, fork, template, body, passing, sub, chain


def command(given, d, body, passing, sub, chain):
    _, _, before, words, _ = GIVEN[given]
    head, tail = CHAINS[chain]
    target = '' if sub == 'create' else ('' if given == 'pull request URL' else '12')
    carried = f"--body '{BODIES[body]}'" if passing == '--body' else f'--body-file body{list(BODIES).index(body)}.md'
    parts = [f'{head}{before.format(d=d)}gh pr {sub}', target, words.format(d=d), '--title t', carried]
    return ' '.join(part for part in parts if part) + tail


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
        made, total, y1, y2 = {}, 0, [], []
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
            own = d == 'me' and fork != 'true'
            if not own and after == 'deny':
                y1.append((row, line))
            if own and before == 'deny' and after != 'deny':
                y2.append((row, line))
    print(f'rows {total}; Y1 (refused for someone else or a fork) {len(y1)}; '
          f'Y2 (a refusal at {ref} on the user\'s own repository lost) {len(y2)}')
    for label, found in (('Y1', y1), ('Y2', y2)):
        for row, line in found[:10]:
            print(f'  {label} {row}\n     {line!r}')
    return 1 if y1 or y2 else 0


if __name__ == '__main__':
    sys.exit(main())
