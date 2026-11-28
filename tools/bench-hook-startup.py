"""Wall time of one attack-guard call, started the way Claude Code starts a hook.

    python tools/bench-hook-startup.py [runs] [command ...]

Runs the PreToolUse:Bash command marketplace.json wires for attack-guard through bash -c,
with a hook input on stdin, `runs` times (default 30) after two warm-up runs, beside
`bash -c true` as the floor, and prints the median and the 90th percentile in milliseconds.
Any further arguments are extra shell commands timed the same way, to compare another
implementation against the same input. Each call costs this much before every Bash and
PowerShell tool call, so a change to the launcher or the table is measured here.
"""
import json
import os
import shutil
import statistics
import subprocess
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))


def bash():
    git_bash = os.path.join(os.environ.get('ProgramFiles', 'C:/Program Files'), 'Git', 'bin', 'bash.exe')
    return git_bash if os.name == 'nt' and os.path.exists(git_bash) else shutil.which('bash')


def wired_command():
    with open(os.path.join(ROOT, '.claude-plugin', 'marketplace.json'), encoding='utf-8') as f:
        guard = next(p for p in json.load(f)['plugins'] if p['name'] == 'attack-guard')
    return next(h['command'] for g in guard['hooks']['PreToolUse'] if g['matcher'] == 'Bash' for h in g['hooks'])


def main():
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    payload = json.dumps({'tool_name': 'Bash',
                          'tool_input': {'command': 'git status --short && cargo test -j 2 2>&1 | tail -5'}}).encode()
    plugin = os.path.join(ROOT, 'plugins', 'attack-guard').replace('\\', '/')
    env = {**os.environ, 'CLAUDE_PLUGIN_ROOT': plugin, 'ATTACK_GUARD': 'ask'}
    cases = {'bash -c true': 'true', 'attack-guard as wired': wired_command()}
    cases.update({extra: extra for extra in sys.argv[2:]})
    for name, command in cases.items():
        times = []
        for i in range(runs + 2):
            start = time.perf_counter()
            subprocess.run([bash(), '-c', command], input=payload, env=env, capture_output=True)
            if i >= 2:
                times.append((time.perf_counter() - start) * 1000)
        times.sort()
        p90 = times[max(0, int(len(times) * 0.9) - 1)]
        print(f'{name[:45]:45} median {statistics.median(times):6.0f} ms   p90 {p90:6.0f} ms')


if __name__ == '__main__':
    main()
