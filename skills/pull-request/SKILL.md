---
name: pull-request
description: |
  The body of a pull request, triggered by the moments that pad it or starve it: about to describe what the diff already shows, about to explain the change by the author's own circumstances, about to paste a stack trace, a log or a "verified" section, about to quote the repository's own code in a code block, about to write "X breaks" without naming the function and the line, about to send a body nobody has seen in full, about to open a pull request with its whole body in one command, about to send a large project's template with a section left thin, about to ask a reviewer what the code says, or about to cite another comment by its number alone. The scale sets the coverage: a large open-source project's template is filled in full; a small project or a team's own repository gets only what the diff cannot say. In both, repository code is linked at a commit-pinned line and a newline renders as a visible break. Use when writing or revising a pull request body or a reply to a review.
allowed-tools: Read, Grep, Glob, Bash, Edit, Write
---

# Pull request

A pull request body is read beside its diff by someone who has the diff open.
Everything the diff shows, they already have;
what they do not have is why the diff looks the way it does,
and that is the whole of what the body is for.

## The moments this replaces

| About to… | Instead |
|---|---|
| describe what the diff already shows | delete it; the reviewer is reading the diff, not a summary of it |
| explain the change by the author's own circumstances (a deadline, a downstream project, a preference) | the body is for the receiving repository; say what the change does for it, or say nothing |
| list what the pull request does not include | on a small project delete it, since what is not in the diff is not in the pull request; on a large project write it under the template's follow-up or out-of-scope heading, and nowhere else |
| send a large project's template with a section left thin | fill every section the template asks for, at the depth its maintainers review at; a thin section costs a review round |
| paste a stack trace, a log excerpt or a "verified" section | one line naming the condition and the observed result; the evidence lives in the commit, the test or a linked run |
| quote the repository's own code in a code block | link the line at the commit it was read at; a code block is for output that came from outside the repository |
| write "this breaks the parser" | name the function and the line and say how it breaks there; if that cannot be named yet, the cause has not been found |
| put a blank line after every sentence, or break a line inside an English paragraph | a blank line only where the claim changes; on GitHub a newline in a body is a visible break, so Japanese takes one sentence per line and English keeps its paragraph on one line |
| send the body straight from the command | show the whole text first; a body typed inside a command is never read as a document |
| open a pull request with its whole body in one command | open it as a draft with a body of at most 120 characters, then write the body as a file and put it in with `gh pr edit --body-file` (Procedure) |
| rewrite the body after one review comment | change what the comment named and nothing else |
| ask a reviewer how many, which or in what order, when the code decides it | say what the code makes happen, then ask only whether what they saw differs (A reply to a review) |
| answer one comment by pointing at another by its number alone | say the cause in one sentence and link that comment |

## Two scales

The body's coverage is set by who reads it and how many.
Decide the scale before writing, from the receiving repository,
not from the size of the diff.

**A large open-source project.** Many maintainers,
none of whom know the author, a pull request template,
release notes generated from merged pull requests,
and a review queue where a body that makes the reviewer ask one question costs a round trip.
Coverage is required, and the template is the specification:

- The title in the form the project uses (a conventional-commit prefix, an issue number, a component tag),
  read from the last twenty merged pull requests.
- The issue it closes, with the closing keyword the project uses (`Fixes #123`),
  or the discussion it came from.
- Motivation: the problem as the user of the software meets it,
  before the change.
- What changed, at the depth the release notes will need: the behaviour,
  not the files.
- How it was tested: the commands, the platforms, the cases added,
  and what was not tested and why.
- Breaking changes and the migration, under that heading,
  even when the answer is "none".
- Documentation, changelog entry and screenshots for a visible change,
  where the project keeps them.
- Every checklist item the template carries, ticked or explained;
  a sign-off or CLA where the project requires one.
- Follow-ups and out of scope, under the template's own heading,
  so the reviewer does not ask.

A section the template asks for is filled even when the answer is short;
a section it does not ask for is not invented.
`github-paths` says where the template lives.

**A small project or a team's own repository.** Reviewers who know the codebase and the author,
no template or a short one, and release notes written by hand.
Here the body says only what the diff cannot,
and everything below this section is the rule for that scale.
Applying the large-project coverage here produces the padded body the moments table refuses.

