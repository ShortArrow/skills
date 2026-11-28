"""Replays attack-guard's matcher over every Bash and PowerShell call recorded on this machine.

    python tools/attack-guard-replay.py [--setting ask|deny] [--against <hooks dir>] [--examples N]

Reads the transcripts under ~/.claude/projects and prints, for the attack-guard in this
checkout, how many calls each id matches and what verdict each call would get on a machine
with the given setting (default ask). With --against, the hooks directory of another copy
(a copy of plugins/attack-guard/hooks taken before a change), it prints the ids each call
gains or loses between the two, with up to N examples each, so a change to the table or the
tokenizer shows what it moves before it is committed. Project names are never printed; the
examples are the matched words, with paths and user@host addresses masked, and they stay in
this terminal.
"""
import argparse
import collections
import glob
import importlib.util
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
HERE = os.path.join(ROOT, 'plugins', 'attack-guard', 'hooks')


def load(folder, name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(folder, 'attack-guard.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def recorded_calls():
    for path in glob.glob(os.path.expanduser('~/.claude/projects/*/*.jsonl')):
        for line in open(path, encoding='utf-8', errors='replace'):
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if entry.get('type') != 'assistant':
                continue
            for block in (entry.get('message') or {}).get('content') or []:
                if isinstance(block, dict) and block.get('type') == 'tool_use' and block.get('name') in ('Bash', 'PowerShell'):
                    command = (block.get('input') or {}).get('command') or ''
                    if command:
                        yield block['name'], command


def mask(text):
    text = re.sub(r'[A-Za-z]:[\\/]\S*|/[a-z]/\S*|~/\S*|\b[\w.-]+@[\w.-]+', '<…>', text)
    text = re.sub(r'\b(ssh|scp|sftp|plink)((\s+-\S+(\s+(?!-)\S+)?)*)\s+[^\s-]\S*', r'\1\2 <host>', text)
    return text.replace('\n', ' / ')[:140]


def verdict_of(guard, found):
    if not found:
        return 'no verdict'
    refused = ('!deny', '') in found
    rest = [f for f in found if f[0] != '!deny']
    if not refused and guard.passes_alone(rest):
        return 'no verdict'
    return 'deny' if refused else guard.mode(os.getcwd())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--setting', choices=['ask', 'deny'], default='ask')
    parser.add_argument('--against')
    parser.add_argument('--examples', type=int, default=3)
    args = parser.parse_args()
    os.environ['ATTACK_GUARD'] = args.setting
    guard = load(HERE, 'here')
    other = load(args.against, 'other') if args.against else None
    total, ids, verdicts = 0, collections.Counter(), collections.Counter()
    moved, examples = collections.Counter(), collections.defaultdict(list)
    for tool, command in recorded_calls():
        total += 1
        found = guard.matches(tool, command)
        names = {t for t, _ in found} - {'!deny'}
        ids.update(names)
        verdicts[verdict_of(guard, found)] += 1
        if other:
            before = {t for t, _ in other.matches(tool, command)} - {'!deny'}
            for sign, changed in (('+', names - before), ('-', before - names)):
                for t in changed:
                    moved[sign + t] += 1
                    if len(examples[sign + t]) < args.examples:
                        source = found if sign == '+' else other.matches(tool, command)
                        examples[sign + t].append(mask(next(w for i, w in source if i == t)))
    print(f'calls {total}; verdicts with ATTACK_GUARD={args.setting}: {dict(verdicts)}')
    for name, count in ids.most_common():
        print(f'  {count:6}  {name}')
    if other:
        print('ids gained (+) or lost (-) against', args.against)
        for name, count in moved.most_common():
            print(f'  {count:6}  {name}')
            for example in examples[name]:
                print('            ', example)


if __name__ == '__main__':
    main()
