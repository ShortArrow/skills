# Contributing

## Layout

```
skills/<name>/SKILL.md           the skill
skills/<name>/scripts/           anything it executes
skills/<name>/references/        material the body links to, read only when needed
hooks/                           scripts the plugin hooks run (Claude Code only)
tests/<name>/firing-tests.md     its scenarios and recorded runs
tests/fixtures/<name>/           the repository a scenario runs in
tests/check-portability.ps1      manifests, hosts, invariants, sources
tests/skill-doctor.py            health of every skill, as the host will see it
tests/reflow-prose.py            wraps prose one sentence per line, in any language
tests/run-firing-tests.sh        the behavioural runner
.claude-plugin/marketplace.json  plugin grouping
docs/design-intent.md            the forces behind these shapes
vendor/<plugin>/                 a fork of someone else's plugin, as a submodule
```

`SKILL.md` opens with YAML frontmatter holding `name` and `description`.
The name matches the directory;
the portability check refuses a mismatch.

## A vendored plugin installs the commit its submodule records

`vendor/yomiyasu` is the fork ShortArrow/yomiyasu (MIT, upstream nanaism/yomiyasu),
on its `shortarrow` branch:
upstream unchanged except one paragraph and `references/local/`,
where the owner's own rules go.
Claude Code clones a marketplace with `--no-recurse-submodules`,
so a source pointing into `vendor/` would install an empty directory;
the marketplace entry fetches the fork by URL instead,
and its `sha` pins the install to the commit the submodule records.
`tests/test_vendor_pins.py` fails when the two differ.

To ship a change to the fork:

1. Commit and push it on `shortarrow` inside `vendor/yomiyasu`.
2. In this repository, stage `vendor/yomiyasu` and set the entry's `sha` to the same commit.
3. Run the tests, commit and push.
4. Run `claude plugin uninstall yomiyasu@shortarrow-skills`,
   then `claude plugin install yomiyasu@shortarrow-skills`.
   `claude plugin update` compares the version in the fork's `plugin.json`,
   which a local rule does not change, and reports it already latest.
   `gitCommitSha` in `~/.claude/plugins/installed_plugins.json` shows the commit installed.

Nothing here fetches the upstream,
so `.claude/settings.json` runs `hooks/upstream-behind.py` when a session starts in this repository.
It asks GitHub for the upstream's `main` with `git ls-remote`,
and when the fork's HEAD does not contain that commit it fetches it,
counts what the fork lacks and puts the count into the session.
Once the fork was twelve commits behind, Windows fixes among them,
and nobody had noticed.
An unreachable upstream or a submodule not checked out passes in silence.
The check lives in the project's settings and not in a plugin's hooks,
because a plugin's hooks run in every repository.

The installed plugins fall behind the same way.
Once the installed plugins were still at a commit nearly four weeks old,
and a rule pushed to the catalogue reached no session.
So the engineering-skills entry runs `hooks/update-own-plugins.py` asynchronously when a session starts.
It compares each plugin whose source is this repository with the HEAD the marketplace installs from:
the clone's HEAD for a marketplace added from a directory,
the remote's HEAD, read with `git ls-remote`, for one added from GitHub.
What is behind gets `claude plugin update`,
after `claude plugin marketplace update` for a remote marketplace,
and the next session loads it.
A vendored plugin is left to the procedure above.
This one lives in a plugin's hooks because it concerns the install,
which every repository shares.

The same entry runs `hooks/claude-local-exclude.py`,
which keeps the files Claude Code writes for one machine out of git in whatever repository the session opens:
`.claude/settings.local.json`, `CLAUDE.local.md` and `.claude/worktrees/`.
The lines go into the repository's own exclude, the file `git rev-parse --git-path info/exclude` names,
and not into `.gitignore`, because a `.gitignore` line would itself be committed for everyone.
A worktree gets the main repository's exclude, which every worktree reads.
Only missing lines are added;
a directory outside a work tree, a bare repository and an exclude it cannot write pass in silence.
`tests/test_claude_local_exclude.py` holds each case.

A fresh clone of this repository needs `git submodule update --init` before the fork can be edited;
installing the plugins does not.

## A plugin taken unchanged is pinned, not forked

A fork exists to carry a local change.
Where someone else's plugin is taken as it stands,
there is nothing to carry,
so it gets no submodule and no copy under `skills/`:
the marketplace entry fetches it by URL and pins it with `ref` and `sha`.
`security-audit` is cloudflare/security-audit-skill that way.

Without a submodule no sha holds the pin,
so `tests/test_upstream_pins.py` asks the remote:
the entry names both a `ref` and a full `sha`,
and that commit is still an ancestor of the ref.
A rewritten or dropped commit fails; an unreachable remote skips,
because the pin was reviewed when it was set.

The catalogue's own gates read `skills/` only,
so a pinned plugin is not held to this repository's house style — its files are upstream's to shape.
What this repository owes such a plugin is the review in `adopt-dependency` and `dependency-licenses`,
recorded in `docs/dependencies.md`, next to the sha it covers,
and a bump that is a fresh review rather than a newer number.

