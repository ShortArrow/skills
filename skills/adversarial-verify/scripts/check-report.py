"""Check that a verifier's report keeps what it ran apart from what it only read.

    python check-report.py <report file>      (or - for standard input)

The report lists its findings as list items under two headings, Reproduced and Read only.
A finding under Reproduced carries, before the next finding, a fenced block holding the
command (a line starting with `$ `, `> ` or `PS> `) and at least one line of its output.
A finding under Read only is not must-fix. A finding under any other heading, and a report
without both headings, is refused. Prints one line per refused finding and exits 1, or
prints nothing and exits 0.
"""
import re
import sys

HEADING = re.compile(r'^#{1,6}\s*(.+?)\s*#*\s*$')
FINDING = re.compile(r'^(?:[-*+]|\d+[.)])\s+(.*)$')
FENCE = re.compile(r'^\s*(```|~~~)')
COMMAND = re.compile(r'^\s*(?:\$|>|PS>)\s+\S')
MUST_FIX = re.compile(r'\bmust[- ]fix\b', re.I)
SECTIONS = {'reproduced': 'Reproduced', 'read only': 'Read only'}


def findings(report):
    """[(section heading or None, first line of the finding, its fenced blocks)], in order."""
    found, section, fenced = [], None, None
    for line in report.splitlines():
        if fenced is not None:
            if FENCE.match(line):
                if found and found[-1][0] == section:
                    found[-1][2].append(fenced)
                fenced = None
            else:
                fenced.append(line)
            continue
        heading, item = HEADING.match(line), FINDING.match(line)
        if heading:
            section = heading.group(1)
        elif FENCE.match(line):
            fenced = []
        elif item:
            found.append((section, item.group(1), []))
    return found


def ran(block):
    """Whether a fenced block holds a command and a line of output."""
    lines = [line for line in block if line.strip()]
    return any(COMMAND.match(line) for line in lines) and any(not COMMAND.match(line) for line in lines)


def refusals(report):
    headings = {h.group(1).lower() for h in map(HEADING.match, report.splitlines()) if h}
    missing = [name for key, name in SECTIONS.items() if key not in headings]
    if missing:
        return ['the report needs the headings Reproduced and Read only; missing: ' + ', '.join(missing)]
    refused = []
    for section, text, blocks in findings(report):
        where = SECTIONS.get((section or '').lower())
        if where is None:
            refused.append(f'"{text}" is under "{section}"; a finding goes under Reproduced or Read only')
        elif where == 'Reproduced' and not any(map(ran, blocks)):
            refused.append(f'"{text}" is under Reproduced with no command and output; '
                           'add the fenced block, or move it to Read only')
        elif where == 'Read only' and MUST_FIX.search(text):
            refused.append(f'"{text}" is must-fix under Read only; reproduce it, or lower it to should-fix')
    return refused


def main(argv):
    if len(argv) != 1:
        sys.exit(__doc__)
    raw = sys.stdin.buffer.read() if argv[0] == '-' else open(argv[0], 'rb').read()
    refused = refusals(raw.decode('utf-8', errors='replace'))
    for line in refused:
        sys.stdout.buffer.write((line + '\n').encode('utf-8'))
    sys.exit(1 if refused else 0)


if __name__ == '__main__':
    main(sys.argv[1:])
