---
name: clean-docs
description: |
  Discipline for writing durable artifacts — PR bodies, commits, CHANGELOGs, ADRs, READMEs, specifications, source code. A durable artifact is read by someone who never saw the conversation, so conversation-local labels die at its boundary, and it answers the reader, not the reviewer. Derivation orders documents — living documents follow their source, records freeze at their moment — and settles where each question belongs: what, why, why-not, how much, what changed. Use when writing a PR, a commit, a CHANGELOG, an ADR, a design document or an issue, when editing a README or PRD, when unsure where a why, a why-not or a history note belongs, when an accepted ADR is about to be frozen and superseded instead of rewritten in place, when about to give an alternative the requirements already exclude the same pros and cons as the one adopted, and whenever about to write "See ADR-NNNN".
---

# Self-Contained Artifacts

A durable artifact is **read after this conversation has ceased to exist,
by someone who never saw it**.
And a set of documents has an architecture — layers,
and a direction of dependency — as surely as the implementation does.
That is the whole of this skill.

## Discipline 1: conversation labels stay in the conversation

A label is conversation-local when its definition exists nowhere but the conversation.
Severity codes coined while triaging,
names given to options while comparing them, positional references,
a nickname for a task — each works while both parties hold the context,
and none survives losing it.

**The test is not the shape of the label.
It is whether a reader holding only the artifact can find out what it refers to.** A PR body saying