## Language-neutral rules, with language layers

A skill's body is the rule that holds in every language, in English.
What differs by language goes in `references/<language>.md` (today `references/japanese.md`),
and the body names it from a section called **Language layers**,
placed right after the introduction and worded the same way in every writing skill,
so the layer is loaded whenever the draft is Japanese and never otherwise.
Material specific to a market rather than a language takes the same shape (`regulated-claims` and its `references/japan.md`) and carries its own `## Sources` block.
The portability check refuses a layer file the body does not name,
and a named path the directory lacks.

A stack takes the same shape.
`architect`'s body is the placement rule that holds in every language,
and `references/<stack>.md` (today `references/csharp.md`, with its longer material in files prefixed `csharp-`, and `references/go.md`) holds what one language,
a framework or a binary boundary spells differently,
named from a section called **Stack layers**.
A session reads the layer for the stack in hand and no other,
so what it loads grows with the stacks it touches and not otherwise.
`docs/design-intent.md` carries the reasoning.

## Prose is wrapped one sentence per line

In every language: a sentence ends a line,
in Japanese a sentence of 120 characters or fewer stays on one line and a longer one breaks at every 読点 (the half up to the 読点 on one line, the half up to the 句点 on the next, a middle line per further 読点; a fragment of six characters or fewer such as また、 stays with its clause),
in English a sentence wider than about 72 columns breaks after a clause separator (, ; :),
and a line never breaks inside a word, a bracket or a quoted phrase.
A fixed-width wrap re-flows a whole paragraph in the diff when one word changes and puts breaks where no reader pauses;
in Japanese it also splits words and can render as a stray space.
`python tests/reflow-prose.py <file>` applies the rule,
with the sentence ends and separators of each language layered on from the characters in the paragraph,
and refuses to write if anything but whitespace and blockquote markers would change.
`--check` lists the files that are not yet in shape.

## The description is the part that is always on

A host loads every installed skill's name and description into every session and reads the body only when the skill fires.
In Claude Code, `claude plugin details <plugin>@shortarrow-skills` shows that split for one plugin,
skill by skill.
Codex applies a discovery budget when many skills are installed and shortens descriptions to fit it.

So the description is paid for continuously, and it has one job:
to let the model decide whether the skill applies.
Detail goes in the body, where it costs nothing until it is used.
Synonyms of words the description already contains add nothing,
and a second language adds nothing either;
the skills Anthropic ships are English-only and fire in every language.
What the description should spend its words on is the boundary with its siblings:
four skills here answer to the word "screenshot",
and the description is the only place that can say which one owns which case before one of them fires.

Descriptions here are written as the moments the skill replaces ("about to …"),
because a skill fires on a moment and a glossary fires on nothing.
The moment is placed before the act,
so the skill prevents rather than repairs;
a rule that can only be applied to finished text arrives after the habit has already shaped the next paragraph.
`docs/design-intent.md` carries the reasoning.
Short is not the goal; ambiguity and the budget are.
A long description made of concrete moments does not over-fire (the S4 and S5 scenarios measure that),
a short one made of a domain name does;
OpenAI's guidance for GPT-6 Astra (developers.openai.com/blog/rethinking-skills-and-prompts-for-gpt-6-astra) draws the same line with "use when working with databases" against "use when adding or changing a migration".

Claude Code caps the listing twice,
and both caps were read from the client's own code (`skillListingMaxDescChars`, `skillListingBudgetFraction`).
One description is cut at 1,536 characters.
GitHub Copilot CLI is stricter:
its skill schema rejects a description over 1,024 characters and the skill is not listed at all (read from its bundle; four skills here were missing from Copilot until they were shortened).
`tests/skill-doctor.py` refuses one over 1,000 so both the tail and the Copilot listing survive.
The whole listing is also capped at 1% of the context window in characters,
8,000 at a 200k window.
Over that, the skills with the fewest recorded uses lose their descriptions first and are listed by name only,
so a skill that has never fired cannot fire on its description,
and a new skill starts at the back of that queue.
This catalogue's descriptions together run to several times that budget,
so with two or more of its plugins installed the default is exceeded.
The count and the total move with every skill added,
so neither is written here:
`tests/skill-doctor.py` prints the per-plugin totals and the fraction that would hold this catalogue alone.
The README carries the fraction installers are told to set,
rounded up so one more skill does not invalidate it — raise it there when the measured fraction reaches it.
The budget is shared with every other plugin and the bundled skills,
and the real figures are in the debug log:
one session with this catalogue,
two other plugins and the bundled skills listed 59 skills at 37,792 characters against a 30,000-character budget at the default fraction,
and nothing was truncated at 0.05.

## A rule added asks for one to go