On Claude Code a hook tells the scale from two cues a machine can read before the command runs:
whether the receiving repository's owner is the signed-in `gh` user,
and whether the clone has a pull request template in one of the places `github-paths` names.
An owned repository is small, with a template or without one,
so a first body over 120 characters is refused.
Where the clone's template has headings, three more are refused:
a heading the template does not have,
more than one paragraph before the first heading or in a body with none,
and a heading with nothing under it.
A list or a code block continues the paragraph before it,
and a comment line left from the template is not a paragraph,
so a body of one paragraph may drop every heading and still passes.
A heading in another language or one level down,
such as `## なぜ` or a `###` under a section,
is a heading the template does not have, and is refused as such.
A table, a quote, indented code and a heading underlined with `=` or `-` each count as one more paragraph.
A comment is a line that starts with `<!--`;
one that is never closed hides the rest of the body from these section rules,
though not from the rules refused at every scale,
and a `<!--` in the middle of a line starts no comment.
The rules apply to a body given to `gh pr edit` with `--body` as well as with `--body-file`.
The receiving repository is the one named by a pull request URL given to `gh pr edit`,
else by `-R`, else by `GH_REPO`,
else the one `gh repo set-default` chose,
else the first of the `upstream`, `github` and `origin` remotes.
`gh` without a terminal takes that remote;
with a terminal and no default,
it takes the one repository the remotes and their parents make,
and stops to ask for a default when they make more than one.
The hook tells the receiving repository only for a command line made of plain words with no brace,
glob or tilde outside quotes,
quotes that open at the start of a word or after its `=` and close at its end,
with no `$` or backslash in them and no reserved word alone in them,
a backslash only right before a newline, the separators `&&`, `||`, `;`,
`|` and newline, and the words that open and close a compound command,
where `gh` is the command word,
no variable that may redirect it is assigned for it (the home and configuration directories, a GitHub token, or a `GH_` or `GIT_` variable other than `GH_REPO` and the pager, editor, browser, prompt and debug ones),
and every earlier command is one the hook can vouch for,
with no assignment before it:
a bash builtin that cannot move the directory or the environment,
`git` with a subcommand that rewrites no remote written straight after it and only options that write no file and run no program,
`gh pr` or `gh issue` with a subcommand that only reads or posts,
or one of a few programs that only read, with no option.
A word in another command's arguments or in quoted text,
such as a commit message, changes nothing,
and every `gh pr create` or `gh pr edit` in the line is judged.
Anything else, such as a `$`, a comment, a redirection, a subshell,
a carriage return, `cd`, `env` or `export`,
or `gh` inside a loop or before a pipe,
leaves the receiving repository untold,
as do a host other than github.com,
two defaults and a default on another host's remote;
a default on a remote whose name has a dot or that has no address is passed over,
as `gh` does.
An untold call keeps the rule the hook had before:
a long first body to a repository it guesses from `-R` or the upstream or origin remote is the user's own,
with no template, is refused, and the rest comes as context.
A repository of the user's own found among those remotes counts as owned only when GitHub says it is not a fork,
since a pull request from a fork's clone is usually meant for its parent,
someone else's repository.
When the receiving repository is none of the clone's remotes,
the clone's template is not that repository's,
and no section rule applies.
Someone else's with a template is large,
and none of these rules applies.
Someone else's without one is not settled by these cues,
since it may be a small project or a large one that never wrote a template.
For that, and when the owner,
the user or the body itself cannot be read,
the hook gives what the small scale would refuse as context and refuses nothing;
the scale is then the writer's call,
made from the last merged pull requests.

## Only what the diff cannot say

Five things live outside the diff and inside the body:

- **Why this choice.** The alternative that was there and the reason it lost,
  in one sentence each.
- **How it stays consistent with the code around it.** The convention the change follows is in lines the diff does not touch;
  name it, so the reviewer does not have to check.
- **When the change shows.** The condition under which the change is visible,
  and the condition under which it is not.
  "Only when the retry budget is exhausted; a first-attempt success is unchanged" tells the reviewer what to try.
