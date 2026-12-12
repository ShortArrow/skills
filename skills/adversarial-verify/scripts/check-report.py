"""Check that a verifier's report keeps what it ran apart from what it only read.

    python check-report.py <report file>      (or - for standard input)

The report has the two headings Reproduced and Read only. A finding is a list item that
starts at the left margin under one of them, and it begins with its label: must-fix,
should-fix or nit.

  - A finding under Reproduced carries, before the next finding and under the same heading,
    a fenced block holding a command and at least one line of its output. A command is a
    line that begins with a prompt and a space. A prompt is one word that ends in `$`
    (`$`, `user@host:~$`, `bash-5.2$`), a word that ends in `#` and is not all `#`
    (`root@host:~#`), `PS>` or `PS C:\\dir>`, or letters and `>` (`mysql>`); `C:\\dir>` is
    one too and needs no space after it, as cmd prints none. A virtualenv's name in
    parentheses may stand before any of them. Other prompts (`%`, `>>>`, `[user@host ~]$`) are not read: retype the line with `$`.
  - A finding under Read only is should-fix or nit.
  - The words must-fix stand nowhere outside a fenced block but as the label of a finding
    under Reproduced: not in a paragraph, a nested item, a table or another finding's text,
    on one line or broken across two.
  - A finding under any other heading or before the first one, a label that is not one of
    the three, a fence that is never closed, and a report without both headings are refused.

It is a check on the form a careful verifier keeps, not a guard against one who means to
get past it: it cannot tell whether the output shown came from the command shown, or
whether the command exercises the finding at all.

Prints one line per refusal and exits 1, or prints nothing and exits 0.
"""
import re
import sys

HEADING = re.compile(r'^#{1,6}\s+(.+?)\s*#*\s*$')
FINDING = re.compile(r'^(?:[-*+]|\d+[.)])\s+(.*)$')
FENCE = re.compile(r'^\s*(`{3,}|~{3,})')
VENV = r'\s*(?:\([\w.-]+\)\s+)?'
PROMPT = VENV + r'(?:\S*\$|[^\s#]\S*#|PS(?:\s[^>]*)?>|\w+>)'
DRIVE_PROMPT = VENV + r'[A-Za-z]:\\[^>\s]*>'
COMMAND = re.compile(f'(?:{PROMPT}\\s+|{DRIVE_PROMPT}\\s*)\\S')
BARE_PROMPT = re.compile(f'(?:{PROMPT}|{DRIVE_PROMPT})\\s*$')
LABEL = re.compile(r'^(must-fix|should-fix|nit)\b', re.I)
MUST_FIX = re.compile(r'must[-_\s\u2010-\u2015\u2212\uff0d\u00ad\u200b]*fix\b', re.I)
SECTIONS = {'reproduced': 'Reproduced', 'read only': 'Read only'}


def read(report):
    """(lines outside fenced blocks as (heading, line), findings, whether a fence is left open).

    A finding is [heading, text, fenced blocks under it]; a block joins the last finding only
    under that finding's heading."""
    outside, found, section, fence, block = [], [], None, None, []
    for line in report.lstrip('\ufeff').splitlines():
        mark = FENCE.match(line)
        if fence:
            if mark and mark.group(1)[0] == fence[0] and len(mark.group(1)) >= len(fence) and not line.strip(' `~'):
                if found and found[-1][0] == section:
                    found[-1][2].append(block)
                fence, block = None, []
            else:
                block.append(line)
            continue
        heading, item = HEADING.match(line), FINDING.match(line)
        if mark:
            fence = mark.group(1)
        elif heading:
            section = heading.group(1)
        elif item:
            found.append([section, item.group(1), []])
        outside.append((section, '' if mark else line))
    return outside, found, fence is not None


def ran(block):
    """Whether a fenced block holds a command and a line of output."""
    lines = [line for line in block if line.strip()]
    return (any(COMMAND.match(line) for line in lines)
            and any(not COMMAND.match(line) and not BARE_PROMPT.match(line) for line in lines))


def refusals(report):
    outside, found, open_fence = read(report)
    if open_fence:
        return ['a fenced block is not closed, so the rest of the report cannot be read']
    headings = {section.lower() for section, _ in outside if section}
    missing = [name for key, name in SECTIONS.items() if key not in headings]
    if missing:
        return ['the report needs the headings Reproduced and Read only; missing: ' + ', '.join(missing)]
    refused = []
    for section, text, blocks in found:
        where = SECTIONS.get((section or '').lower())
        label = LABEL.match(text)
        if where is None:
            place = f'under "{section}"' if section else 'before the first heading'
            refused.append(f'"{text}" is {place}; a finding goes under Reproduced or Read only')
        elif not label:
            refused.append(f'"{text}" does not begin with must-fix, should-fix or nit')
        elif where == 'Reproduced' and not any(map(ran, blocks)):
            refused.append(f'"{text}" is under Reproduced with no command and output; '
                           'add the fenced block, or move it to Read only')
        elif where == 'Read only' and label.group(1).lower() == 'must-fix':
            refused.append(f'"{text}" is must-fix under Read only; reproduce it, or lower it to should-fix')
    texts = []
    for _, line in outside:
        item = FINDING.match(line)
        label = LABEL.match(item.group(1)) if item else None
        texts.append((line, item.group(1)[label.end():] if label else line))
    for (line, text), (_, following) in zip(texts, texts[1:] + [('', '')]):
        if MUST_FIX.search(text) or MUST_FIX.search(text.rstrip() + '\n' + following.lstrip()[:5]):
            refused.append(f'"{line.strip()}" says must-fix; the words stand only as the label of a finding under Reproduced')
    return refused


def main(argv):
    if len(argv) != 1:
        sys.exit(__doc__)
    try:
        raw = sys.stdin.buffer.read() if argv[0] == '-' else open(argv[0], 'rb').read()
    except OSError as error:
        sys.exit(f'the report could not be read: {error}')
    refused = refusals(raw.decode('utf-8', errors='replace'))
    for line in refused:
        sys.stdout.buffer.write((line + '\n').encode('utf-8'))
    sys.exit(1 if refused else 0)


if __name__ == '__main__':
    main(sys.argv[1:])
