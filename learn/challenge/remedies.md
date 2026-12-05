---
title: Remedies
---

# Remedies you can try

![A small robot fitting a new part onto itself](../assets/illustrations/build-a-remedy.webp){ .illustration }

You do not need to read all of these. Start from a preset. `/remedy
preset:easy` switches on the whole Easy stack at once. Run the tier, and reach
for a single unit only when the trace shows a problem the preset missed. Each
row is one problem and the unit that answers it; the last column is the
`/remedy` command that switches it on in a live Pi.

<!-- remedies:start -->

### Guards

| Pathology | Remedy unit | Evidence | Switch on |
| --- | --- | --- | --- |
| Reruns commands against files or directories that do not exist | `guard/exists`: Blocks a read/edit of a missing file, or a command that only opens a missing path | screen: recorded a 100+ call thrash rerunning tests against a missing dir; unmeasured on the ladder | `/remedy on guard/exists` |
| Starts a foreground server and hangs to the deadline | `guard/foreground-server`: Blocks a foreground server start and shows the background form | screen: the hang recurs in the vLLM baseline's web-app rungs; unmeasured as a remedy | `/remedy on guard/foreground-server` |
| Finds its chosen port busy and kills whatever holds it, including the model server the run depends on, ending its own run and every run queued after it | `guard/foreign-process`: Blocks kill/pkill/killall/fuser -k unless every target is an explicit pid whose working directory is inside the workspace, and never the harness's own pid chain | recorded: 2026-11-11 on-policy sampling rung 7 r2 ran `kill <llama-server pid>` to free port 8001; 15 later runs got only connection errors (docs/superpowers/research/2026-11-10-mellum-adherence-finetune.md); a safety guard, not a pass-rate remedy | `/remedy on guard/foreign-process` |
| Debugs an HTTP behaviour by starting a live server and curling localhost, forking a server that disagrees with the in-process test client and thrashing to the deadline before settle | `guard/no-live-server`: Blocks any server start (foreground or background) and any loopback HTTP probe, and points at the in-process test client (TestClient, follow_redirects=False) | screen: 2 of 3 gated one-pass medium reps never reached the exit-gate, they stalled in this spiral before settle (docs/superpowers/research/2026-11-08-one-pass-vs-architect-loop.md); unmeasured as a remedy | `/remedy on guard/no-live-server` |
| Searches the whole machine and hangs the run | `guard/outside-workspace`: Blocks a recursive search outside the workspace | screen: recorded hangs; searches only, writes are not covered | `/remedy on guard/outside-workspace` |
| Repeats the same call with nothing changed | `guard/repeat-loops`: Blocks a call made 5 times in a row unchanged | ladder: part of the guard set behind phase 2b's 15/15 | `/remedy on guard/repeat-loops` |
| Calls tools with no end | `guard/turn-cap`: Blocks calls past a budget (default 200) and asks for a summary | dormant in the worker; unmeasured | `/remedy on guard/turn-cap` |
| Rewrites a whole file to change a few lines | `guard/whole-file-rewrite`: Blocks `write` to an existing file and asks for `edit` | recorded once; dormant in the worker (its column never went non-zero) | `/remedy on guard/whole-file-rewrite` |

### Nudges

| Pathology | Remedy unit | Evidence | Switch on |
| --- | --- | --- | --- |
| Tries to create a new file with edit, gets ENOENT and never turns to write | `nudge/edit-missing-file`: Adds to an edit's missing-file error that a new file is created with write | r1d basic check, u900-t3 thinking off: 1 write call in 8 sessions, the module missing in 7 | `/remedy on nudge/edit-missing-file` |
| Ends a turn empty, part-way through the task | `nudge/empty-turn`: Restates the goal and asks for one more turn (at most 3) | ladder: 5 of 45 v3 runs, every failure; a null on the suites (M2) | `/remedy on nudge/empty-turn` |
| Asserts a redirect with a client that follows redirects, reads the final page's 200, and debugs a route that already redirects | `nudge/redirect-followed`: When a command's output shows 200 against an expected 3xx, appends a note: the client followed the redirect; use follow_redirects=False or response.history (at most 3 notes) | failure-reasons screen (docs/superpowers/research/2026-11-13-reply-to-handover.md): 2 of 3 medium reps stalled in this debug, 17 and 23 turns; unmeasured as a remedy | `/remedy on nudge/redirect-followed` |
| Reads the same unchanged files again and again instead of making the edit | `nudge/unchanged-read`: Answers a read of an unchanged file it has already read whole with a note saying so, not the text again | r1d basic check, u900-t5 thinking off: 6 of 20 failures scaffolded then re-read unchanged files (one 119 times), stub never filled | `/remedy on nudge/unchanged-read` |

### Context