- **What was not checked.** A platform,
  a path or a case the author did not run, one line each,
  so the reviewer knows where to look.
  It is the opposite of a "verified" section:
  what was run lives in the tests and the checks,
  and what was not is in neither.
- **The risk and how to undo it.** Only where reverting the merge does not undo the change:
  a migration, data already written, a release already published.

This repository's own template, `.github/PULL_REQUEST_TEMPLATE.md`,
gives each a section: Why, which takes the first two,
When the change shows, Not checked, and Risk and how to undo.
A section with nothing to put under it is deleted, heading and all,
and a body of one paragraph may drop them all;
a body of more than one goes under them,
since paragraphs that run on with no heading are what the sections are there to divide.

Everything else in a body is either in the diff or about the author.

## What stays out

- What the diff shows: which files, which functions, what was renamed.
- The author's side.
  A pull request to someone else's repository carries none of the sender's circumstances;
  the receiving project owes nothing to them and cannot act on them.
- The list of things not included, on a small project.
  Written down, it reads as a promise or an apology, and it is neither;
  what the diff lacks, the pull request lacks.
  A large project's template asks for it under its own heading,
  and there it is filled.
- Long evidence: a full stack trace, a log excerpt,
  a section headed "verified" or "confirmed".
  A reviewer who doubts the fix wants the test, not the transcript.

## Length follows the diff

A one-line diff gets a one-line body.
A body longer than its diff is explaining something the diff should have made clear,
or carrying material from the list above.

## Link, do not quote

Code that is in the repository is referred to by a link pinned to a commit:

```
https://github.com/<owner>/<repo>/blob/<full sha>/<path>#L<from>-L<to>
```

Line numbers move with the next commit;
a link that carries the commit hash does not.
On GitHub, pressing `y` on a file view rewrites the URL to the pinned form.
A code block is reserved for what did not come from the repository:
the output of a command, an error message, a response body.

## Line breaks are visible here

A pull request body is not a Markdown file.
GitHub renders a single newline in an issue,
a pull request or a comment as a line break,
where the same newline in a `.md` file renders as a space (docs.github.com).
So the source convention for repository files, one sentence per line,
changes meaning in a body:
every line ending the writer types is a line ending the reviewer sees.

Place them where the reviewer should see them.
In Japanese that is the technical-writing layout `unmachine-prose`'s Japanese layer describes:
one sentence per line, and a sentence over 120 characters broken at its 読点.
In English a paragraph stays on one line,
because a break after each sentence renders as a column of short lines and reads as verse.
In both, a blank line goes only where the claim changes (`document-structure`),
a list stays tight, and no sentence is broken with two trailing spaces or a backslash to make it fit;
a body has no width to fit.

## Name the target

"The parser breaks on empty input" is a sentence that can be written before the cause is known.
"`parse_header` at `src/parser.py#L42` indexes `line[0]` on an empty line and raises `IndexError`" cannot.
A body that can only describe the failure vaguely is a body written before the failure was located;
locate it, then write.

## Procedure

1. Open the pull request as a draft,
   with the title in the form the receiving repository uses and a body of at most 120 characters:
   the one thing the diff cannot say, or the issue it closes.
   A draft cannot be merged and requests no review from code owners (docs.github.com),
   so nobody reads it before the body exists,
   and the checks run meanwhile.
   The title is settled here because it travels in notifications and mail subjects,
   which a later edit does not reach.
   120 is a detector, not a target:
   a summary of the diff does not fit in it,
   so a first body that overflows is describing what the diff shows.
   Some repositories refuse the draft flag;
   when `gh pr create --draft` fails for that reason,
   open it without the flag and with the same short body.
2. Read the checks.
   On a large project the test plan is written from what ran,
   not from what was meant to run.
3. Write the body to a file and read it as the reviewer will.
   A body composed inside `gh pr create --body` is written without the pause in which a document is read,
   and that is where the material above creeps in.
4. Put it in with `gh pr edit --body-file <file>`,
   then mark the pull request ready.
   Marking it ready is what requests review from the code owners.