> This PR fixes all three (the audit's H1-H3): ...

names nothing, because H1–H3 is defined in no document.
It fails identically as "fixes the two we discussed",
"applies option B",
or "resolves the pagination thing" — the shorthand differs,
the defect does not.

### Rules

1. **Expand the label at the moment it enters the artifact**,
   not later in review.
   What replaces it is plain text: which file, and what about it.
2. **Check before submitting that the artifact stands alone.** Reading only this artifact,
   can someone tell (a) what changed, (b) why, and (c) what is left?
   If it needs the conversation log or your memory, rewrite it.
3. **Labels are fine inside the conversation.** What is forbidden is carrying them across.
4. **PR bodies are where this leaks most.** They tend to be written from a summary of the conversation rather than from the commits.
   Which of the reader's questions a pull request body may answer at all is `pull-request`'s.
5. **Deixis fails the same test.** "on this machine", "in our setup",
   "here" — the writer knows which one, and the artifact never says.
   A measurement qualified this way cannot be judged by anyone else:
   they cannot tell whether it would hold for them.
   Name the thing, or point at a document that describes it.

## Discipline 2: the artifact answers the reader, not the reviewer

Most edits to an artifact are made because someone said it was wrong.
That is exactly when the addressee slips,
and the sentence that goes in answers the person who complained.

An index page opened with "the tool pages say what is installed, these say why".
Counted, the claim held for three of eight pages.
Deleting it was right.
What replaced it was not:

> They are not the other half of the tool pages.
> Those are readmes kept beside the configuration they document…

No reader had assumed a pairing.
The replacement answers a question only the reporter asked,
in a document the reporter will never read again.

### Rules

1. **Removing a wrong sentence does not require writing a right one.** Delete it and stop.
   What surrounds it usually already carries the point,
   which is why the wrong sentence was removable.
2. **Do not explain a relationship that does not exist.** "X is not Y" earns its place only where a reader would otherwise assume it.
   Otherwise it teaches them that somebody once did.
3. **Do not let the document vouch for itself.** "the number above is not something anyone has to remember to measure",
   "that check earned itself immediately", "last green on 2026-07-16".
   These assert the quality of the work in place of doing it,
   and a reader who doubts the number is not reassured by a sentence claiming it is reliable.
4. **Keep project housekeeping out.** Which files were kept,
   why a script's default switch is what it is,
   what CI last did — decisions about the project,
   not knowledge about its subject.
5. **The author appearing as a character is the tell.** "two readers: the person at the machine, and CI." The moment the writer is in the text,
   the addressee has already moved.

### The test

For each sentence, **who is asking this?** If the only person who would ask is you or your reviewer,
cut it.
A reader arrives with a problem, not with a history of your edits.

## Discipline 3: derivation orders the documents

### The axiom

**What is derived is more volatile than what it derives from.** A requirement derived from a use case moves when the use case moves;
the use case owes the requirement nothing.
Protecting the stable from the volatile — DIP exactly — then needs only one rule:
**never make the less derived depend on the more derived.** Everything below is a theorem of this.

### Two kinds of derivation

- **Specification derivation** — an artifact derived from another and obliged to keep following it:
  a use case refines the solution, a requirement derives from a use case,
  a design satisfies a requirement, a test plan satisfies the design.
  Volatile because it must track its source.
- **Record derivation** — a judgment or an observation taken from an artifact at a moment:
  a test run records what held that day; a CHANGELOG entry, a PR,
  a commit record what changed. **Frozen when written.** Volatile not because it moves — it never moves again — but because it is true only of its moment,
  and every later revision of its subject leaves it further behind.

### The layers, derived

Specification derivation orders the living documents from stable to volatile — solution,
use case, requirement, design,
infrastructure — and every record hangs below the artifact it records.
Coarsened to two layers, this is the familiar table:

| Layer | Documents | Nature |
|---|---|---|
| Upper — specifications, present tense | Design intent and the ADRs that hold it, principles, PRD and specifications, README, source code and schemas | Describe how things *are*; edited as they evolve |
| Lower — records, past tense | Design document (a proposal, frozen at approval), CHANGELOG, release notes, PR, issue, commit | Append-only; frozen when written |

The design in the upper row is the living description of how the system is arranged;
the design document in the lower row is the proposal that was approved on a date,
and Discipline 5 is about the latter.

The order is fractal: records have their own gradient (commit < PR < CHANGELOG),
and the theorems apply across every level of it,
not only at the two-layer boundary.
The axiom classifies by obligation, not by the edge's name:
a risk register *threatens* rather than derives,
but it must keep following the artifacts it threatens — a risk retires when the design that carried it changes — so it sits on the volatile side and holds the pointer.
A "risks" section inside a requirement or a design is that pointer written backwards.

Derivation is one axis through the living layer.
Diátaxis (Daniele Procida) supplies the other:
it sorts documentation by the reader's need into tutorials,
how-to guides, technical reference and explanation,
along two axes — practical against theoretical,
and acquisition against application.
The two orderings do not compete.
Derivation says which document may depend on which;
Diátaxis says which reader a page is for.
A page that tries to be two of the four at once has the same smell as a document that sits in two layers,
and splitting it by need is the fix on that axis.

### Design intent is a living document

The original ADR already puts its weight where few of its users do:
in the Context — "the forces at play", "probably in tension",
stated value-neutrally — kept so that a later reader is not left with the two blind paths,
accepting a decision whose reasons may have expired or reversing one whose reasons still hold (Nygard, 2011).
The verdict was never the payload; the forces were.
A pile of verdict-only ADRs with thin context is the concept misread,
and it only grows.

Write the forces in the present tense instead, as **design intent**:
a living document, one section per topic,
stating what the design protects, which forces are in tension,
what it refuses and why while that reason holds,
how the next case of the same kind is decided,
and the gate that enforces it where one exists.
When the forces change,
the section is edited like any living document — and under version control every edit is the snapshot a frozen ADR used to be,
so "what were the forces then" is answered by the history of one file.

An ADR is design intent cut one file per decision,
and it is kept the same way.
When the decision changes, its ADR is rewritten in place,
whatever its status, so that it states the decision in force;
the design it replaces moves to its Alternatives with the reason it was dropped,
and git history keeps every earlier text.
An ADR carries a status (Draft, Accepted or Withdrawn) and no date,
since git records when each version was written;
it moves to Accepted only when its Open questions are empty,
and its number is never reused.
Its file keeps its slug when its title is rewritten,
so a commit that named it by the old title still reaches it through `git log -p` on that path.
Freezing an accepted ADR and superseding it with a new one spreads the decision in force over a chain of records,
and the reader has to follow every link to learn what holds now.

What remains for a standalone frozen record is the judgment only its moment explains:
made under a constraint that has since vanished,
and touching no standing intent.
Its natural size is a commit message.

When a repository starts keeping ADRs,
its own ADR policy is record 0000, and decision records start at 0001.

### Theorems

1. **References run more-derived → less-derived only.** A reference is a dependency.
   "See PR #412" in a README makes the least derived document depend on a frozen record:
   when the code moves on,
   the stable side still points at a moment that no longer describes it,
   and the reference only exports the body's failure to explain itself.
   The pointer belongs to the record — a PR naming the file and section it concerns is correct.
2. **Mutual links are forbidden.** Derivation is an order;
   a bidirectional link is a cycle in it,
   and one of the two edges is always the stable depending on the volatile.
3. **A record must stand on its own.** Frozen means it will not follow later revisions of what it cites,
   so never cite by section number or path alone — quote a sentence of what is referred to.
4. **A living document describes only the present.** Former behaviour,
   "this used to be…",
   how the decision was reached — record material stored in a following document.
   Git holds the diffs, the design intent the why,
   the body the current What.
   (A permanent fact such as "renamed in 0.0.34" may stay.)
5. **What is still moving does not belong in the stable layer.** "Not decided yet",
   "later", "provisional" in specification prose break the body's promise of being the settled present.
   Separate into a TODO, or promote into a roadmap — itself a living document.

### Where each question lives

The question word alone does not pick the document; its tense does.
Answered in the present, the question describes how things are,
and the answer belongs to a living document at its derivation level.
Answered in the past, it is true of a moment,
and the answer belongs to a record at its unit.

Present tense, to the living layer:

| Question | Asked in full | Home |
|---|---|---|
| what | What it is and does | Domain model and specification; the interface contract in its docstring |
| who, whose | Who is responsible, and whose it is | Boundary and responsibility design |
| when | When it applies | Use case — the trigger and the conditions |
| where | Where it runs | Infrastructure configuration |
| how | How it works | The implementation body; how to operate it, the runbook |
| which | Which one is in use | Design and lockfile show the outcome; the reason behind the choice goes to the design intent |
| why (standing) | Why it is this way, while the reason holds | Design intent — the forces, their tension, what is protected; a section, or the decision's ADR |
| why-not (standing) | Why not the alternative that keeps being suggested | Design intent — a standing refusal, with its reason |
| whatever (holds) | Whatever happens, what still holds | Invariants — the type, the domain model's constraints, the docstring's contract |
| whatever (open) | Whatever it happens to do | Behaviour left open, named as unspecified in the specification, so nobody builds on the accident |
| what-if | What could go wrong | Risk register |
| what-next | What is undecided | TODO or roadmap (theorem 5) |

Past tense, to the record layer:

| Question | Asked in full | Home |
|---|---|---|
| what-changed | What changed | Commit; PR at branch scope; CHANGELOG at release scope |
| why (change) | Why it changed | The commit message |
| why (moment) | Why it was judged so then, when only that moment explains it | The commit message of the change it decided; the forces as they stood are in the design intent's history |
| how-much | How much, how fast | A measurement record that names its method and date |
| when-did | When it happened | Every record carries its date |

Why splits by tense before it splits by unit.
A why that still holds is not history:
it lives in the design intent and is edited out the day it stops holding.
The commit message answers for its own diff — the pressure that produced this change,
in a sentence or two — and when a standing intent stands behind it,
names that section by its title, which grep can find.
Its form, as opposed to which questions reach it,
is `commit-message`'s.
A paragraph copied from one document into another must be edited in both when either moves,
which is the dependency the layering exists to forbid.

Why-not splits the same way.
The alternative that keeps being attempted is refused for a reason that still holds,
and that refusal belongs in the design intent,
where the contributor who arrives to "simplify" reads it in the present tense before the attempt.
Written as the present — X is refused while Y holds — it is not history,
so theorem 4 is untouched;
the day it stops being true it is edited out like any living sentence.
Only the rejection that expired with its moment is record material,
and a road not taken has no diff,
so the commit that declined it says so in a sentence.

### Code comments

Code is a living document, so the theorems apply to its comments:

- **No inline comments inside a function.** Intent belongs in the names and the structure.
  The one legitimate exception is a constraint the code cannot express — an invariant,
  an external specification, a deliberate why-not.
  Never narrate what the next line does.
- **A comment on a variable is a signal to rename it.**
- **A docstring is where the interface contract goes** — what it does,
  its arguments, its return value, its invariants.
  The How lives in the body.
- **No history, no provenance** — theorem 4, and Discipline 1:
  `// this used to be synchronous`, `// added per review`.
  A comment records only what constrains the code now.
- **`// TODO` is theorem 5 leaking into code.** Move it to the tracker or the roadmap.

### The reader who wants to know why

They read the design intent, which is living,
so any other living document may point at it — theorem 1 permits that direction.
For the forces as they stood at some past decision,
the intent's own history is the series of snapshots.
Where standalone frozen records exist,
they are indexed at the entrance to their layer and each names the file and section it concerns;
the path to a record is the record's responsibility,
not the specification's.

### Litmus test

For the reference you are about to write:

- "Without following this, the **current specification** is unclear" → the body is underexplained.
  Delete the reference and finish the body.
- "Only someone asking **why it is this way** would follow it" → that question is the design intent's to answer.
  Pointing at the intent is legal, living to living;
  inlining the why is not needed.
- The target is a record (CHANGELOG, PR, commit) and you are writing a living document → the less derived depending on the more derived.
  Do not write it.

### The axiom, mechanised

Prose that says a document should follow its source is followed the way instructions are followed:
well at the start, worse as the context grows.
Where the repository can check it, the rule becomes a gate instead.
Here the moment is the push,
because a surface change and the document that describes it are each correct alone and wrong together,
and nothing before the push compares them.
`hooks/docs-follow.py` refuses `git push` while an outgoing commit changes a surface — a skill body,
a hook, a script, the marketplace — and no living document changed with it.
A living document here is a README, a CONTRIBUTING.md wherever it sits,
a skill body or a page under `docs/`.
A `.json` file is a surface only where Claude Code or a hook reads it (`plugin.json`, `hooks.json`, `marketplace.json`, `.mcp.json`, `.claude/settings.json`, or one under `hooks/` or `scripts/`),
so an editor setting such as `.vscode/extensions.json` or a `package.json` changes without one.
It reads the repository the push runs in,
following a `cd` earlier on the line and git's `-C`,
not the directory the session sits in.
It judges what the push sends:
a push that names a branch or a refspec sends its source side,
whatever branch is checked out, and one that only deletes sends nothing.
A push that names none sends the branch checked out,
and its outgoing commit is one the upstream lacks, or,
on a branch with no upstream yet, one no remote has,
so the first push of a new branch is judged too.
A commit a branch of the remote already has is not outgoing,
so a branch that merged main does not answer for main's commits,
a bot's dependency bump among them.
A merge answers only for the lines it wrote itself, its combined diff,
not for what it took from either side.
A test is neither a surface nor a document wherever it lives:
under a folder named `tests`, `test`,
`__tests__` or `spec` at any depth,
or named the way a test runner finds it (`test_*.py`, `*_test.go`, `*.test.mjs`, `*.Tests.ps1` and the like),
so a commit that adds only a failing test goes out ahead of the one that implements and documents it.
A surface file named like a test, `hooks/test_x.py`,
leaves the gate by its name.

Three properties make it survivable rather than something switched off within a month:

- **A record never satisfies it.** Touching the CHANGELOG does not excuse a surface change,
  because a record freezes when written and cannot follow anything.
- **A document alone always passes.** A prose repair has no surface to follow,
  and a check that forbids legitimate one-sided edits gets disabled.
- **The excuse is a commit,
  never a path.** `hooks/docs-follow-exceptions.txt` takes a full forty-character sha and a reason;
  a commit's contents never change,
  so the excuse cannot outlive what it excused,
  and a path would be a permanent hole.
  The file itself is not a surface,
  or the commit that adds an excuse would need one of its own.
  Every refusal lists the entries that no longer match an outgoing commit,
  because an expired entry reads exactly like a working one.

Staleness is read from commits rather than file times,
for the reason `i18n-parity` gives:
a checkout does not preserve modification times,
so an mtime comparison passes on a fresh clone whatever the state.

## Discipline 4: living documents belong under the docs root

- **Keep one entrance to the present.** Scattered living documents make it unclear which one is currently right,
  and versions drift apart as updates are missed.
  Consolidate under the docs root, with a clear index.
- This is about **physical placement**, not reference direction.
  The purpose is to maintain a single entrance to the current specification.

## Discipline 5: a design document is read for its decision

A design document is a proposal:
it makes the uncertainty visible before implementation starts and removes as much of it as the subject allows,
and how much that is depends on the subject, not on the template.
Its reader is deciding whether to approve it,
and that reading fails in four ways a correct document can still fail:
every point at equal weight,
so the decisive judgement and the obvious premise get the same paragraph;
the decision after the survey that led to it;
template headings filled because they are there;
and an alternative the requirements already rule out given the same pros and cons as the one adopted.

The shape is the shape any document has (`document-structure`: the conclusion first, headings that name their content),
plus four sections that carry the proposal's own content:

1. **Non-goals.** What this does not decide,
   so generalities outside the scope have nowhere to go.
2. **Alternatives**, as a table with one row per option and the reason it was rejected,
   at the length the reason needs.
   An option the requirements exclude is one row, not a section.
   If none was considered, say so in one line;
   that is a finding the reviewer needs, not a gap to fill.
3. **Concerns.** The doubts that remain after the choice,
   and the questions the author could not answer and wants help with.
   This is the section a reviewer reads most carefully,
   because it is where the author's thinking shows.
4. **Undecided.** What is deliberately not decided now,
   with why not now and who decides it when.
   Naming it shortens the lead time to implementation,
   and each item becomes a ticket after approval.

The reviewer's test from Discipline 2 applies per section:
if the reviewer could understand the decision without it, cut it.

In this skill's tables the decision is the which,
the alternatives the why-not at that moment,
the concerns the what-if and the undecided the what-next.
The design document is the record that takes them together at one date;
what survives approval moves to the living layer:
the refusal to design intent, the concern to the risk register,
the undecided to the roadmap.

When the writing is delegated to a model,
the instruction has to say what not to write.
Told only to be thorough,
a model fills every heading and gives every option both sides. 依田's experiment (Sources) ran one issue with a byte-identical implementation under two instructions:
「メリット・デメリットなどを詳しく記載」 produced a 284-line design document with 32 headings,
and a seven-line instruction close to the list above produced 41 lines with 6 headings.
Put the list in the prompt;
`unmachine-prose` says the same of its checklists.

## Sources

- Michael Nygard, "Documenting Architecture Decisions", 2011-11-15,
  cognitect.com — the Context section's definition and the two blind paths,
- Diátaxis, diataxis.fr, by Daniele Procida — the four types and two axes as stated on the site.
  No version is published; the site is the reference.
- pospome, 「優秀なエンジニアが書くDesign Docは何が違うのか?」,
  www.pospome.work/entry/2026/08/24/223309, published 2026-08-24:
  the design document as the place uncertainty is made visible,
  and alternatives,
  concerns and undecided items as the three sections a reviewer reads.
- 依田 (take-yoda), 「生成AIが書いたドキュメントを読みたくない」,
  qiita.com/take-yoda/items/e5d9ce6618523af1ffc5:
  the four ways a generated design document tires its reader,
  the decision-first shape with non-goals and an alternatives table,
  the per-section test,
  and the 284-to-41-line measurement on one issue with one implementation.