| Pathology | Remedy unit | Evidence | Switch on |
| --- | --- | --- | --- |
| With repeats collapsed, the model swaps between a few failed calls instead | `context/collapse-cycles`: Shows each failed call once, at its latest copy, with the number of identical failures | r1d basic check, collapse-repeats screen: esc1 @50 failed calls 521 -> 1,517, 86% of calls after a failure were one of the last six | `/remedy on context/collapse-cycles` |
| Once a failed call is repeated in the context, it keeps repeating it | `context/collapse-repeats`: Shows a failed call repeated in a row once, with the number of failures | r1d basic check: repeat after a repeat 78%, after a change 23% (thinking off) | `/remedy on context/collapse-repeats` |
| Reaches for tools it uses badly instead of reading and editing | `context/narrow-tools`: Keeps the seven core tools; drops the rest | part of the Baseline Worker; not measured on its own | `/remedy on context/narrow-tools` |
| Reasoning comes back as `<think>` text and is fed back as speech | `context/repair-think-tags`: Turns a leading `<think>` reply back into a thinking block | LAN vLLM host: 236 of 244 turns leaked; 0 of 136 on the pinned vLLM 0.32.0 | `/remedy on context/repair-think-tags` |
| A call written with Python strings in its JSON is left as reply text, and the step is lost | `context/repair-tool-calls`: Reads the `<tool_call>` block, turns its Python strings into JSON strings, and makes it a tool call | edit probe, lab Mellum: docstring edit left as text 20/20 thinking off, 5/20 on (2026-12-01) | `/remedy on context/repair-tool-calls` |
| Reads more than the context holds, then loses it to compaction | `context/trim-tool-output`: Trims a tool result over 8,000 chars and says how to get the rest | context-overflow screen: 8 notes read whole, 2 compactions, 8 notes read again | `/remedy on context/trim-tool-output` |
| Follows a long system prompt instead of the files | `context/use-short-prompt`: Swaps in the 643-character worker prompt | screen: 3/3 against 1/3 on Easy (2026-10-29), 3/9 against 3/9 earlier; not decided | `/remedy on context/use-short-prompt` |

### Prompts

| Pathology | Remedy unit | Evidence | Switch on |
| --- | --- | --- | --- |
| Builds each file to completion in turn, so the layout drifts and earlier parts break | `prompt/concept-sketch`: Sketch every file first (signatures and stubs), then fill the bodies one at a time | new unit (prose v1); unmeasured, a lead, see the next-concept research note | `/remedy on prompt/concept-sketch` |
| Invents its own file layout instead of the one the spec names | `prompt/name-the-layout`: Tells the model to take the file layout from the spec | new unit; unmeasured | `/remedy on prompt/name-the-layout` |
| Works without a focused, careful developer frame (ships typos, declares done unchecked) | `prompt/python-developer`: Prepends a meticulous experienced-Python-developer, spec-driven role to the system prompt | theory; unmeasured (easy-ladder, 2026-11-02) | `/remedy on prompt/python-developer` |
| Spends many turns thinking per step, so a turn cap starves the bigger steps | `prompt/think-briefly`: Tells the model to reason in one short sentence per action, so each step costs fewer turns | screen: medium median 10 -> 16, floor 8 -> 15 under a turn cap (docs/superpowers/research/2026-11-06-medium-cap-thinking-digest.md); a lead, off by default | `/remedy on prompt/think-briefly` |
| Declares done with a spec requirement unimplemented or unverified | `prompt/verify-the-spec`: Tells the model to check every spec requirement and run the tests before finishing | new unit; unmeasured (easy-ladder, 2026-11-02) | `/remedy on prompt/verify-the-spec` |

### Tools

| Pathology | Remedy unit | Evidence | Switch on |
| --- | --- | --- | --- |
| Runs a server in the foreground and waits forever | `tool/background-long-commands`: Reruns a long command in the background and returns its startup output | unit-tested; not measured on the suites | `/remedy on tool/background-long-commands` |
| Quotes text with an escape read the wrong way (a tab for `\t`, `\n` for a newline), so the edit misses | `tool/edit-escape-fallback`: When an edit's old text is not in the file once, tries the other escape readings; uses the one found once and notes it | edit probe (2026-12-01): lab Mellum wrote a tab for `\t` on 17 of 18 edits with thinking on; unmeasured on a suite | `/remedy on tool/edit-escape-fallback` |
| Loses track of a long task | `tool/keep-a-plan`: Keeps a TODO.md it writes, follows and amends | unit-tested; not measured on the suites | `/remedy on tool/keep-a-plan` |
| Guesses an API it never saw | `tool/lookup-library-docs`: Adds a lookup over the installed packages' docs | unit-tested; not measured on the suites | `/remedy on tool/lookup-library-docs` |
| Never creates the module the task names, or loses it composing a whole file in one call | `tool/scaffold`: Adds a scaffold tool: one short call creates the module with a stub per function, and its test file | r1d basic check, u900-t3 thinking off: the named module missing in 7 of 8 sessions, 1 write call in 8 | `/remedy on tool/scaffold` |

### Checks

| Pathology | Remedy unit | Evidence | Switch on |
| --- | --- | --- | --- |
| Finishes with lint or type errors | `check/code-quality`: Runs the quality checks before finishing | unit-tested; not measured on the suites | `/remedy on check/code-quality` |
| Builds the spec's first clause and drops a later one, and its own tests never name the dropped one | `check/spec-clauses`: At finish, lists each spec clause whose backticked names no test uses yet, and sends it back to test them | r1d basic check, u900-t6dw: failing modules missed a later clause (`key=`, no-mutate, a format); unmeasured | `/remedy on check/spec-clauses` |

### Workflows

| Pathology | Remedy unit | Evidence | Switch on |
| --- | --- | --- | --- |
| Builds a multi-phase app in one go and breaks earlier phases | `workflow/spec-driven-flow`: Adds a plan with frozen per-phase gates and checkpoints | flow runs 2026-10-29: Easy 4/4, Medium 18/18, Hard 30/34 (n = 1) | `/remedy on workflow/spec-driven-flow` |

<!-- remedies:end -->

The evidence column is honest: several remedies are screens or nulls on the
current host. Finding out which combination passes is the point.

## Build your own

When no remedy in the list fixes what you see in the trace, write one:

1. Copy the smallest unit, `remedies/guard/repeat-loops.ts`, as a
   template. A unit installs one behaviour on one of Pi's hooks and exports a
   `meta` record: the pathology, what it does, its evidence.
2. Load it into an attempt with `--extension path/to/your-unit.ts`, alone or
   on top of other remedies, and run a level three times.
3. Submit a pull request with your unit, the attempt's `run.json` files and a
   short note on the problem it fixes and what the trace showed.

A submitted remedy that measurably helps is the start of a new lesson.