5. After a review comment, change what the comment named.
   A comment on one paragraph is not a request to rewrite the body,
   and a rewrite hands the reviewer a new document to read from the top.

## A reply to a review

A reviewer who reports what they saw knows the run,
and the author knows the code; a reply puts the two side by side.

**Say what the code predicts,
then ask for the difference.** How many windows open and what their titles start with,
how many times a request is retried, what is written to the log:
the code decides these, and the author has it open.
"One window should open, with a title starting `Export`; tell me if you saw a different number, or a title that does not start that way" costs the reviewer one comparison.
"How many windows were open, and what were their titles?" makes them count what the author could have read.

**Point at another comment with its reason and its link.** "Same cause as [the comment on the export dialog](https://github.com/<owner>/<repo>/pull/<n>#discussion_r<id>): the dialog is created before the main window is hidden." A number repeated alone,
"answered in #58", sends the reviewer to find it and still leaves them to work out whether it applies.

Both are settled before the reply is written,
since rewording cannot repair a question that should not have been asked.

## Host branches

The moment inside `gh pr create --body` is one no description can see.
The procedure removes it,
since a body that arrives through `--body-file` was a file first,
and each host covers the command for the session that skips the procedure:

| Host | Cover |
|---|---|
| Claude Code | The writing-skills plugin runs a PreToolUse hook (`hooks/pr-body-context.sh`) that injects this rule as context before `gh pr create` and `gh pr edit` run, and the rule of A reply to a review before a reply is posted through `gh pr comment`, `gh pr review` with a body, or `gh api` on a pull request's comment or review endpoint, `issues/<n>/comments` included; a second hook (`hooks/pr-body-check.py`) refuses a body with an unpinned `blob/` link, a line broken with two spaces or a backslash, or a verified heading the template does not have, and, where the scale is known to be small, a first body over 120 characters, a heading the template does not have, a heading with nothing under it, or more than one paragraph before the first heading |
| Codex | `PreToolUse` in `.codex/hooks.json` or `config.toml` intercepts shell commands (learn.chatgpt.com/docs/hooks); this catalogue does not wire it, so a project adds the same script there or relies on step 1 of the procedure |
| Copilot | `preToolUse` in `.github/hooks/<name>.json` for Copilot agents (docs.github.com); whether Copilot CLI reads it is not stated there. Not wired by this catalogue; step 1 of the procedure covers the command |
| Cursor | `beforeShellExecution` or `preToolUse` in `.cursor/hooks.json` (cursor.com/docs/agent/hooks). Not wired by this catalogue; step 1 of the procedure covers the command |
| Gemini CLI | `BeforeTool` under `hooks` in `settings.json` (geminicli.com/docs/hooks). Not wired by this catalogue; step 1 of the procedure covers the command |
| Any other host | Open the draft with the short body, write the body to a file, read it in full, then pass the file to `gh pr edit --body-file` |

## How this connects

`github-paths` says where a project's pull request template and CONTRIBUTING live,
and both outrank every rule here on that project.
`clean-docs` keeps conversation-local labels out of the body and makes it answer the reader,
not the reviewer; this skill says which of the reader's questions the body may answer at all.
`document-structure` shapes whatever remains.
`unmachine-prose` catches the closer and the "verified" section on their way in.
`grill-me`'s first check,
whether the answer is already somewhere readable,
applies to a reviewer as it does to the user:
a reply asks the reviewer only for what they saw.
The rules here rest on practice.

## Sources

- The host table above cites each host's own documentation for its pre-tool hook:
  learn.chatgpt.com/docs/hooks (Codex),
  docs.github.com/en/copilot/how-tos/use-copilot-agents/coding-agent/use-hooks (Copilot),
  cursor.com/docs/agent/hooks (Cursor) and geminicli.com/docs/hooks (Gemini CLI). docs.github.com/en/get-started/writing-on-github/getting-started-with-writing-and-formatting-on-github/basic-writing-and-formatting-syntax,
  for the rendering of a single newline in a pull request body against a `.md` file. docs.github.com/en/pull-requests/reference/pull-requests,
  for a draft not being mergeable,
  code owners not being requested on a draft,
  and ready for review being what requests them.
  No standard stands behind the body rules themselves.
