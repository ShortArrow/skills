---
name: adversarial-verify
description: |
  Adversarial verification before acceptance, triggered by the moments a claim is about to pass unopposed: a subagent or tool has returned "done", "passed" or "found" and the result is about to be relayed as fact; review findings are about to be reported as confirmed though nobody has tried to kill them; a plausible document, search result or model output is about to enter a decision. A report is a claim, not an observation, and a finding nobody attacked survives by default. Not for facts one command can check — run the command. Invoke as /adversarial-verify to turn it on your own conclusion before presenting it.
allowed-tools: Bash, PowerShell, Read, Grep, Glob, Agent
---

# Adversarial verification

An accepted claim is load-bearing the moment it lands:
the next decision stands on it.
Acceptance is therefore the cheapest place to catch an error — one attack before,
or an excavation after.

## The moments this replaces

| About to… | Instead |
|---|---|
| relay a subagent's "done" as fact | run one probe that would fail if the report is wrong |
| report a finding as confirmed | write down what would kill it, then look for that |
| adopt a plausible document or search result | ask how it would read if it were wrong — plausibility is fluency, not provenance |
| grade your own work in the context that wrote it | hand the verdict to a fresh context with refute-by-default |

## A report is a claim, not an observation

A subagent's "done", a tool's "passed",
a reviewer's "confirmed" — each is a conclusion someone else drew from observations you have not seen.
Accepting the verdict imports their blind spots at zero cost.
Ask for the observation, or make one: run the test yourself,
read the diff, curl the endpoint.
The probe must be able to fail; a check that cannot fail is a ceremony.
One probe is usually enough — the point is not to redo the work,
it is to give the report one chance to be wrong.

## Write the refutation before the defense

For each claim, state the observation that would kill it — the input that breaks the fix,
the caller the finding forgot,
the environment where the benchmark inverts.
Then search for that, not for more support.
Support accumulates without limit and proves nothing;
a claim is only as good as the strongest attack it has survived.
A claim you cannot write a refutation for is not yet precise enough to accept.

## Author and judge must not share a context

Self-review passes by construction:
the context that produced the work contains the reasoning that made every choice look right,
and the judge inherits it wholesale.
Move the verdict to a context that holds only the artifact and the acceptance criteria — a subagent told to refute,
with "refuted" as the default verdict when uncertain.
What survives that is worth reporting;
what survives your own reading is just what you already believed.

## Expensive claims earn a panel

When being wrong is costly — a security sign-off, a release gate,
a conclusion about production — one skeptic is a coin flip on their blind spot.
Fan out independent skeptics with distinct lenses (does it reproduce, what does it break, who else calls this) and let a majority kill.
Diversity catches what redundancy cannot:
three identical skeptics share one blind spot three times.

## When not to bother

The attack has a cost, and spending it everywhere protects nothing.
A fact one command can check — a version, a flag,
a line count — is checked, not contested.
A claim that is cheap to reverse is accepted and watched.
The gate: what does it cost if this is wrong and nobody catches it for a week?
Below that bar, accept and move on.
A subagent's report is never below it once it is about to leave the session;
the gate below holds that line.

## The gate on subagent reports

Every subagent report is verified by another subagent before it is relayed or published.
In Claude Code the engineering-skills plugin enforces it with two hooks:
`git push`, `gh pr create`,
`gh pr ready` and `gh issue create` are refused while any report in the session has no verification completed after it,
and a turn that would end on a report received since the user last spoke is sent back once.

The hooks know a verifier by its description.
Start it with "Verify:" ("Re-verify" and the names skeptic, adversarial, refute, fact-check and cross-check are read the same way).
Give it each claim and how to break it,
the commands to rerun and the files to read,
and not the author's conclusion; with "refuted" as its default verdict,
as above.
One verifier after a batch of reports covers the batch;
a report that arrives after it needs another.

A reading obtained from another vendor's model through the shell is a report of the same kind,
and the gate counts it as one.
`consultation-path` holds how it is recognised and what the recognition was measured against.

## What the verifier ran, apart from what it read

A verifier's finding is a claim too,
and the two kinds it makes do not weigh the same.
A finding the verifier reproduced comes with the command it typed and what came back,
so the author can run the same line and see the same thing.
A finding it reached by reading alone varies with the model and with how the request was worded,
and it is where invented defects and findings too fine to matter come from;
acting on each of them costs a round of rework that fixes nothing.

So the verifier's report has two headings,
and every finding is a list item under one of them:

~~~~
## Reproduced

- must-fix: the suite stops at the time limit on the second file.

  ```
  $ python -m pytest tests/test_a.py
  1 failed in 600.01s
  ```

## Read only

- should-fix: the docstring says seconds where the code takes milliseconds.
~~~~

A finding is a list item at the left margin that begins with its label:
must-fix, should-fix or nit.
Under Reproduced, each finding is followed by its own fenced block,
holding the command on a line that begins with the shell's prompt (`$`, `PS>`, `C:\dir>`) and at least one line of what it printed.
A command that prints nothing gets `; echo $?` appended,
so the block shows what came back.
Under Read only, no finding is must-fix:
the verifier either reproduces it and moves it up,
or reports it as should-fix or nit.
A section with nothing in it says "None." as a paragraph.
The author treats a Read only finding as a place to look,
not as a defect, until a command shows it.

`scripts/check-report.py` checks the form.
It refuses a report without both headings,
a finding under any other heading or before the first,
a finding whose label is not one of the three,
a finding under Reproduced that has no command and output,
a must-fix under Read only, and a fence left open.
It also refuses the words must-fix outside a fenced block,
on one line or broken across two,
except as the label of a finding under Reproduced,
so a must-fix cannot sit in a paragraph,
a nested item or another finding's text.
Ask the verifier to run it on its report before handing the report back,
and run it again on the report received.
It checks the form a careful verifier keeps and is no guard against one who means to get past it:
it cannot tell whether the output shown came from the command shown,
or whether the command exercises the finding and is not a `cat` of the code that was read.
Rerunning one of the commands is the probe for both.

## /adversarial-verify on your own conclusion

Before presenting a conclusion, in order:
state it as one falsifiable sentence;
list the observations behind it — commands run and their output,
not impressions; write the strongest refutation you can; go look for it;
present what survived, naming the attack it survived.
A conclusion delivered with its survived attack is worth more than one delivered with ten confirmations.