The commit that adds a rule — a new skill,
a row in a skill's moments table,
a section — looks for what it makes redundant elsewhere and removes it in the same commit:
another skill's row or paragraph that now says the same thing,
a skill whose remaining content the new one covers,
a rule the new one contradicts.
Where the overlap is partial,
one skill keeps the rule and the other names it in its connections.
In code, a rule made obsolete by a new one gets removed because the code and its tests show it:
an agent asked to add a rule to a small fictional module removed the rule it superseded in 12 of 12 headless sessions,
with no skill loaded.
A skill shows neither, and no check notices when one stops earning its place.
At the time this catalogue's history held 51 skills added and none deleted,
and 27 of its 49 skills had no Skill call and no slash command in this machine's transcripts of the ten weeks before,
firing-test sessions included.
Every description is paid for in every session (above),
so a skill kept by default is not free.
The search starts from the new rule's moment:
grep the other skills for its trigger words and read the hits.
A whole skill is a candidate when its moments are all named elsewhere,
or when it has not fired; use on another machine counts,
so look there before deleting one.

## Host branches

A skill whose procedure names a tool (`AskUserQuestion`, `Read` with `pages`, `Agent` with a model) carries one row per host — Claude Code,
Codex, Copilot, Cursor,
Gemini CLI — and a final "Any other host" row that gives a substitute procedure.
Rows hold only mechanisms a host's own documentation states,
with the date checked;
an undocumented capability is written as `not documented (checked <date>)` and falls through to the last row.
The Claude Code and Codex rows are pinned by string invariants in the portability check,
so a later edit that generalises them into host-neutral prose fails the run.
Prose-only skills need none of this.

Where each host reads skills from,
which is what `npx skills add -g` resolves for the reader:

| Host | User directory | Project directory |
|---|---|---|
| Claude Code | `~/.claude/skills` | `.claude/skills` |
| Codex | `~/.codex/skills`, `~/.agents/skills` | `.agents/skills` |
| Copilot in VS Code | `~/.copilot/skills`, `~/.agents/skills`, and `~/.claude/skills` | `.github/skills`, `.claude/skills`, `.agents/skills` |
| Copilot CLI | `~/.copilot/skills`, `~/.agents/skills` | `.github/skills`, `.claude/skills`, `.agents/skills`; `/add-dir` loads `.github/skills` |
| Cursor | `~/.cursor/skills`, `~/.agents/skills`, `~/.claude/skills`, `~/.codex/skills` | `.agents/skills`, `.cursor/skills`, `.claude/skills`, `.codex/skills` |
| Gemini CLI | `~/.gemini/skills`, `~/.agents/skills` (the alias wins ties) | `.gemini/skills`, `.agents/skills` |

The directories above were checked against official documentation.

The format itself is not specific to one host.
The same folder-with-a-manifest shape is used across agents,
and each states its own in its documentation:

| | |
|---|---|
| [agentskills.io](https://agentskills.io) | The specification |
| [claude.com/skills](https://claude.com/skills) | Claude |
| [docs.github.com — about agent skills](https://docs.github.com/en/copilot/concepts/agents/about-agent-skills) | GitHub Copilot |
| [developers.openai.com — tools and skills](https://developers.openai.com/api/docs/guides/tools-skills) | OpenAI, from the API |
| [developers.openai.com — skills in the API](https://developers.openai.com/cookbook/examples/skills_in_api) | The same, worked through |
| [learn.chatgpt.com — build skills](https://learn.chatgpt.com/docs/build-skills) | ChatGPT |
| [geminicli.com — skills](https://geminicli.com/docs/cli/skills/) | Gemini CLI |
| [skills.sh](https://www.skills.sh/) | Directory of published skills |

## A hook for the moment a description cannot see

A description fires when the model decides what to do next.
A body typed inside a Bash call (`gh pr create --body ...`) is written without that pause,
at the end of a long session, from the conversation,
and that is where pull request bodies go sloppy.
The writing-skills entry in `.claude-plugin/marketplace.json` declares a PreToolUse hook on `gh pr *` that injects the rule as context before the command runs:
the body is written from the commits and the diff, says what changed,
why and what is left, carries no conversation-local labels,
and is checked against `pull-request`, `clean-docs`,
`document-structure` and `plain-language`.
The hook is written inline in the marketplace entry,
because that is the only form a marketplace entry accepts:
a file path is silently ignored,
and a `hooks/hooks.json` at the shared plugin root would register once per plugin.
The script it runs, `hooks/pr-body-context.sh`, prints one JSON object.
Codex, Copilot, Cursor and Gemini CLI document a pre-tool hook of their own (`pull-request` lists each),
but a marketplace entry can wire only Claude Code's,
so on those hosts the descriptions still carry the moment and a project wires the same script itself;
the hook is the backstop for the one place a description is blind.

The engineering-skills entry declares a Stop hook for the other blind moment,
the last sentence of a turn.
`hooks/own-the-call-stop.py` reads the closing paragraph of the reply,
skips quoted spans,
and blocks once when it leaves a decision with the user (「お任せします」, "up to you", "shall I");
the reason carries `own-the-call`'s rule,
and the agent rewrites the closing.
Replayed over 4,470 turn endings in this machine's transcripts it blocked 205,
and a sample of 25 were all decisions handed back without a pick.

A phrase list catches the words of a hand-back, not its shape:
a closing can say 「進めてよいですか？」 with only the benefit named and pass it.
So two judges ask a second,
small model to refute every question put to the user against `own-the-call`'s four parts.
One is a prompt hook (`type: "prompt"`),
PreToolUse on `AskUserQuestion` with `continueOnBlock`,
so a failing question comes back to the agent as the tool's error and is rewritten;
the other, `hooks/own-the-call-judge.py`,
runs at Stop beside the phrase list and reads the closing.
Both first ask for the ground: a line in the ask,
`Why ask:` or 「聞く根拠：」,
naming which of `own-the-call`'s five it is,
and refuse an ask with no ground line or one the ask does not fit;
the refusal says to decide and report rather than to rewrite.
The rule came from one evening's session that asked about a restart,
copying its own mod and a file name,
and was asked back why any of that needed the user.
A question for a fact only the user holds passes on its ground line alone,
because that is `grill-me`'s and has no position to take.
The question's prompt lives inline in the marketplace entry,
the closing's in `hooks/own-the-call-judge.prompt.txt`,
and `tests/own-the-call/judge-prompts.py` replays them on fixed questions and closings (21 at first, 64 now),
three times each; it scored 51 of 51 twice,
after a first version had failed fact questions for not naming a cost.
Later that day the four bundle cases were added:
three proposals under one go-ahead, each with all four parts,
before the one-decision rule the question passed 3 of 3 and the closing failed only 2 of 3;
after it the question failed 3 of 3 and the closing 8 of 9.
The same day's full run scored 59 of 63;
the misses were a bare `{"ok": true}` on a case that should fail.
Six runs per case put that at 2 of 60 calls on the failing cases,
about 3%, with no passing case blocked (124 of 126 right).
Two changes were measured against it and not taken.
Asking for the reason before the verdict scored 120 of 126,
with 4 false passes and 2 false blocks.
Judging with `sonnet` instead of the default model passed nothing that should fail (0 of 30),
but blocked a fact question whose closing named the likely answer 3 times of 3,
and it would put a larger model's call at every turn end;
the hooks documentation names a `model` field without listing its values.
The ground rule was measured the same way on 2026-11-21.
Before it, the twelve cases that ask with no fitting ground (no line, a ground outside the six, a mislabelled restart, mod copy, file name or folder) passed 24 of 36 calls;
after it all 37 cases scored 111 of 111, three runs each.
The same night the grounds went from six to five: a push to any remote,
a pull request,
a release and a publishing setting joined text as "something that goes out",
and the company organisation's push folded into it.
With the public-repository push pair added the 41 cases scored 121 of 123;
one miss passed a push proposal with no ground line,
so the prompts now say the line is required even when the ground is plain,
and the rerun scored 123 of 123.
Writing those cases showed that the old pass cases asked go-aheads with no ground and offered options with no cost;
the cases were rewritten, and the judge was not loosened to fit them.
On 2026-12-10 the third part stopped asking for a cost and asks what was done about the harm:
a go-ahead that said "the cost is one more check before each push" told the user what they would pay and left the paying to them,
and the user's reply was that a proposal is made because there is a way to make the harm not matter,
so that way is what has to be written.
A harm only declared, an empty one and a bare "none" fail;
how the action is undone, or that it cannot be, is still asked for.
The second part gained a rule the same day:
a count of test runs or passes ("5 of 5", "41 passed") is not evidence,
and a reason that is a test says whether all of it passed and what the test checks.
The closing cases that had passed by naming a cost, and one of the question cases,
were kept with their old wording of the cost as cases that must fail;
every passing go-ahead was given a text that names an action taken.
On the prompts as they were, the 64 cases scored 99 of 128 at two runs each,
and 28 of the 29 misses were 14 of the 15 new failing cases, passed both times;
the fifteenth is the closing that names an action and no undo, which the old closing prompt refused too;
the question with no undo passed, because the old question prompt took the undo as one way among several of naming a cost.
On the new prompts the 64 scored 188 of 192 at three runs each:
125 of 126 calls on failing cases and 63 of 66 on passing ones.
The first wording only named the rule,
and in a separate replay of six runs per case the closing's judge still passed a declared cost 3 or 4 times in 6;
saying what to look for, a harm named, an action already taken and the undo as three separate things,
brought the five closings that declare a cost to 15 of 15 failed in the last run,
and the question that declares one to 2 of 3;
the English closing, once a count in its opening line was taken out, passed 1 time in 6 in a later replay.
The ordered check cost something elsewhere, measured at twelve runs of one case:
a request for the user's hands that names no action failed 12 of 12 before and 9 of 12 after,
and 12 of 12 again once that shape was named among the failures.
Several passing cases turned out to state an opinion ("the old hook is no worse than today") where the rule asks for an action;
those texts were rewritten, and the judge was not loosened to fit them.
A closing that gives a count and describes some other check under the harm can still pass,
because the judge reads that check as the evidence.
The Stop judge was a prompt hook too, and was moved out of one.
A prompt hook's evaluator saw more than the hook input:
in one project's sessions it was refused by the API's safety check at 132 of 2,204 distinct turn endings,
the refusals came in unbroken runs that began and ended at compactions or mid-session,
and the same 10 refused replies sent alone, with the same prompt,
were refused 0 times by haiku or sonnet.
A refusal lets the turn end unjudged,
and a prompt hook cannot narrow what its evaluator is given.
The command hook cuts the closing (the trailing paragraphs that fit in 1,200 characters),
sends only that to `claude -p --model haiku` with no tools and hooks disabled,
and lets the turn end, with a note on stderr, when claude is missing,
fails, times out, is refused or answers without a verdict.
On the 10 refused replies it reached a verdict every time, twice.
The price is time: the prompt hook took a median 2.6 s (p90 5.7 s) over 4,116 turn endings,
and a `claude -p` call takes 7 to 17 s, median about 9 s,
on a machine whose antivirus taxes every process start,
so the timeout is 60 s.

`hooks/verify-reports.py` holds `adversarial-verify`'s line on subagent reports at the two places a claim leaves the session.
As a PreToolUse hook, with one `if` filter per command so that no other shell call starts Python,
it refuses `git push`, `gh pr create`,
`gh pr ready` and `gh issue create` while the transcript holds a completed Agent or Workflow report with no verifier's report after it;
as a Stop hook it sends a turn back once when such a report arrived since the user last spoke.
A verifier is an Agent call whose description starts with "Verify" or names it skeptic,
adversarial, refute, fact-check or cross-check.
Replayed over this machine's 17 sessions that had subagent reports,
the publish gate would have refused 541 of their 1,106 publishing commands,
in 13 sessions: those sessions verified some reports and published after others that nobody checked.

`hooks/wait-stop.py` holds `timed-wait`'s line at the same moment.
A session resumes only on a user message or a notification,
so a turn that ends "waiting for CI" or "I will merge once CI passes" with nothing still running ends the wait too,
and the user is the one who comes back to ask.
The hook reads the closing for a wait on CI, a build, a job, a test,
a deploy, a release or a subagent,
and the transcript for anything still due to report:
a background command, including one its timeout moved there,
a background subagent or one sent a message, a monitor, a workflow,
or a wakeup scheduled this turn.
A notification ends a call unless it says the subagent is still waiting on work of its own,
and a call started more than six hours before the turn is taken as lost with a restarted client.
A wait on the user ("tell me when the key is made") is `grill-me`'s and passes.
Replayed over 6,500 turn endings in this machine's transcripts it blocked 6.
Three were waits on CI that could not run for want of Actions budget,
promised a merge and named nothing that would report;
one ended "next, I wait for the checks to pass",
and the user's next message was "watch the checks until they pass";
two were defensible, a "go" asked for and a merge left to the user.
Earlier versions blocked watchers the transcript did not show as running:
a command moved to the background by its timeout,
a subagent resumed by a message, and tasks a restarted client had lost.

`hooks/check-ssh-task-registration.sh` holds `hyperv-clean-vm`'s line on scheduled tasks over SSH.
It is PreToolUse on Bash and on PowerShell, with no `if` filter,
because the line it refuses often starts with `scp ... &&`,
`&` or a quoted path to `ssh.exe` rather than with `ssh`;
the script leaves at once when the input has no `ssh` in it.
It refuses a command that runs `ssh` in command position and,
from there on,
creates, changes or deletes a task with `schtasks` or a `ScheduledTask` cmdlet,
and lets querying, running and ending a task through.
Its reason gives the scp and the ssh as two separate calls,
the form attack-guard's table holds.
`tests/test_check_ssh_task_registration.py` holds the shapes it refuses and lets through,
and runs the marketplace's own command for each shell.

`plugins/attack-guard/hooks/attack-guard.py` is the `attack-guard` plugin's one hook.
An agent's ssh, port probe or key read looks the same to an endpoint detector as an intruder's,
so a command shaped like a MITRE ATT&CK technique is left to a person at their own terminal.
The shapes are data, in `plugins/attack-guard/hooks/attack-techniques.json`,
so a hook written in another language reads the same table:
a reader finds it under the `installLocation` that `~/.claude/plugins/known_marketplaces.json` records for this marketplace,
which is the clone for a directory marketplace and Claude Code's own copy for a GitHub one.
The table's semantics are in the script's docstring,
and its regexes use no lookaround or backreference so that Rust's and Go's engines compile them.
The technique ids are the ones attack.mitre.org gives today;
ATT&CK has since moved T1562.001 to T1685,
T1562.004 to T1686 and T1070.001 to T1685.005.
Whether a match is refused or asked about belongs to the machine and is never written here:
`ATTACK_GUARD=deny` or `ask` decides,
and otherwise `~/.claude/attack-guard.json` refuses on the host names and remote URLs its globs list,
and asks everywhere else.
A broken guard refuses the call:
Claude Code reads a hook's exit 0 with no output, and any exit other than 0 or 2, as no decision,
so a guard that broke quietly would let everything through.
It starts through `hooks/run-python.sh` with `--refuse-when-broken`,
which takes python3 or python, whichever runs as Python 3,
and refuses with a reason when neither runs, when the script is missing,
or when the script ends with a status other than 0;
the script refuses input it cannot read, a table that did not load and an exception while matching.
Its two commands carry `"onFailure": "block"` and no `|| true`,
so a timeout or a shell that does not start blocks the call as well.
The reason says the guard is broken and that the user takes it out with
`! claude plugin disable attack-guard@shortarrow-skills` and `/reload-plugins`;
the `!` runs it in the user's own shell, which no PreToolUse hook sees.
The cost is that while the plugin's cache lags a marketplace update and lacks the script,
every Bash and PowerShell call is refused, until `claude plugin update` catches it up.
`tests/test_attack_guard_failure_modes.py` breaks the plugin each of these ways.
It writes its verdict to stdout as UTF-8 bytes rather than with `print`,
because a Windows console set to a code page such as cp1252 cannot encode the Japanese reason,
and the hook then raised and gave no verdict;
the windows-latest runner showed it, where a machine set to UTF-8 did not.
Two tools measure a change before it is committed.
`tools/attack-guard-replay.py` replays the matcher over the Bash and PowerShell calls recorded on the machine,
counts each id and verdict, and with `--against` a copy of the hooks folder from before the change,
lists the ids each call gains or loses, with paths and hosts masked and no project names.
`tools/bench-hook-startup.py` times one call the way Claude Code starts the hook,
since that cost comes before every Bash and PowerShell call.
One fixed line, `echo attack-guard-canary`, is always refused,
so a machine can see the hook is live without running anything a detector would flag.
It is a plugin of its own so that a machine can keep it on whatever happens to the others,
and it lives in a folder of its own, `plugins/attack-guard/`, because it offers no skill:
a `skills` list adds to the scan of the plugin's own `skills/` folder,
and only a plugin rooted at the marketplace root that lists specific skills loads just those (code.claude.com/docs/en/plugins-reference),
so at the root an empty list loaded every skill in the repository under its name.
A plugin installed from git is copied folder by folder and finds nothing above its root,
so the folder carries its own copy of `hooks/run-python.sh`,
which `tests/test_run_python.py` keeps identical;
`tests/test_plugin_skills.py` counts the skills each plugin offers.
and so that installing the catalogue does not start asking about every `ssh`.
`check-ssh-task-registration.sh` stays:
it refuses a task registered on the ssh line on every machine,
where this hook may only ask.
The same table holds the agreed form for ssh and scp,
which is not ATT&CK's and so carries ids of its own and a fix the reason gives apart from the ATT&CK list:
what is to run goes into a script,
scp sends it on a line of its own,
and ssh runs it on one line.
`ssh-scp-same-line` is a line with both,
`ssh-chain` a line with either where something other than a result follows the first command,
on the same line, on the next line of the same call, or inside the command ssh hands the remote shell.
What may follow is the rule's `then_only` list in the table
(`echo $?`, `Write-Output $LASTEXITCODE`, a filter that shows part of the output: grep, rg, head, tail and the like,
and one that only shapes it: sort, wc, cut, tr, jq, column, `Out-String`, `Format-Table`, `Measure-Object`, `ConvertFrom-Json`),
so the list changes without touching the script.
uniq is left out because it writes to a second file argument,
and the rule's `then_only_refused_arguments` refuses sort's `-o`, which writes a file,
per command so that grep's `-o` stays a shown result.
A braced variable such as `${HOME}` or `${env:TEMP}` stays inside its word,
so it neither splits a command nor hides the ssh after it.
Both ids are refused on every machine,
and the reason hands the fix back to the agent to rewrite the line.
A line in the agreed form, whose only id is T1021.004,
passes with no verdict on a machine that asks,
so ssh and scp at the head of a line no longer ask by themselves there.
Where the globs in `~/.claude/attack-guard.json` refuse, the same line is asked about,
because it still sends a key, runs a command on the other machine or reads a file there,
and a machine is set to refuse so that nothing of that kind runs without the user seeing it.
Any other id on the line still decides first:
a claude path, a tunnel (T1572), a key read (T1552.004) and the rest.
The table's `pass_when_only` lists the ids that pass alone,
and `ATTACK_GUARD=deny` refuses them as well.
A line passes only when nothing else on it runs:
a `$( )` or backtick inside double quotes is read as a command,
a shown result that writes a file with `>` is no longer only shown,
and `rg --pre`, which starts a program, is refused by the rule's `then_only_refused_arguments`.
`ssh-local-command` refuses the ssh and scp options that start a program on this machine
(`ProxyCommand`, `LocalCommand`, `KnownHostsCommand`, scp's `-S`), pointing to `-J` for a jump host,
and `ssh-stdin` refuses steps fed to ssh with `<`, `<<` or `<<<`,
both on every machine with their fix.
A config file named with `-F`, which can carry the same options, is not read.
Each line rule names `any_command` or `line`,
so a reader that skips the keys version 2 added matches every ssh or scp line rather than every line.

The table also holds `claude-path`:
a script, program or key in a folder whose name contains `claude`
(Claude Code's scratchpad under `%TEMP%\claude`, or `~/.claude`)
is not run from there or used with ssh or scp,
because an endpoint detector flags a throwaway script started from a temporary folder.
It is refused on every machine, whatever the setting,
and its reason comes before the ATT&CK list:
allowing an ATT&CK ask would otherwise run the line with the claude path as it is.
The reason names the path it found
and says to retype the line with a folder whose name lacks `claude`,
and, for a script, to generalise it into the repository's `tools/`, or into dotfiles or skills;
the agent reads that and rewrites the line itself,
and `tests/test_attack_guard.py` holds the text fixed.
Running here matches:
the command itself, the script an interpreter is given,
what `.` or `source` reads, a file fed on stdin,
and a relative script, `./program` or sourced file after a `cd` into such a folder.
For ssh and scp every argument counts,
the key, the files sent or received, and a path on the other machine,
in the command ssh hands it or on scp's remote side,
as is a `$( )` or backtick on the same line that reads such a path.
Reading, writing and listing those folders here,
a value a variable only stores
and a file a `>` redirect writes all pass,
since an agent reads its own settings and memory all day.
Replayed over the Bash and PowerShell calls recorded on one development machine,
a match of such a path anywhere in the command text took about five times as many calls as this rule,
nearly all of them reads.
The line's own variables are put in before matching,
so `S=<scratchpad>; python $S/x.py` matches.
The rule's lists (`interpreters`, `senders`, `sourcers` and the rest) are in the table,
and its `line` key keeps a reader that skips the keys version 3 added to lines that name such a folder.

The table also holds `one-liner`:
a line that puts four kinds of structure together is refused on every machine,
and its reason hands it back to be written as a script in the repository's `tools/` or another folder whose path lacks `claude`,
then run with one line.
The kinds are commands joined with `;`, `&&`, `||` or a newline (a join after `cd` does not count),
a pipe, a heredoc, code handed to an interpreter inline (`python -c`, `node -e`, `bash -c`, `pwsh -Command`, `cmd /c`)
and a loop (`for`, `while`, `foreach`, `ForEach-Object`).
Kinds are counted rather than length or the number of each,
so a single command with one long argument, such as a prompt or a pull request body, passes however long it is,
and so does the usual way of writing a script, a heredoc into a file followed by the line that runs it.
The cutoff of four was set from the Bash and PowerShell calls recorded on one development machine, 64,095 of them read in session order on 2026-12-25.
Of those, 218 came back refused by a hook, the auto-mode classifier or a hook timeout, or failed on an unclosed quote, and were retyped as the next call.
No count of structure separated those from the rest:
at every count the share refused stayed between 0.3 and 1.1 percent.
Four kinds came nearest, at about three times the base rate,
and it refuses 1.8 percent of the recorded calls (865 of 46,425 in `tools/attack-guard-replay.py`) to catch 5 percent of the refused ones;
three kinds would refuse 21 percent.
The rule's lists (`kinds`, `joins_after_ignored`, `inline_flags`, `loops`) and the cutoff are in the table,
and its `line` key, which needs a `;`, `&`, `|` or newline, keeps a reader that skips the key version 4 added to lines that could hold four kinds.

Every script hook command runs in bash and ends in `|| true`, except attack-guard's, which blocks when it fails.
A Python hook starts through `hooks/run-python.sh`,
which takes python3 or python, whichever runs as Python 3:
a Linux machine may have python3 alone,
and on Windows a python3 on PATH may be the Store stub that only prints a message.
The shell hooks ask it with `--which` before they parse their input.
With neither, a hook gives no verdict,
as it does when its script is missing;
only attack-guard refuses instead.
A marketplace update makes the client read the new hook commands while the installed plugin may still be the old commit,
whose cache lacks the script they name;
Python then exits 2 on the missing file,
and exit 2 from a hook blocks the call.
Once that blocked Bash in fresh sessions until `claude plugin update` caught the cache up.
The scripts report a verdict as JSON on exit 0,
so `|| true` loses nothing;
`tests/test_hook_commands.py` runs every hook against an empty plugin root and refuses exit 2.
A hook that runs past its timeout gives no verdict either,
so a gate passes the call;
the patterns that read a command line are written so that no input can make them backtrack exponentially,
and the tests time them on repeated options.

## Commit messages

A commit message is a subject line, a blank line and a body.
The subject is `type(scope): summary`, where the type is `feat`, `fix`,
`refactor`, `docs`, `test`, `style` or `chore`,
the scope names the skill, hook or document changed,
and the summary says what the commit changes in one clause.
The body says why, in one or two sentences;
a decision recorded elsewhere is named there by its title,
not argued again.
A structural change and a behavioural change go in separate commits.

## Sources

A skill that names a public standard (ISTQB, an RFC, SemVer, a style guide, a regulator's guidance) carries a `## Sources` block naming the version,
the section and the date it was read.
The portability check requires the block, and a date in it,
wherever such a name appears.
Skills that rest on practice rather than a standard say so and cite nothing;
dressing them in a standard's name is refused.

## Checks

Run before every commit:

```powershell
pwsh -File tests/check-portability.ps1
python tests/skill-doctor.py --strict
python -m pytest tests
```

The first checks the host rows and their string invariants,
the Sources blocks, and the README headings an installer looks for.
Failures print one per line and the run exits 1.

The second is this repository's answer to the health report Claude Code does not have.
Claude Code's own `/skill-doctor` reports usage and context cost,
and `claude plugin validate` checks manifests;
the latter has passed a SKILL.md whose description the runtime cannot parse and one 2,600 characters long,
and a marketplace entry whose hooks were given as a file path,
a form the runtime silently ignores.
`tests/skill-doctor.py` reads each skill the way the runtime does and prints one row per skill:
the frontmatter parses as YAML with a matching name and a non-empty description (a plain scalar containing ": " is not YAML, and the runtime then loads no description at all, which `claude plugin details` shows as `< 20` always-on tokens);
the description is under 1,000 characters (warning),
1,024 (error: Copilot CLI drops the skill) and 1,536 (error: Claude Code truncates);
every `references/*.md` is named in the body and every named path exists;
a skill with `references/japanese.md` has a Language layers section;
and the files follow the one-sentence-per-line rule.
Then the marketplace: every skill in exactly one plugin,
every listed path present,
hooks in the inline object form with every script they run present,
and the characters each plugin adds to the skill listing,
which `/context` measures after the budget is applied.
With `--host` it also asks this machine's Claude Code what it loaded:
the installed cache is at HEAD,
and no skill loaded at `< 20` always-on tokens.
It exits 1 on an error, and with `--strict` on a warning;
`--json` prints the same report as one object.
It takes any skills directory as its argument,
so it also serves for a catalogue that is not this one.

The third runs the tests of the hooks and scripts.
Most of them are pytest functions,
so a file run with `python` alone runs none of them and exits 0.

The tests of the stylelint configuration under `interface-design` run stylelint from `package.json`'s development tools;
run `npm ci` once per clone and again after `package-lock.json` changes,
or `tests/test_css_policy.py` fails asking for it.
The layout check needs Node 22 or later and Chrome,
and its tests are skipped without them.

`.github/workflows/tests.yml` runs the third on ubuntu-latest and windows-latest
for every pull request and every push to main,
after `npm ci` for stylelint,
so a test that passes only on the machine it was written on shows before the merge.
The hooks run on both systems, through Git Bash on Windows,
and a test that needs a tool is given it on the PATH it builds rather than borrowing the runner's.
The token can only read the repository,
the checkout keeps no credentials,
and each action is pinned to a commit with its release tag beside it,
so an action's tag moving to new code does not change what runs here.
A test that only one system can run, such as one whose stand-in program is a Windows batch file,
is skipped on the other with the reason.

Enable this repository's git hooks once per clone:

```bash
git config core.hooksPath .githooks
```

`.githooks/pre-commit` runs the doctor with `--strict`.
`.githooks/pre-push` runs the hook `guard-private-names` installs elsewhere,
from its place in this tree;
that skill says what it refuses and what a refusal asks of you.

## Firing tests

A skill's description is its implementation,
and `tests/<skill>/ firing-tests.md` is its test:
three scenarios that must make the skill fire and two that must not,
each a prompt run in a fresh headless session inside a copy of the skill's fixture.

```bash
tests/run-firing-tests.sh <skill> [out-dir] [scenario-regex]
MAX_TURNS=10 tests/run-firing-tests.sh <skill>
```

Each session costs a full context of installed skills,
on the order of a dollar, so run a scenario, not the suite,
while iterating.
Six turns shows whether the skill fired;
a scenario whose expectation is a finished edit needs `MAX_TURNS` raised,
because a session that writes the failing test first spends its budget there.

Two rules from experience, both in `docs/design-intent.md`:

- The negative scenarios stand clear of the trigger.
  A "should not fire" prompt aimed at a file that also carries a real instance of the trigger asks the skill to stay silent about a defect in front of it,
  and a session that does the edit and then names that defect as out of scope has behaved correctly.
  Move the scenario, not the description.
- Record every run under `## Recorded runs`, the failed ones included,
  with what the transcript showed and what changed because of it.

`PLUGIN_DIR=<dir>` loads a candidate plugin beside the installed ones,
so a new skill is measured against the session without it before anything is pushed.
The directory holds `.claude-plugin/plugin.json` and `skills/<skill>/`.

Measure the session without the skill first.
Three candidates were dropped because the session already behaved that way without them.
One was a plain-language rule, to reorder rather than reword;
it is recorded in `tests/plain-language/firing-tests.md`.
The other was `take-stock`, a ledger of done, running,
unverified and owed items written when work goes quiet.
Without it, the closing after two tasks carried the half-finished benchmark and the owner's TODO in 2 of 3 runs.
With it, the skill fired when the user asked where things stood,
but in 0 of 3 runs at the end of the turn,
the moment it was written for.
A description is matched when a task starts.
The end of a turn is the Stop hook's moment, not a description's.
The third was a `timed-wait` section on several waits at once,
which kept one list of in-flight items and carried it in each report;
with two background commands,
the report when the first returned named the second as still running with its expected end in 3 of 3 runs both with and without it.
