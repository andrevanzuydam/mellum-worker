# Adding tool calling to a 1.5B model through new tokens

Running record of the work in the [plan](../plans/2026-11-28-r1d-tool-tokens.md). Updated at each step.

## What is measured

- DeepSeek-R1-Distill-Qwen-1.5B has no tool calling. Its chat template writes DeepSeek's tool markers
  (`<｜tool▁calls▁begin｜>` and eight more), but its tokenizer has none of them: each marker splits into about
  11 ordinary tokens (checked with its own `tokenizer.json`, and with llama.cpp's `/tokenize` on the
  original GGUF).
- Its embedding table and its language-model head are separate (`tie_word_embeddings: false`), both
  151,936 x 1,536, while the tokenizer uses IDs up to 151,664: 271 rows are spare.
- `learn/finetune/r1d/add_tokens.py` adds the nine markers as special tokens at IDs 151665-151673, sets each
  new embedding and head row to the mean of the rows of its old pieces, and leaves every other row as it was.
  Proven by 14 tests (`learn/finetune/r1d/tests/`) and by llama.cpp reading each marker as one token in the
  converted GGUF, with every old special token at its old ID.
- `learn/finetune/r1d/deepseek_tools.jinja` is the chat template: llama.cpp's DeepSeek R1 tool template with
  three fixes (a turn with text keeps its calls; string arguments are not JSON-encoded twice; each run of tool
  results opens its own block). All four template tests fail on the stock template and pass on ours.

## A bug the tests caught

The first build looked right in the plain tokenizer but broke in the GGUF: end-of-sentence landed on a tool
marker, and `<think>` and the other specials moved. The original `tokenizer_config.json` has no
`added_tokens_decoder`; the surgery created one holding only the nine new tokens. With `config.json` present,
transformers loads its Qwen2 tokenizer, which rebuilds the special tokens from that section when it exists, so
a partial list re-laid all of them; the GGUF converter reads the vocabulary through transformers and copied
the result. The fix lists every added token in that section. The test that now guards it loads the tokenizer
from a folder holding the real `config.json`; it was shown red with the old code (151653 where 151643 was
expected) before the fix.

## What is conjecture

- That starting each new row at the mean of its old pieces trains faster than a random start. Untested.
- That LoRA plus the nine new rows, with every old row frozen, can teach the format from a few thousand
  examples drawn from Mellum's and Tsunami's passing runs, and leave plain answers unchanged.
- That n-gram speculative decoding (`--spec-type ngram-mod`) speeds up agent turns noticeably, because edits
  and tool arguments repeat text already in the context. llama.cpp checks every draft token, so outputs
  should not change; to be confirmed side by side.

## Next

1. Build the supervised set in the DeepSeek tool format, committed with a SOURCE.md.
2. Train LoRA plus the new rows; record a MANIFEST.
3. Measure before and after: marker emission where a call belongs, parsed tool calls from llama-server, the
   Easy screen, and plain prompts.
4. Measure n-gram speculation speed and output match: the baseline.
5. Train our own draft head on the trained 1.5B and test it against n-gram on the same agent turns.

## Log

- 2026-12-01: `tool/edit-escape-fallback` (opt-in), built test-first. It replays well where the miss is only an
  escape and barely at all on real sessions. Tsunami probe edits, thinking off, 75 captured: string escapes 10 of 20
  found before, 15 after; regex 17 to 18; blank lines 15 of 15 and docstring 20 of 20 unchanged; all 6 changed
  files parse. A first version also applied 5 string edits whose new text dropped a closing quote (the file stopped
  parsing), so the unit now steps back when the new text changes either quote count's parity. Teacher-v2 traces:
  of 177 edits with an old text not found once (against the file as last read), it fixed 1. Lab Mellum was not
  reachable for its own replay. The lab misses in sessions are mostly the file misremembered, which no escape
  reading fixes.
- 2026-12-01: at the user's call, `tool/edit-escape-fallback` moved into `baseline-worker` (and so every tier),
  right after `context/repair-tool-calls`. Unmeasured on a suite; it acts only when an edit's old text is not in
  the file once and exactly one other escape reading is.
- 2026-12-01: Easy on lab Mellum with the new base (repair-tool-calls and edit-escape-fallback in `preset:easy`),
  repeat 3, thinking on, through the public gateway `models.andrevanzuydam.com/mellum/v1` (same vLLM as before;
  the gateway only clamps the output budget). 3/3 passed: 23, 15 and 184 requests (2, 1 and 58 tool errors);
  the morning's run without the fallback was 26, 76 and 71. Neither unit fired: 0 repaired calls, 0 fallback
  notes. The long rep had 22 edits whose old text was not found (the file misremembered, no escape reading
  matched) and 10 edits the server parsed but whose arguments were not valid JSON: a quote inside a string
  written without its backslash (`print(\\"Type of app:", type(app))`). That is the escape break again, in a
  form neither unit covers. n=3 is a screen: the request spread is too wide to read anything into the totals.
- 2026-12-01: u900-esc checkpoint probes (quote probe, 20 a task, thinking off; u900-t3 final: 20/15/0/19).
  Update 100: 15/16/3/15. Update 200: 20/17/3/20. Update 300: 20/5/7/20. A rerun of the empty-string task on
  checkpoint 300 gave 11/20; all 9 failures end `return s.strip() == \"\"\"`, three quotes where two are needed.
  Theory: the `\"\"\"` token is one backslash away from an empty string closed by the JSON quote, so learning it
  for docstrings pulls `""` towards it. Data check on the 2,548 trained rows: every call's JSON parses, the escape
  tokenizer round-trips 289 of 289 sampled calls exactly with the triple-token count matching, and 3 `.py` writes
  don't parse (all in the sft-v2 sample, none of them a `""` written as `"""`). The data doesn't teach the
  mistake; across the four sets empty strings (364 calls) and triple quotes (320) appear about equally.
- 2026-12-01: why Tsunami's regex edits end with no call (thinking on). Eight fresh tries, full replies kept: 5 hit
  the probe's 6,000-token cap inside the reasoning with no call, 1 hit the cap with a call cut short, and 2 made the
  call (2,471 and 3,671 tokens; a third call at 5,122). The reasoning is spent counting backslashes: how to write
  `r"^\d+\.\d+$"` inside a JSON string, drafts of `\\d` against `\d`, and lines like "I'm really not sure" before
  the budget runs out. So the regex no-calls are the escape problem showing up as a thinking runaway, not a parser
  fault. Pi's profile allows 16,384 output tokens, so in a session some of these would finish, at a cost of several
  thousand tokens for a one-line edit. Theory: whole escape tokens would remove the counting it gets lost in.
- 2026-12-01: the same on Tsunami (tuned Mellum, Q4_K_M, llama.cpp :8001, sampling 1.0/0.95/20). Not a clean
  comparison with the lab Mellum: different server, parser and quantisation. Edit probe, found of 20, thinking off
  then on: plain 20, 20; docstring 20 (15 parse after the edit), 19; regex 17, 2 (15 no call, 1 bad JSON); string
  escapes 8, 3 (12 and 11 wrote a tab for `\t`; 6 no call with thinking on); blank lines 12 (8 no call), 19. No
  call came back as `<tool_call>` text, so `context/repair-tool-calls` had nothing to do; the 15 regex no-calls
  were not read. Easy, `preset:easy`, repeat 3, thinking on: 3/3 passed, 19, 30 and 22 requests, 1, 2 and 0 tool
  errors, 65 to 141 s (the lab Mellum's three: 26 to 76 requests, 4 to 24 tool errors). The repair fired 0 times.
  The tab-for-`\t` error is the one escape mistake both models make on every server.
- 2026-12-01: Easy with the new base (`runs/2026-12-01-easy-repair`, screen). Mellum on the lab, `preset:easy`
  (which now loads `context/repair-tool-calls`), thinking on, repeat 3: 3/3 passed, 26, 76 and 71 requests, 4, 24
  and 14 tool errors, 127 to 177 s. The repair loaded and fired 0 times: no call came back as text, so these passes
  don't credit it. u900-t3 on llama.cpp, the t2 Easy remedies, repeat 1 each mode: thinking on 0/1 (94 requests, 39
  tool errors), off 0/1 (44 requests, 7 tool errors), each 4 checks missing, both stopping by 184 s. The repair can't
  act on the 1.5B: its calls use DeepSeek's markers, not `<tool_call>` text.
- 2026-12-05: the edit-or-read choice. A stub-fill probe (`out/fill_probe.py`, local) samples the served model 8
  times at each of the 14 held-out steps where the teacher filled a scaffold stub, from the teacher's exact
  context (temperature 0.6, top_p 0.95), and counts an edit that targets the stub, drops the NotImplementedError
  and parses. u900-t5: thinking off 3/112 (read 102), on 13/112; on 20 fill steps it trained on, off 4/80. The
  teacher data does have the step (all 64 scaffold sessions fill within 4 to 14 turns), so the student is not
  learning it. Theory: the per-example mean loss gives the tool-name token about 1/25 of a short read step but
  about 1/300 of a fill step. `train_sft.py --decision-weight` (d67df829, test-first) adds the mean cross-entropy
  of every token after the tool separator. u900-t6dw: t5 final plus 150 updates on 600 rows of `data_create_b2`,
  weight 1.0, val loss 0.530. Fills at checkpoints 50/100/final: off 23/41/45 of 112, on 2/24/1. Thinking off
  moved a lot, thinking on did not and swings between checkpoints. The round is also an extra epoch, so the
  control (u900-t6ct, the same round with no weight) runs next; until it is in, the weight's share is a theory.
- 2026-12-05: the control, u900-t6ct (the t6dw round with no weight, val loss 0.544). Fills at 50/100/final: off
  0/9/2 of 112 (read 111/100/65), on 7/23/10. So with thinking off the weight did the work: 45 against 2 on the
  same data and updates. With thinking on the weight did not help (t6dw 2/24/1 against the control's 7/23/10).
  Next: the basic check on u900-t6dw-final, the bc-t5 remedies, repeat 3 (`out/bc-t6dw.sh`, local).
- 2026-12-05: basic check on u900-t6dw-final (`runs/2026-12-05-basic-check-t6dw`), the bc-t5 remedies, repeat 3.
  Passed: thinking off 4/24 (t5 4/24), on 3/24 (t5 2/24); no task passed all 3. Where thinking off broke: no
  module 0 (t5 8), stub left 7 (6), crashes 4 (2), logic wrong 8 (3), quality 1 (1). So the probe gain is real in
  the sessions (every session wrote its module, reads fell from 2,242 to 118), but it moved failures from
  stalling to wrong code, not to passes. The loop moved too: 3,276 bash calls, most of them the same one-line
  `python -c` repeated (one 273 times), and the 7 stub-left sessions ran 90 to 470 bash calls with 1 to 3 edits.
  Thinking on: no module 8 (t5 0), logic wrong 9, crashes 4. The weight fixes the decision it targets; the
  next limits are code correctness and the repeated-call loop, which the earlier escape-token work also hit.
- 2026-12-05: `check/spec-clauses` screen (7919e85b) on u900-t6dw-final, the bc-t6dw remedies plus the unit, repeat
  3 (`runs/2026-12-05-basic-check-spec-clauses`). Sorting it found a harness bug: complexipy 8 changed `--exclude`
  from a folder name to a glob, and the harness installed it unpinned, so the quality check graded `tests/` and
  `grader_tests/` and failed a clean module whenever the model's own test file did not parse. Fixed test-first
  (11d2f5e2: pinned 9.0.0, `tests/**` globs). Re-graded with the fix, passes of 24 (recorded in brackets): t4 on 4
  (3), off 2 (2); t5 on 3 (2), off 5 (4); t6dw on 3 (3), off 5 (4); with the unit on 6 (4), off 5 (1). With
  thinking on, clamp passed 3 of 3, the first task to pass every repeat on this check. The unit sent the student
  back in 16 sessions with thinking off (36 sends) and 18 with it on; with thinking off every reply was bash and no
  session then touched a test file, with thinking on 17 replies were text, 19 bash, and 2 sessions wrote a test.
  So the student does not act on the message, and the on gain (3 to 6 of 24) is a lead at this n that the sends
  cannot explain as clause tests. The step the message asks for is what `data_clauses_b1` teaches.
- 2026-12-05: code correctness. The t6dw basic-check modules that fail on logic mostly drop the spec's second
  clause, not the core algorithm: `unique` has no `key=` (5 sessions), `median` sorts the caller's list, `initials`
  gets the format wrong, and 1 or 2 of the 3 grader tests usually pass. A direct-write probe (`out/write_probe.py`,
  local; each module asked for in one reply, no tools, 8 a task, graded by the hidden grader, checked green on a
  correct module and red on a broken one first): base distill thinking on 31/64, off 14/64. Its misses are the
  same kind: the wrong function name (`chunks` for `chunk`), a generator for a list, the module wrapped in a
  `def runlength.py()`, a format read loosely. u900-t5 and t6dw-final cannot be read on this probe: outside the
  agent prompt they reply with empty text, a tool call or a repeated line (t6dw off 0/64, all "no code"), so the
  probe measures format, not code, for them. Theory: the 1.5B writes the first clause it reads and loses the
  rest, with or without the loop; the lever is something that checks every clause, not more of the same data.
- 2026-12-05: u900-t7cl, t6dw-final plus 475 updates on 1,600 rows of `data_clauses_b1` and 300 of
  `data_create_b2`, both modes, decision weight 1.0 (`out/r1d-u900-t7cl.sh`, local). Val loss 0.478 to 0.451,
  marker 36/36 at every eval from update 150. Basic check, repeat 3 (`runs/2026-12-05-basic-check-t7cl`,
  `out/bc-t7.sh`); the re-grade changed nothing. Passes of 24 against t6dw re-graded (in brackets): bc-t6dw
  remedies on 6 (3), off 9 (5); plus `check/spec-clauses` on 8 (6), off 6 (5). Plain thinking off passed chunk
  and clamp 3 of 3 each. Across the four arms every pass is chunk, clamp, median or roman, plus one unique with
  the unit on; initials, runlength and temperature passed 0 of 12 each. Failures over 96 sessions: crashes or a
  wrong API 29, wrong logic 26, no module 6, stub left 5, a hang 1. What the student did when the unit sent it
  back (t6dw in brackets): thinking off 15 sessions (16), 31 sends (36), first move bash 24, text 6, read 1 (bash
  36), wrote a test after a send in 2 (0), passed after a send 3 (0); thinking on 18 sessions (18), 43 sends
  (40), bash 19, text 14, read 8, write 1, edit 1, wrote a test in 6 (2), passed in 6 (2). So the student now
  answers the message with a test a little more often, and plain gained more than the unit did. The round has
  no control: it is also 475 more updates, so crediting the clause rows over more training is a theory that a
  no-clause round of the same length would settle. With thinking off the unit now loses to plain (6 against 9),
  a lead at this n.
- 2026-12-06: u900-t7ct, the control for t7cl: the same t6dw-final base, 475 updates and 1,900 rows, with the
  clause-answer rows of `data_clauses_b1` taken out (`data_clauses_b1_pre`, 6.2M tokens against 7.5M;
  `out/r1d-u900-t7ct.sh`, local). Val loss 0.453, marker 34/36 at the last two evals. Basic check, repeat 3
  (`runs/2026-12-05-basic-check-t7ct`, `out/bc-t7ct.sh`); the re-grade changed nothing. One plain-off roman
  session hung the grader for 48 minutes on a looping module; the grader was killed and the session counts as a
  fail (the harness timeout landed after, 1cac8eca). Passes of 24, t7ct against t7cl and t6dw: plain on 4 (6, 3),
  off 6 (9, 5); plus `check/spec-clauses` on 7 (8, 6), off 6 (6, 5). Over the four arms: t6dw 19 of 96, the
  control 23, t7cl 29. Every pass is again chunk, clamp, median or roman; initials, runlength and temperature
  passed 0 of 12 in every arm. After a send, the control wrote a test in 9 sessions with thinking on and 5 off
  (t7cl 6, 2) and passed after a send in 6 and 4 (t7cl 6, 3), over 43 and 36 sends. So the extra updates alone
  bought about 4 passes and the clause rows about 6 more, and the control answered the unit with a test at
  least as often as t7cl did. The clause rows did not teach the student to answer the unit; whatever t7cl gained
  is spread over the plain arms, and at 24 sessions an arm a 2 to 3 pass gap per arm is a lead, not a result.
  The unit against plain: t7cl 14 against 15, the control 13 against 10, so the unit is still not a win.
- 2026-12-06: t7fx, u900-t7cl again with only the `check/code-quality` syntax fix (e6f25899), so the check now
  sends back a module that doesn't parse. Basic check, repeat 3 (`runs/2026-12-06-basic-check-t7fx`,
  `out/bc-t7fx.sh`, local); the re-grade changed nothing. Passes of 24, t7fx against t7cl: plain on 5 (6), off 6
  (9); with `check/spec-clauses` on 7 (8), off 7 (6). 25 of 96 against 29, which is inside the run-to-run spread
  at this n. The fix fired: 49 syntax nudges in 21 sessions, mostly runlength, initials and temperature. None of
  the 21 ended with a module that parses, and unparsable final modules went from 15 to 19. After a nudge the
  first move was bash 31 times, read 10, a bare reply 8, never an edit; over the rest of those sessions it made
  490 bash calls, 95 reads, 8 edits and 2 writes. So naming the broken line does not make the student edit it.
  initials, runlength and temperature stayed at 0 of 12 in every arm. The errors are mostly quoting: 13 of the
  nudges were `missing closing quote`, and the broken lines show a quote inside a string
  (`ValueError("Expected \'C\' or \'F\')`), an opened string left on its own line (`result ="`) and a call
  written as `reading.split"",`. This supports the quotes theory (how quotes inside written code are escaped in
  the training rows) but does not settle it; counting the escaped-quote shapes in the rows will.
- 2026-12-06: the quote count. Every broken final module in t7cl and t7fx (15 and 19) breaks on a string, in
  three shapes: an empty string collapsed to one quote (`return"`, `result ="`, `.split""`), a docstring that
  mentions `""` and runs away into a row of quotes, and a message holding double quotes inside a double-quoted
  string (`ValueError("Reading must contain "C" or "F")`). Those are exactly the zero tasks: initials and
  runlength need an empty string, temperature needs a quoted unit in its message. In the teacher's Python (write
  content and edit text, train rows) a string holding the other quote is 0.6 to 1.1% of strings in every set
  and an escaped same quote 0 to 1.2%; empty strings are 4 to 15%. The quote probe on u900-t7cl, 20 each, thinking
  off, two new tasks: no quotes 20, empty `""` 18, docstring 17, empty `''` 20, a message holding `"C"` 5, plain
  string 20. With a system line asking for single quotes (`PROBE_SYSTEM`): nested 3, empty `''` 16, docstring
  13, so the prose rule makes it worse. The student copies the text's double quotes into a double-quoted string
  and never switches to single quotes. A single-quoted string needs no JSON escape, which is the theory behind the
  next step: rewrite the teacher's double-quoted strings to single quotes and see whether the probe moves.
  Correction (2026-12-06, same day): not every broken module breaks on a string. Read line by line, 24 of the 34
  do (t7cl 9 of 15, t7fx 15 of 19); the other 10 break on a bracket, a leaked tool marker or a stray `...`.
- 2026-12-06: the zero tasks, now the priority. Every initials, runlength and temperature session in t7cl, t7ct
  and t7fx (108, 36 a task), sorted by where it broke: a string that doesn't parse 34, wrong output 28, a crash or
  wrong API 19, no module 16, stub left 6, other syntax 4, a hang 1. So strings are a third, not most.
  - **initials:** wrong output 18 (`'A..L.'`, `'J.P.'` for `'J.L.P.'`, `'Ada.Lovelace'`), string syntax 14.
  - **runlength:** string syntax 12 (`return"` for an empty string), wrong output 10 (`'x12y11'` from decode,
    a generator returned), no module 6, stub left 5.
  - **temperature:** a crash 16 (`float('21.5C')`, a valid reading rejected), string syntax 8, no module 8.
  - **Without the harness:** the base distill asked for each module in one reply (write probe, 8 a task) passed
    initials 1 of 16, runlength 0 of 16, temperature 0 of 16, against clamp 12 and unique 11. All three parse or
    build text with more than one rule, and the student has not been given enough of that code to copy.
  - **Repair:** when a check sends the student back (syntax, clauses) it runs bash and rarely edits, so a fault
    it is shown stays. This holds across every send-back measured so far.
  Levers, in order: (1) u900-t7sq, the single-quote rows, for the 34 string faults (running); (2) a teacher batch
  of new text-processing training tasks (parse a reading, format parts with separators, encode and decode), held
  out from the basic check, for the wrong-output and crash share; (3) take-over at the send-back: the student runs
  until a check sends it back and Mellum answers in the same session, so the rows show repairing the student's own
  fault. Each is a theory until its round is screened.
- 2026-12-06: the create-train-3 teacher batch (lever 2), 20 text-processing tasks, 3 runs each, with
  `tool/scaffold` and `check/spec-clauses`, 93 minutes. 36 of 60 passed the hidden tests (create-train 57 of 60);
  14 of those also passed quality, and the other 22 failed complexity only (a function over complexipy's 10,
  mostly parsers walking the text a character at a time). 13 of the 24 test failures were bad input that should
  raise; angle, html, ini, money, ranges and version never passed. So text work is hard for the teacher too.
  Built `data_ct3_b1` from the 36 (1,611 rows, 882 from the complexity-failed runs; Andre chose all 36) and its
  single-quote copy `data_ct3_b1_sq`.
- 2026-12-06: u900-t7sq (lever 1), t7cl's recipe on the single-quote copies of its two sets, `--cache-limit-gb 4`:
  val loss 0.454 (t7cl 0.451), marker 36/36, 195 minutes, peak 16.5 GB. The quote probe, 20 each, thinking off,
  against t7cl: a message holding `"C"` 18 (5), empty `""` 20 (18), empty `''` 20 (20), plain string 19 (20), no
  quotes 20 (20), docstring 11 (17). The nested quote, the shape behind temperature, goes from a quarter to
  nearly all, and its two misses are a message cut at the line end. The docstring drops: the misses write
  `def square.__doc__ = ...` or `def docstring:`, a wrong statement rather than a broken string, and the rewrite
  never touched docstrings, so why it moved is a theory. The basic check decides whether the probe carries over.
- 2026-12-06: the u900-t7sq basic check, repeat 3 (`out/bc-t7sq.sh`): plain thinking on 2/24, off 7/24, with
  `check/spec-clauses` on 3/24, off 7/24, so 19 of 96 against t7cl's 29 and t7ct's 23. It lost on every arm but
  clauses-off, and the drop sits in chunk, clamp and median, the tasks t7cl already passed. Initials, runlength and
  temperature stay 0 of 12 each. Of those 36 sessions, 9 end on a module that doesn't parse (6 of them a broken
  string), 4 have no module, and 23 run and give the wrong answer: a Celsius reading converted anyway, an
  initials list built with `capitalize('.')`, a `decode` left as the stub. So the probe's quote gain did not carry
  into the score, and the zero tasks now fail on logic more than on strings. The strings themselves did improve:
  counting the module each session ended with, t7sq broke a string in 7 of 89 (t7cl 11 of 93), 6 of them on the
  zero tasks (t7cl 9). A lead at repeat 3. Andre chose to keep that gain, so u900-t8 resumes from t7sq on all of
  `data_ct3_b1_sq` + 300 rows of `data_create_b2_sq` as replay for the tasks t7sq lost (prepared, not yet run;
  training paused 2026-12-07).
- 2026-12-07: the satyrn-models data sets, read for bigger training sets (Andre: we need bigger sets). Copies in
  `~/datasets/satyrn*` (outside the repo, hashes match the large-file pointers). What each could give the 1.5B:
  - **`python3.14/3.15 sft-agentic.jsonl`:** 1,569 Pi sessions, about 5.9M tokens (4.0M learnt). A task is written
    by deepseek-v4-flash and solved in Pi by deepseek-v4-pro, then kept only if its tests pass; median 11 turns,
    at most 16k tokens and 20 calls. Read, bash, edit and write on one module with tests: the shape of the basic
    check, at about four times the tokens of `data_ct3_b1`. Every task is about a new Python 3.14 or 3.15
    feature, and the basic check runs 3.13: 80 of the final modules don't parse on 3.13, and the rest may call
    library functions 3.13 lacks.
  - **`opencode-reasoning`:** 8,000 competitive programming problems with reasoning and a Python answer, about 70M
    tokens. No tool calls. It is the one source big enough to teach logic, and the zero tasks now fail on logic.
  - **`mlflow_pr_sft` (Michał's 3M set):** 97 long Pi sessions on real MLflow pull requests, a median of 70
    turns and about 35k tokens a row, mostly exploring (2,133 bash, 1,282 reads, 274 edits, 2 writes).
  - **The generator (`corpus_builder/.../agentic_sft.py`):** ideas into tasks, solved in Pi, kept on passing
    tests. It also demands the tests fail on the previous Python version, which ties it to new features.
  - **`eval/agent_tasks.jsonl`:** AgentEval, 14 tasks. Never train on it.
  None of the four sets has been converted to our format or trained on, so each is a theory until a round runs.
- 2026-12-07: built `data_ocr_b1` from OpenCodeReasoning (Andre chose it first): all 7,405 problems kept, 14,026
  train rows and 60.9M tokens over both modes, about seven times every set we have trained the 1.5B on in one
  round. `r1d/opencode_export.py` renders the rows through `build_sft.examples`, so the format matches our own
  runs; the two projects differ only in when they render, satyrn at training time for Mellum, us up front for the
  distill. Not yet trained on.
- 2026-12-07: **parked** at Andre's request. Training is paused and nothing runs. Where it stands:
  - **Best so far:** u900-t7cl, 29 of 96 on the basic check. u900-t7sq broke fewer strings (7 of 89 final modules
    against 11 of 93) but scored 19. Initials, runlength and temperature are still 0 on every round.
  - **Ready to run:** `learn/finetune/out/r1d-u900-t8.sh` (local): u900-t8 from t7sq on all of `data_ct3_b1_sq` +
    300 rows of `data_create_b2_sq`, then the quote probe and the basic check. Syntax-checked, never started.
  - **Ready to cut:** `data_ocr_b1`, 60.9M tokens of reasoning and Python answers, for the logic the zero tasks
    lack. Not in t8. A round would take `--data r1d/data_ocr_b1@N`.
  - **Also read:** satyrn's Pi agentic sessions (5.9M tokens, Python 3.14/3.15 features against our 3.13 check)
    and its task generator, the route to bigger agentic sets.
  - **Open:** run t8 as it is, or add an OpenCodeReasoning cut to it; whether reasoning rows with no tool calls
    help a tool-calling worker is a theory until a round is screened.
 screen (48e75d3e) on u900-t5, the bc-t5 remedies plus the unit, repeat 3,
  runs in `runs/2026-12-04-basic-check-unchanged-read`. Passed: thinking on 5/24 (t5 without it: 2/24), thinking
  off 0/24 (was 4/24). The unit fired 2,524 times with thinking off and did not break the loop: the next call
  after a note was another read 1,620 times, bash 861, an edit 38. Reads rose from 2,242 to 2,708; edits and
  writes stayed near 64. With thinking on, 391 notes, followed by bash 183, read 177, edit 22. So the re-read is
  a symptom: the model reads because it does not know what to write next, and taking the text away does not tell
  it. The thinking-on gain (2 to 5 of 24, roman passed once) is a lead at this n, not a result. The unit stays
  opt-in and out of every preset.
- 2026-12-04: u900-t5 (u900-t4 trained on `data_create_b2`, the create-train and create-train-2 teacher batches
  run with `tool/scaffold` on, plus replay of three older sets; 829 updates, val loss 0.646 to 0.616) against
  u900-t4 on the basic check, repeat 3 (24 sessions an arm), the scaffold screen's remedies, runs in
  `runs/2026-12-04-basic-check-t5`. Passed: t4 3/24 thinking on, 2/24 off; t5 2/24 on, 4/24 off. No task passed
  all three repeats in any arm. So u900-t4's single-run 4/8 (thinking on) was mostly luck. Every failure sorted
  by where it broke (grader re-run on the final workspace):

  | Failures | t4 on | t4 off | t5 on | t5 off |
  |---|---|---|---|---|
  | named module never written | 4 | 17 | 0 | 8 |
  | scaffolded, stub never filled | 0 | 0 | 1 | 6 |
  | module crashes (syntax, name, import errors) | 10 | 3 | 10 | 2 |
  | module runs, logic wrong | 6 | 2 | 9 | 3 |
  | logic right, quality check failed | 1 | 0 | 1 | 1 |

  The new data taught the tool: t4 made 0 scaffold calls, t5 used it in 23/24 sessions thinking on and 19/24 off.
  Thinking off now stalls after the scaffold: it reads the same unchanged files again and again (one session read
  its test file 119 times; 2,242 reads in the arm) and never makes the edit that fills the stub. Thinking on
  always creates the module and fails on the code itself. A mid-run check of update 500 (2/8 and 2/8, n=1) shared
  the GPU with training, so most of its sessions ran out the clock; it is not comparable.
- 2026-12-03: u900-t4 (u900-t3 plus `data_create_b1`, 47 new-module writes, and 300 rows each of two older sets;
  val loss 0.538 to 0.517, marker rate 38/39) on the basic check, the edit-missing-file screen's remedies, n=1 a
  suite (`runs/2026-12-02-basic-check-t4`). Thinking on 4/8 passed (chunk, clamp, median, roman; u900-t3 0/8 on
  the same remedies), off 1/8 (median; u900-t3 0/8). The named module exists in 8 of 8 sessions with thinking on
  and 4 of 8 off (u900-t3: 3 and 3), with 19 and 4 write calls. On the scaffold remedies
  (`runs/2026-12-02-basic-check-scaffold/u900-t4-*`) it passed 2/8 on (clamp, median) and 1/8 off (roman) and
  called `scaffold` 0 times in 16 sessions, as u900-t3 did. So the create-train data moved module creation and
  passes with thinking on; with thinking off half the sessions still never create the module. A new tool is not
  picked up from its description by the 1.5B. One run a suite is a lead, not a rate.
- 2026-12-03: `tool/scaffold` (4a70099e), a framework-free tool that creates a named module with one stub per
  function and its test file, screened on the basic check with the edit-missing-file screen's remedies plus the
  tool, n=1 a suite. u900-t3 (`runs/2026-12-02-basic-check-scaffold`): the tool was in every request and was called
  0 times in 16 sessions; thinking on passed 1/8 (median, without the tool), off 0/8 with 2 `write` calls. A model
  trained only on the four Pi tools does not pick up a fifth from its description. Lab Mellum, with and without the
  tool (`runs/2026-12-03-basic-check-mellum`): it called `scaffold` in 6 of 8 sessions with thinking on and 8 of 8
  off, from the description alone. Passes, without / with: thinking on 7/8 / 7/8 (hidden tests 7 / 8), off 5/8 /
  6/8 (hidden tests 6 / 7). Requests with thinking off 948 / 388: without the tool, roman and runlength looped
  (394 and 500 requests) and failed; with it both passed in 11 and 12, while initials looped instead (309). A lead
  that the crutch helps a model that uses it; the 1.5B needs scaffold calls in its training data to use it at all.
- 2026-12-03: how u900-t3's training data creates a new module. Each set holds every step twice (thinking on and
  off, same content), so counts are per mode. Of 4,962 steps across `data_sft_v2`, `data_takeover_b1/_b2` and
  `data_takeover_edit_b1/_b2`: bash 2,353 (47%), read 1,535, edit 559, `write` 166 (3.3%). A `write` to a new
  non-test `.py` file is 24 steps (0.5%): 12 in sft_v2, 4 in b1, 8 in b2, none in the edit sets; a new test file is
  93. The teacher tasks mostly change an existing project (`docs.py` needs a function, a route, a fix); a task that
  starts with creating the module it names is rare. The 39 steps that follow an ENOENT are missing files met while
  reading (`PROVENANCE.md`, `README.md`), answered with read or bash 36 times; none is a failed `edit` turned into
  `write`. So the student's basic-check habits, explore with bash and read and change files with edit, are the
  data's own mix, and creating a named module is close to untaught. Theory, untested: teacher runs on new
  create-a-module tasks (not the held-out basic check) would add the missing steps.
- 2026-12-03: `nudge/edit-missing-file` (027e661a) plus `check/code-quality`, on top of the collapse-cycles set,
  u900-t3 only, n=1 a suite (`runs/2026-12-02-basic-check-newfile`, 0 context errors). Passes stay 0/8 on and 0/8
  off. The nudge fired 4 times in each mode; with thinking off the next call was `write` all 4 times (3 of 4 with
  thinking on). Thinking off now writes in 4 of 8 sessions (1 before) and the named module exists in 3 (1 before),
  but none of them works: two do not parse, one lacks the named function, and two writes went to `chunk.py` for
  `chunks.py` and to a test file. Thinking on, the module exists in 3 of 8 (5 before): one wrong value, one circular
  import, one returns a generator; the rest wrote only tests or a misnamed file (`tests/temperature.py`).
  `check/code-quality` fired in 3 sessions. So the harness now gets the call right and the gap is the code inside
  it: a module under the task's name that parses and does the job. That is a training target, not a context one.
- 2026-12-03: why u900-t3 fails the basic check, read from the 16 collapse-cycles sessions (grader re-run on each
  workspace). Thinking off, 0/8: the module the task names is missing in 7 of 8 (`chunk.py` written in place of
  `chunks.py` in the eighth, and `clamp.py` lacks `clamp`). Across the 8 sessions the student called `write` once.
  It tries to create the module with `edit`, gets `Could not edit file: X. Error code: ENOENT.`, never turns to
  `write`, and spends the rest (92 to 366 calls) on `ls`, `read` and `echo '<code>'` to stdout, which writes no file.
  Thinking on, 0/8 but closer: it uses `write`; 3 sessions wrote only the test file, never the module; 2 wrote a
  module that does not parse (a 2,000-quote docstring in one); 1 broke `pyproject.toml`; 1 has wrong output; and
  `roman` passed every hidden test and failed only on 4 ruff findings (unused imports, `typing.List`), with
  `check/code-quality` not in this screen's remedies. Six of 16 sessions ended on a length stop. The two levers this
  points at, both untested: tell the model to use `write` when `edit` hits a missing file, and add
  `check/code-quality` to the set.
- 2026-12-03: `context/collapse-cycles` screen (85ffa1c1), the same rig with this unit in place of collapse-repeats
  (`runs/2026-12-02-basic-check-cycles`, 0 context errors). It keeps each failed call (same call, same result) once,
  at its latest copy, with a count, wherever the copies sit. It fired in 29 of 32 sessions. Passes stay 0/8 in every
  arm. Repeating the call that just failed, baseline / collapse-repeats / collapse-cycles: u900-t3 off 52% / 24% /
  16%, with the next call one of the last six 73% / 52% / 41%; esc1 @50 off 74% / 45% / 49%, last six 85% / 86% /
  65%, failed calls 521 / 1,517 / 1,649; thinking on stays 12 to 20% throughout. 810 of esc1's 818 exact repeats got
  the same result as the call before, so the model was shown one copy and a count and sent it again: its loops are on
  mangled calls (`read /pyproject.tom.json` 198 times, a 14-flag `poetry run`), so the context no longer drives them.
  A lead: collapse-cycles is the stronger unit for u900-t3; for esc1 @50 with thinking off the lever is the model, not
  what it is shown.
- 2026-12-03: `context/collapse-repeats` screen (f2319e9a) on the fixed rig, the fixed remedies plus this unit, u900-t3
  and esc1 @50, thinking on and off, n=1 a suite (`runs/2026-12-02-basic-check-collapse`, 0 context errors). It
  fired in 27 of 32 sessions. Passes stay 0/8 in every arm. Repeating the call that just failed, against
  `basic-check-fixed`: u900-t3 off 52% -> 24% (after a repeat 78% -> 59%, after a change 24% -> 13%); esc1 @50 off
  74% -> 45%; with thinking on both stay 13 to 20%. The esc1 drop is not a fix: its failed calls went from 521 to
  1,517 and the next call after a failure was one of the last six calls 85% -> 86% of the time, so it swaps between
  calls instead of repeating one. For u900-t3 off that reuse rate fell 73% -> 52%. Context bands here measure what
  the model saw, which the unit shortens, so they do not compare with the baseline's. A lead for u900-t3, not a
  rate; the loop moves to alternation, which an exact-match collapse cannot see.
- 2026-12-03: tool-calling scorecard (`r1d/scorecard.py`, sets in `r1d/scorecard/`). A situation is a real
  basic-check request whose last message is a failed call; the model is asked once and its next call scored:
  called, known tool, arguments parse and are not empty, changed from the failed call. Changed, thinking off / on:
  first two failures of a run (91): u900-t3 47/48, 40/43; esc1 @50 41/48, 40/43; esc1 @150 41/48, 39/43. From the
  11th failure (77): t3 41/44, 24/33; @50 32/44, 28/33; @150 32/44, 25/33. Failed call already a repeat (72): t3
  42/43, 20/29; @50 33/43, 22/29; @150 36/43, 23/29. Every call named a known tool; arguments failed in at most 1 of
  a set. Measured on the live runs: repeat-after-error with thinking off rises with context length (u900-t3: 17%
  under 40k characters, 49% at 40-80k, 73% at 80-120k; esc1 @50: 42%, 87%, 78%); thinking on stays at 15 to 25%.
  The first sets were capped at 80k characters, which is why they repeated so little. Replaying the exact live
  requests gives the same rate as the scorecard (3 of 18 against 4 of 18), so the request shape is not the
  difference. Long set (60-110k characters, u900-t3, 63): changed 25/35 off, 21/28 on; looping and long, off,
  9/15. So long contexts move the replay from about 5% repeats to 29% (40% when already looping), against 73% live:
  the direction holds, the size does not yet. Theory: the student degrades in long contexts with thinking off;
  training rows run to 24k tokens with a median near 4k, the looping sessions well past that.
- 2026-12-02: the theory that the training data lacks recovery is wrong. In the four sets behind u900-t3
  (`data_sft_v2`, `data_takeover_b1`, `_b2`, `_edit_b2`), 19 to 28% of rows follow a tool result that is an error,
  and in all but 26 of 1,850 the next call differs (bash to bash 570, bash to read 290, edit to read 190). Yet the
  student repeats a failed call 51 to 74% of the time with thinking off, so the gap is not missing examples. A bug
  turned up instead: 328 of 9,468 rows taught a call with empty `{}` arguments, mostly edit and write. The
  teacher's JSON had not parsed, Pi rejected it before it ran, and with no tool result the "call succeeded" gate
  let it through. `build_sft.py` now skips such a step, and the rows are removed from the four sets. The student
  sends `{}` in under 2% of its basic-check calls, so this is not what floods the runs.
- 2026-12-02: `guard/repeat-loops` screen on the fixed rig (u900-t3 and esc1 @50, thinking on and off, n=1 a
  suite): 0/8 on every arm, as without it. It blocked 86 calls (81 in esc1 @50 off); the student mostly resent the
  blocked call. Repeat-after-error, without / with: t3 off 51% / 28%, t3 on 21% / 30%, esc1 @50 off 74% / 67%,
  esc1 @50 on 13% / 44%. Bash, edit and write reset its count, so pytest and python floods never trip it. A
  screen, not a rate. Found on the way: run.json's `guard_blocks` counts only the foreground-server refusal.
- 2026-12-02: u900-esc1 (no triple token) stopped at update 178. Quote probe (no quotes / empty / docstring /
  plain, of 20): @50 19/19/16/17, @100 16/12/4/18, @150 20/16/11/18, against u900-t3's 20/15/0/19. The tokens fix
  docstrings; empty strings still slip to `== """` now and then. Basic check rig fault found: thinking on and off
  ran at once on one llama-server whose 4 slots shared one 32,768-token cache (`kv_unified`), so runs died with
  "Context size has been exceeded" at 12k to 24k tokens of their own. Rerun with `-np 2 -c 65536 --no-kv-unified`
  (0 context errors), `runs/2026-12-02-basic-check-fixed`: u900-t3, esc1 @50 and esc1 @150 all 0/8 on and 0/8 off,
  so u900-t3's earlier 1/8 doesn't repeat. Thinking-off runs make 57 to 542 calls repeating one command or rereading
  one file; `context/trim-tool-output` never fired (largest result 1,505 characters, limit 8,000). The 1.5B's limit
  on the basic check is repetition, not quotes.
- 2026-12-01: does escaping cost Mellum? Measured three ways; the lab Mellum (vLLM, hermes parser, sampling
  temperature 1.0, top_p 0.95, top_k 20).
  - **Teacher-v2 traces** (126 Mellum sessions): 204 of 527 edits errored, 190 of them on an old text not found.
    Against the file as last read, 133 had lines invented or changed, 29 had every line but different joins, 13
    differed only in blank lines, 7 were a whole old text double-escaped (a literal `\n`, no newline). Of the 191
    lines not in the file, by the closest file line: 66 absent, 47 words changed, 40 one to three characters, 23
    backslashes, 14 quotes (`"""Shell command building.""""`). Of 143 `.py` writes, 15 don't parse, 7 of them
    escape-shaped; 37 of the 97 Python syntax errors seen in bash output are escape-shaped. Most misses are
    memory of the file; roughly a quarter of the missed lines are escapes.
  - **Quote probe** (`r1d/quote_probe.py 20`, now with `PROBE_URL`/`PROBE_MODEL`/`PROBE_SAMPLING`): every write
    parsed, 20/20 no quotes, 17/17 empty string (3 no call), 20/20 docstring, 20/20 plain string.
  - **Edit probe** (new, `r1d/edit_probe.py 20`: the file arrives in a `read` result, the model must quote it in
    `edit`; found = every oldText found once). Thinking off: plain 20/20; docstring 0, all 20 calls left as reply
    text; regex 3 found, 17 no call; string escapes 16 of 18; blank lines 16 of 16 (4 no call). Thinking on: plain
    20/20; docstring 15 of 15, 5 left as text; regex 7 of 8, 12 no call (5 as text); string escapes 1 of 18, the 17
    misses all wrote the JSON escape `"\t"` (a tab) where the file holds backslash-t; blank lines 18 of 20.
  - **Calls left as text**: the model wrote Python literals in the call's JSON (`"oldText": """…"""`, `r"\\d"`,
    `""""`, a lone `\d`), the hermes parser gave up, and the call came back as text. `context/repair-tool-calls`
    (`extensions/mellum-call-repair.ts`) reads such a block and makes it a tool call; on 12 of them replayed from
    the probe it repaired 12, each oldText found once. It joins the base preset (and so every tier) unmeasured on a
    suite, at the user's call; it does nothing when every call parses.
- 2026-12-01: Mellum's tokenizer on the same tool calls (`mellum21-12b-thinking-6bit/tokenizer.json`, 1,911
  calls from the take-over and sft_v2 sets). Mellum's vocabulary has no `\n` token, so not one escaped newline is a
  single token; `\"` and `\\` exist (ids 1557, 2421). Its tool calls are JSON in `<tool_call>` tags, so the same
  escapes apply. Token counts: a first comparison read 146,314 against 84,345 (1.7x), but that counted DeepSeek's
  call markers, one token each for the 1.5B and about eleven for Mellum, which writes its own `<tool_call>` tags;
  the markers were 57,358 of the 61,969 gap. Text alone: 87,042 against 78,609 (1.11x); long string arguments
  decoded to plain code 1.18x; English prose 1.06x. The cause is the split rule: Mellum uses GPT-2's byte-level
  pattern with digits split singly, where a punctuation mark can never join the word after it (`_` `total`,
  `.` `value`, `(` `items`, `\` `n`), while Qwen's lets one leading mark join (`_total`, `.value`, `(items`); the
  calls hold 41,891 such places. Mellum's vocabulary is also smaller (98,304, no spare rows). Adding the escape
  tokens changes either tokenizer's count by about 1% (1.5B +1.1%, Mellum +0.8%), so they're a quality lever, not a
  speed one.
- 2026-12-01: every JSON escape as a whole token, not only quotes (u900-esc, prepared). Measured over 1,438 tool
  calls (every fifth row of `data_takeover_edit_b2` and `data_sft_v2`): the escaped newline is the commonest escape
  and over half of them fuse with the character before (`\`+`ndef` 465, `)\`+`n` 427, `:\`+`n` 385, `):\` 211,
  `()\` 112, and more), against 1,048 clean `\n`. The ```` ```json ```` fence always splits the same way (newline,
  ```` ``` ````, `json`, newline), so it needs no token. `add_tokens.py --escapes` adds `\"`, `\\`, `\n` and `\t` as
  added tokens at their existing ids (no new rows) and `\"\"\"` at 151676. `\\` is needed for meaning too: without
  it `\\n` (a literal backslash-n in code) and `\\"` (a string ending in a backslash) split as an escape. llama.cpp's
  `/tokenize` matches the Hugging Face ids on four samples and round-trips them. u900-qt (quotes only) was stopped at
  update 0 in favour of this.
- 2026-12-01: escaped quotes become whole tokens (u900-qt, running). The tokenizer splits an escaped quote in a
  JSON tool argument by its neighbours: a docstring's close `.\\"\\"\\"\\n` is `.\\"`, `\\"`, `\\"\\`, `n` (the third
  quote fused with the backslash of the escaped newline), an empty string `== \\"\\"\\n` is `Ġ\\"`, `\\"\\`, `n`, and
  `(\\"\\")` is `\\"\\`, `")`. The model never sees a stable unit to count. `add_tokens.py --quotes` makes `\\"` an added
  token at its existing id 2105 and `\\"\\"\\"` a new token at 151676, so a docstring's quotes are one token and an empty
  string is two identical ones; llama.cpp's `/tokenize` splits them the same way and round-trips the text. Theory:
  this lets the data teach a clean choice that reweighting could not. The run repeats u900-t3 exactly but for the
  tokenizer, so the probe compares the two directly.
- 2026-12-01: u900-t3, the take-over data on sft-v3-u900 without t1's 3x edit/write weighting. Empty strings
  held at 15/20 (t1 0, t2 8, u900 20), so the weighting caused much of t1's damage; but docstrings fell to 0/20, 11
  of them bad JSON with the closing quotes repeated (`\\"\\"\\"\\"\\"\\"`). Plain strings 19, no quotes 20. Basic check:
  thinking on, unique passed strictly and median passed its hidden tests (quality failed); thinking off 0/8. That
  matches t1's 2 hidden / 1 strict, now from one mode.
- 2026-11-30: the quote rebalance (quotes-q1) did not work. Trained from takeover-t2 on `data_quotes_v1` (84
  rows whose tool call writes an escaped empty string, each shown four times) + 300 rows of `data_sft_v2` + 150
  of `data_takeover_edit_b2`: 199 updates, validation loss 0.615 to 0.652 (it never got back to t2's start),
  marker rate 38/38. Quote probe (`r1d/quote_probe.py 20`, files that parse of 20 writes), against t2:
  no-quotes 19 (t2 19), empty string 9 with 6 bad JSON (t2 8), docstring 7 (t2 3), plain string 14 (t2 17).
  Basic check 0/8 on and 0/8 off (`runs/2026-11-30-basic-check/quotes-q1-{on,off}`). The misses no longer look
  like the one escaping bug: the empty-string files import `pathlib` and read files, and four plain-string files
  hold `Hello, Ada!` as bare code. Theory: a small, narrow set shown four times bends the model's general code
  more than it fixes the quote. Weighting rows is not the lever; the next candidates are a code format that
  avoids JSON escaping, or starting from sft-v3-u900 (20/20 empty strings) and adding the take-over data there.
- 2026-11-30: quote escaping, checked. The broken quote is the model's own: the raw JSON it streamed already
  reads `runs =\"` (rebuilt from the trace's argument deltas), so the llama.cpp parser is not at fault. A probe
  (`r1d/quote_probe.py`: one `write` per sample, thinking off, the profile's sampling, n=20 per task, files
  checked with `ast.parse`) gave:

  | Code needs | sft-v3-u900 | takeover-t1 | takeover-t2 |
  |---|---|---|---|
  | no quotes | 20/20 | 18/20 | 19/20 |
  | a plain string (`"Hello, "`) | 18/20 | 20/20 | 17/20 |
  | an empty string `""` | **20/20** | **0/20** | **8/20** |
  | a docstring `"""` | 5/20 (4 bad JSON) | 7/20 (8 bad JSON) | 3/20 (7 bad JSON) |

  The failing empty strings are written as `"""` or `""""`. The take-over round t1 broke them and t2 won back
  only part. Docstrings were weak before any take-over training. The tokenizer splits escaped quotes
  unevenly: raw `""` plus a newline is one token, while the escaped `\"\"` plus a newline is three
  (`Ġ\"`, `\`, `"Ċ`), and the split changes with the next character. In the training completions escaped
  triple quotes outnumber escaped empty strings about seven to one (edit-b2 244 to 38, sft-v2 878 to 114).
  Theory, not measured: t1's three-fold weighting of `write` and `edit` rows, whose code is full of
  docstrings, taught "after `\"\"` comes `\"`". Two fixes to test: send code outside JSON (a raw-text
  argument format, so a quote costs no escape), or fill the mix with rows that use empty strings and short
  strings. The probe takes about a minute per model, so either can be screened on it before an agent run.

- 2026-11-30: where the basic-check misses come from (`runs/2026-11-30-basic-check`, every call classified from
  the traces, each grader rerun on the module left behind). Measured:
  - **It knows the code but does not create the file.** takeover-t2 with thinking off left the module in 1 of
    8 tasks. Its first change in bc-clamp was an `edit` of the missing `clamp.py` whose old and new text were
    both a correct `clamp`; after ENOENT it went back to looking. Edits on a missing file: t1-off 42, t2-off 15.
    `write` calls: t1-off 31, t2-off 2. The t2 data has `write` as the first call in 1% of rows.
  - **What it writes often does not import.** Of 21 modules left at the root (all arms), 9 fail on import.
    4 are unterminated strings where an empty string should be (`runs ="`, `runs == """`); others have
    `def test ClampLow`, a module importing itself, or a missing `Any` import.
  - **Wrong contents or names.** `stats.py` held `test_median` instead of `median`; one `clamp.py` was a test
    class with no `clamp`; `chunks.py` defined `chunks` where the spec says `chunk`; `clamp/` was made as a
    folder. 5 modules imported and still failed tests on logic (`unique` without `key=`, for one).
  - **Quotes break the shell too.** t2-off made 121 shell syntax errors, 108 of them the same malformed `grep`
    with a stray `"""` repeated in one run (`guard/repeat-loops` was not on in this check).
  Theory, not measured: two levers follow. Creating a file needs `write` rows in the mix again (the edit
  sets taught it to edit, and it now edits files that do not exist). Quote characters are where the code
  breaks, in files and in commands, which fits the JSON escaping risk noted on 2026-11-28: code inside a JSON
  argument carries every `"` as `\"`, and an empty string as `\"\"`.
- 2026-11-30: takeover-t2 did not move the student. The basic check (`suites/basic-check`, 8 held-out
  write-a-function tasks, thinking on and off, n=1 each, `runs/2026-11-30-basic-check`) scored: sft-v3-u900 0/16
  on the hidden tests; takeover-t1 2/16 (bc-clamp strict with thinking off; bc-chunk passed the tests but failed
  quality with thinking on); takeover-t2 0/16. takeover-t2 (edit-b2 data, 147 of 171 strict, plus 800
  thinking-on rows of `data_sft_v2`, 423 updates from t1) also scored 0/4 on the edit check
  (`runs/2026-11-30-r1d-t2-edit-check`: 48, 52, 102 and 346 requests; 0, 17, 57 and 93 tool errors) and 0/4 Easy
  arms (`runs/2026-11-30-r1d-t2-easy`). Validation loss fell only from 0.906 to 0.886. At n=1 per task the
  t1-over-t2 gap is two runs, a lead and not a rate. What it does show: neither take-over round has turned
  the student's activity into a pass, and tool errors stay high (up to 93 in one edit run, 135 in one basic
  task). Theory, not measured: more of the same take-over data will not close this; the misses are in
  precision, not in whether it acts.

- 2026-11-30: takeover-t1 acts, but imprecisely. Measured on the 4-task student-only edit check (thinking off,
  n=1 each): 0/4 passed, as before training, but the student now tries to change files in every task (132
  change attempts, 27 applied) where sft-v3-u900 made none. Of the failed edits: 27 gave text that matched
  nothing (in one case a continuation line indented 14 spaces where the file has 12), 13 replaced a line with
  itself, 2 had a wrong path; 24 writes were cut off at the output limit. Two runs left a module importing
  itself. Easy screen, 4 arms (`runs/2026-11-30-r1d-t1-easy`): all failed; both repeat-loops arms stopped
  on an empty first reply, the thinking-off arm said "Implementation complete." after 7 looks and no write
  (the 2026-11-28 arm made 45 calls). Theory, not measured: the edit exercises are short runs that end on a
  done message, and that text-only step is 9% of the new data, so it learnt to stop early. Response: a failed
  edit or write is now a take-over point (`change-failed`), so the teacher's recovery from the student's own
  miss becomes data; 66 more edit exercises (171 in all); `runs/2026-11-30-takeover-edit-b2` queued with
  takeover-t1 as the student. Known issue: rebuilding edit-train with a different `--per-kind` does not keep
  the existing exercises, so the 66 were added beside the 105 rather than by a rebuild.
- 2026-11-29: take-over data for the edit lesson. Batch 2 (7 `scratch-train` tasks x 6, spec location and
  wording rotated) passed 12 of 42 strictly. The 105 edit exercises passed 94 strictly, and the teacher took
  over all 105: the student finished no edit on its own, even with 4 looks allowed. Measured: of the teacher's
  970 taught steps on edit exercises, 13% start with an edit; bash is 41% and read 34%. So the edit is a small
  share of the steps even when the task is an edit. The trainer now mixes sets (`--data dir@N`) and repeats
  rows whose first call is named (`--repeat-calls edit,write --repeat-times 3`), so edit steps weigh three times.
  Training `adapters_r1d_takeover_t1` started from update 900 (see `r1d/DISTILL.md`). Theory, not yet
  measured: weighted edit steps will make the student start an edit by itself. The check is the same 4-task
  edit check, then the Easy screens.
- 2026-11-29: the student does not edit even where it was taught to. sft-v3-u900 alone (thinking off, the take-over
  batch's remedies, n=1) on 4 tools-train editing tasks it trained on (Mellum solved all 24 of them 3 times in
  teacher-v2): 0 edit or write calls in all 4, while tool calls ran to 26, 34, 46 and 180+. It found the right file
  in each, then read it again and again; on one it sent the same malformed `python -c` 13 times and closed with
  "All requirements implemented." So the gap is acting at all, not "create versus find" (theory: in long teacher
  runs the one edit is a small share of each run's steps, so reading is what the student copied). Response:
  `suites/edit-train`, 38 short exercises: a tools-train task's finished code with one comparison, number, sign
  or `and`/`or` changed, kept only where the task's grader goes green to red, with the failing test visible in
  `tests/`; a short loop of run, read, edit, rerun. Widened the same day to six kinds (105 exercises): inline
  fixes, a dropped line, a dropped import, a whole function to write, a rename across files, and find-the-bug from a
  report with no visible test. Large-file edits are not covered: the source files run 49 lines at most. Generated
  (11 tests, shown red first), agnostic. Leads, not rates.

- 2026-11-28: why the Easy screens fail, checked against the teacher data (126 teacher-v2 runs). The teacher's
  first file change is an edit of existing code in 100 runs and a new file in 16; write is 4% of its 3,677 calls;
  after a read of a missing file (25 times) it searched or read again, and never wrote that file. The student
  copied that: on Easy it treats "create app.py" as "find app.py". It also sent Python to bash 16 times in one
  run (23% of its bash calls; the teacher's syntax-error rate is 2%) and repeated the same failing call, so its
  own mistakes put it where the teacher data never went (theory: copying a teacher covers only the teacher's
  states). Response, all agnostic: `suites/scratch-train` (7 tools-train tasks with the module removed and a
  spec naming the file to create), and **take-over runs**: the student works until its first mistake point,
  then Mellum answers in the same session (`r1d/takeover.ts`, 9 tests). The builder keeps only Mellum's steps
  after the switch, and only from runs that pass the hidden tests and the quality checks (`--teacher`, 4 tests).
  Batch 1 (21 runs, spec always in `specs/`): 19 taken over, 16 passed the tests, 9 passed tests and quality,
  0 calls left inside thinking (one smoke run did, and replaying its request gave a parsed call 6 times out of 6).
  `data_takeover_b1`: 178 steps, 356 examples. The teacher's first step after a switch was a write in 2 of 9
  runs; it usually looked at the real layout first. Next batch varies where the spec lives and how the request
  is worded (`make_suite.py`), so no folder name or phrasing becomes the cue. Leads, not rates.

- 2026-11-28: second trained 1.5B, resumed on the other 3,704 examples of `data_sft_v2` (`adapters_r1d_sft_v2_rest`,
  926 updates, 495 min, peak 26.1 GB from one long example; optimiser state restarted). Validation loss on the same
  40 held-out examples 0.898 to 0.806 at update 900 (0.812 at 926). The marker rate wobbled: 39/39 at most
  evaluations, 32/39 at 400, 34/39 at 600, 36/39 at 926. Both update 900 and the final checkpoint were fused,
  converted (Q8_0, markers set to user-defined) and probed: update 900 10/10 with thinking off and 10/10 on, the
  final checkpoint 8/10 off (2 no-call) and 10/10 on. Update 900 (`sft-v3-u900`) went to the Easy screens, same four
  arms and remedies as the first screens, n=1 each. All four FAIL, and no arm made one `edit` or `write` call
  (offered tools: read, bash, edit, write):
  - thinking off: 46 requests, 2 bash and 43 reads, `specs/mission.md` read 12 times, 0 tool errors;
  - thinking off + `guard/repeat-loops`: 10 requests, explored, ran `pytest tests` (no tests folder), then stopped;
  - thinking on: 113 requests, 71 bash and 40 reads, 56 errors; it ran `touch app.py`, so an empty file, then
    sent Python as bash commands (`import sys; print(sys.path)`);
  - thinking on + `guard/repeat-loops`: 28 requests, read `specs` (a folder) 6 times, 19 errors.
  Compared with the first screens, the command loops are shorter (off: 40 repeats of one command before, at most
  12 now) and errors in the thinking-off arm went from 92 to 0. Not changed: it never writes code. All the data
  doubled was the share it already had (edit and write 18% of taught calls), so the theory for the next step is
  the mix, not the amount. Leads, not rates.

- 2026-11-28: first Easy screens of the trained 1.5B (sft-v2b, Q8_0, llama-server `--jinja`, the teacher's harness
  shape, n=1 per arm, Easy held out from training). All four FAIL, no file created in any:
  - thinking off: 103 requests, 104 parsed calls, 92 errors; one command repeated 40 times;
  - thinking off + `guard/repeat-loops`: 358 requests, 355 calls, 325 errors; `uv run --version` 283 times. The
    guard blocked each fifth repeat, the model kept sending it: blocking does not redirect a 1.5B;
  - thinking on, with and without the guard: 8 to 10 sensible exploring steps (ls, AGENTS.md, pyproject, tests),
    then a turn holding only thinking, which ends the run.
  Format and switch hold under the real harness; the gap is acting (18% of the taught calls are edit or write,
  and the run trained on 1,400 of 5,104 examples). Leads, not rates.

- 2026-11-28: first trained 1.5B (`adapters_r1d_sft_v2`, 1,400 examples of `data_sft_v2`, 350 updates, 162 min,
  18.7 GB peak). Validation loss 3.05 to 0.90; marker rate 0/39 at step 0, 39/39 from update 50 on (one dip to
  14/39 at update 300, back to 39/39 at 350). `r1d/fuse.py` folds the LoRA and the row deltas into plain weights;
  the fused model picks the same next token as the wrapped one at 99.2% of 500 positions (the rest is bfloat16
  rounding of the folded weights).
- 2026-11-28: a serving bug, fixed in two places. llama-server returned HTTP 500 on the first call: it leaves
  control tokens out of the text its tool-call parser reads, and the converter types every `<｜...｜>` token as
  control, so `<｜tool▁sep｜>` vanished and the call read `functionbash`. The model had emitted the right token
  (151669). `add_tokens.py` now adds the nine markers as non-special (like `<think>`; token ids unchanged, so the
  training stands), and `r1d/gguf_markers.py` sets them to user-defined in the GGUF after conversion. Both shown
  red first.
- 2026-11-28: proof step 1, a probe (10 one-line requests, 3 tools, temperature 0.6, llama-server `--jinja`):
  parsed tool calls base 0/10 with thinking on and 0/10 off (about 1,040 tokens of prose per request; the stock
  template has no off switch); trained 10/10 on (687 completion tokens in all) and 10/10 off (234). The format is
  learnt and the switch is obeyed. The arguments show weak judgement (`mkdir -p` for "create hello.py", a made-up
  path), which is what the harness screens measure next. n=10 is a lead.

- 2026-11-28: Mellum switch-training timing test (8 examples, LoRA on 16 layers, 6-bit base): one update at
  20.5 GB in 0.5 min, the next at 92 GB peak (swapping on a 48 GB Mac) and 15 min. A long example does not fit
  Mellum in one pass; the earlier Mellum tunes used 2,048-token chunks. Mellum's switch set is capped at 8,192
  tokens (most off-mode examples fit; median about 4,000) and re-timed before the real run. Its marker rate was
  already 5/5 at step 0: Mellum calls tools after an empty think block on single steps, it fails over whole runs,
  so Mellum's switch is judged on harness runs with `--thinking off`, not on the marker rate.

- 2026-11-28: thinking switch added (ADR 0012). Two more tokens, `<｜think▁on｜>` and `<｜think▁off｜>`, at 151674
  and 151675; the template names the mode at the start of each generated turn, and `enable_thinking: false` (what
  Pi sends for `--thinking off`) gives an empty thinking block. The builder writes every teacher step in both
  modes. Rebuilt as `hf-tooltokens-v2`; llama.cpp reads all 11 new tokens as single tokens and switches mode
  from `chat_template_kwargs`. Mellum's own untrained switch was obeyed but looped without thinking (ADR 0012).

- 2026-11-28: supervised set `learn/finetune/r1d/data_sft_v1` built (736825b6): 3,208 train / 369 valid
  examples (held out by run), 25.4M tokens, one per assistant step of a passing phase, failed calls skipped.
  3,058 end in a tool call. Median 7,619 tokens, longest 19,577. Its SOURCE.md has the command and output.
  While building it, real payloads turned out to send some content as a list of text parts; the template
  now accepts both (test shown red first).

- 2026-11-28: where the completion tokens go in `data_sft_v1` (train): 1,575,265 in all, of which thinking is
  1,252,885 (80%). 3,160 tool calls. JSON arguments cost +17% over the raw values for `write`, +19% for `bash`,
  about 0 for `edit`; the call markers, `function` and the code fence are 9 fixed tokens per call (about 2% of
  completion tokens); the tools preamble plus system prompt is 1,397 tokens, once per conversation and cached.
  So the template is not where the tokens go; thinking is. Two levers follow: shorter thinking, and capping
  tool results in the harness the way the training prompts were capped (400 + 200 characters), which Pi does
  not do at inference. JSON escaping inside written code is a correctness risk for a small model; judge it on
  the faulty-call types after training before changing the format.
- 2026-11-28: the GPU was cleared for this work by stopping a Tsunami evaluation on the Python training-task
  suite after 2 of 9 tasks (0/6 passed; base scored 5/27 on the whole suite, mix120 2/27). It was a scorecard
  fill-in, not a held-out test, and Tsunami's training was already finished.

## What would falsify this / Risks

- After training, llama-server returns no parsed tool calls, or the Easy screen stays at its baseline: the
  tokens were added but not learned.
- Plain prompts change noticeably: freezing the old rows was not enough to protect the rest of the model.
- The supervised data is Mellum's thinking style; a 1.5B model may copy the format without the judgement.
- Mellum's traces run to 41,000 tokens; a 1.5B model may handle the context poorly whatever it learns.

## 2026-12-08 - u900-t8 started with an OpenCodeReasoning cut

Andre chose to add the OpenCodeReasoning cut to t8 rather than run t8 as prepared.

- **Data** - all of `data_ct3_b1_sq` (1,326 rows), 300 of `data_create_b2_sq` and 2,000 of `data_ocr_b1`: 3,626 rows,
  17.0M tokens. The 2,000 OCR rows carry about 8.7M tokens, as much again as the agentic rows, so neither half drowns the other.
- **Eval** - a new `--eval-skip` flag (test first, red then green) keeps the 784 OCR valid rows out of the 40-row eval sample.
  Without it most of the sample would be OCR rows with no tool calls, so val loss and the marker check would stop comparing with t7sq.
- **Cost** - at t7sq's 38,500 tokens a minute the training takes about 7.5 hours, then the quote probe and the basic check.
- **What it can't tell us** - if the zero tasks move, we won't know whether the ct3 rows or the reasoning rows moved them.
  Andre accepted that to test the bigger-data direction sooner. This is a theory until the basic check runs: more solved
  problems with full reasoning may fix the wrong-logic failures (23 of 36 on the zero tasks in t7sq).

## 2026-12-08 - testing t8 on what it trained on

Andre asked to test t8 against its training material as well as the basic check. Two checks, queued behind the basic
check (`learn/finetune/out/trained-t8.sh`, local), each run on t8 and then on t7sq as the before:

- **Held-out OpenCodeReasoning** - `r1d/ocr_eval.py` sends 100 problems from `data_ocr_b1`'s valid split (never
  trained on) exactly as rendered for training, runs the answer's last Python block on the statement's samples and
  counts a problem solved when every output matches. Only problems the teacher's own answer solves are used, and none
  that accept any valid answer: 267 of 392 qualify (the teacher fails its samples on 33, 75 accept any answer, 17 have
  no samples). Thinking on and off, temperature 0.6.
- **create-train-3** - the ct3 rows' own suite, 20 tasks, repeat 1, with `check/spec-clauses` as the teacher ran it.
  The teacher passed the hidden tests on 36 of 60 runs.

## 2026-12-09 - t8 results: the reasoning rows took, the agentic rows did not

- **Basic check** - 18 of 96 (plain on 3, off 7; with the unit on 4, off 4) against t7sq 19 and t7cl 29. By task:
  chunk 9, clamp 4, median 4, unique 1, and initials, runlength, temperature and roman 0. The zero tasks stay at 0.
- **Quote probe** - nested quote 11/20 (t7sq 18), docstring 4/20 (t7sq 11): part of t7sq's string gain is gone.
- **Held-out OpenCodeReasoning, 100 problems** - thinking on: t8 solved 18 against t7sq's 5 (with code 58 against 16;
  42 and 35 hit the 16k cap). Thinking off: t8 10 against t7sq's 0 - t7sq ran to the 4,096-token cap on 99 of 100
  without code, so part of the off gain is t8 learning to answer at all in that mode.
- **create-train-3, repeat 1** - 0 of 20 hidden tests for both models in both modes, though t8 trained on all 36
  passing teacher runs of these tasks (the teacher passed 36 of 60). Final modules, t8 on/off: does not parse 6/12,
  stub left 5/0, no module 2/0, parses but wrong 7/8; t7sq on/off: 7/12, 1/0, 5/0, 7/8. Two collection errors per arm
  are import errors from a module that does not parse, so the grading path works, as it did for the teacher.

Measured: 2,000 reasoning rows moved one-shot problem solving on held-out problems of the same kind, 5 to 18 of 100.
The same run's 1,326 ct3 rows did not move the ct3 tasks themselves, and 12 of 20 thinking-off modules do not parse.
Theory, untested: the agentic gap is not missing knowledge of the tasks but carrying a solution through tool calls
intact - the string escaping inside a write call - which the one-shot rows never exercise.

## 2026-12-09 - u900-t9: more reasoning rows

Andre chose more reasoning rows over the strings in write calls. t9 resumes from t8 on 4,000 OpenCodeReasoning rows
t8 never saw (`data_ocr_b1@2000:4000`, a new `dir@S:N` source form that skips the rows an earlier run with the same
seed took) and 300 rows each of `data_clauses_b1_sq` and `data_create_b2_sq` as tool-call replay: 4,600 rows,
19.8M tokens, 1,150 updates. Then the quote probe, the basic check, the held-out OCR check (same 100 problems) and
create-train-3, all against t8. The question: does twice the reasoning data move held-out problems past 18 of 100,
and does any of it reach the basic check's zero tasks.

## 2026-12-10 - t9 results: twice the reasoning rows, no movement

Training ran 22:20 on 2026-12-09, 1,150 updates, peak 35.7 GB. The val loss rose from 0.462 to about 0.51 by update
250 and came back to 0.488 at the end; the 40 eval rows are tool-call replay rows only (the OCR set is skipped), so
it does not compare with t8's 0.413. Marker 36 of 36.

- **Quote probe** (20 each, t8 in brackets) - nested quotes 16 (11), docstrings 0 (4), empty strings 20 (20), empty
  single quotes 20 (18), string literals 19 (19). Every docstring failure still closes the string early or invents
  syntax (`def __doc__:`).
- **Basic check** - 19 of 96 (t8 18). Plain on 5, plain off 5, clauses on 6, clauses off 3. By task: chunk 7,
  clamp 8, median 3, roman 1; initials, runlength, temperature and unique 0.
- **Held-out OCR, same 100 problems** - thinking on 19 (t8 18), 54 hit the 16k cap (t8 42); thinking off 8 (t8 10),
  code on all 100.
- **create-train-3** - 0 of 20 in both modes, as t8.

Measured: 4,000 more reasoning rows on top of t8 moved nothing - every check is within a couple of runs of t8, and
the docstring probe dropped to 0. The one-shot gain from t7sq to t8 (5 to 18) did not repeat at twice the data.
Theory, untested: t8 took what this data teaches at this size, and the next gain sits in the tool-call path (strings
inside write calls), not in more reasoning rows.

## 2026-12-10 - t9 pathology census: files that do not parse lead

Andre asked for the biggest pathology before the next run. Every t9 session (96 basic check + 40 create-train-3 = 136,
19 passed) was classified from its run record, trace and final workspace (scripts in the session scratchpad).

- **A file that does not parse - 65 of 117 failed sessions (56%).** 42 sessions break their own test file, 33 the
  module. By kind, over 75 broken files: broken string 31 (test 18, module 13), other syntax 20 (often a literal
  `\n` written into the file), JSON brace leaked into code 9 (`return x}`), indentation 6, brackets 5, tool-call
  tokens written into the file 4. All of these are text carried through a write or edit call's JSON string.
- **The loop it causes.** 47 failed sessions end on a pytest collection error, 39 of them a SyntaxError, and never see
  a failing assertion. Failed sessions make a median of 111 tool calls and 4 edits, and repeat one exact call a
  median of 29 times (`pytest -v` in 38 sessions). After a red pytest the next call is a read 1,239 times, a different
  bash 649, the same pytest 626, and an edit 81.
- **Parses but wrong logic** - 56 sessions by the module alone; once a broken test file is counted, about 52 remain.
- **Stub left** 22, **no module written** 6, **own tests green while hidden red** 3.
- **Teacher data:** the replay sets hold few rows after a red test - 80 of 3,762 (clauses), 60 of 2,618 (create),
  88 of 1,326 (ct3) - and none that repair a file that does not parse.

Measured: the biggest single pathology is a file broken in transit through the tool call, and it blinds the test
loop. Theory, untested: rows that show the real parse error and the one-line repair would teach the recovery the
data never shows, where earlier runs (quote rebalance, escape tokens, single quotes) only tried to prevent the break.

## 2026-12-15 - t10: repair rows cut broken files and start a read loop

t10 resumed from t9 on the 310 broken-file take-over rows (`data_takeover_broken_b1`), the 270 synthetic repairs
(`data_synth_breaks_b1`), 600 tool-call replay rows and 500 fresh reasoning rows: 1,680 rows, 8.6M tokens, val 0.446.
The take-over batch behind it (240 t9 sessions, 91 taken over, 33 passed) also showed a harness hole: a workspace under
`runs/` let one session commit to and push this repo. Reverted (`e6007f76`), and the harness now fences git and npm.

- **Quote probe** - docstrings 2/20 (t9 0), nested 19/20 (t9 16), empty, empty single and literals 20/20.
- **Basic check 11/96 (t9 19).** Thinking on 11 (plain 7, clauses 4; t9 5 + 6), thinking off 0 (t9 5 + 3).
- **Broken files, basic check** - sessions with any parse error: on 29 (t9 24), off 9 (t9 22); failed sessions ending
  on one: on 4 (t9 6), off 5 (t9 14).
- **The new failure, thinking off:** a median of 313 and 269 calls (t9 118 and 151), nearly all reads of the same
  file - one clamp session read its test file 884 times in 948 calls. 24,436 of 29,387 off calls were reads.
- **Held-out OCR** - on 18/100 (t9 19), off 7/100 (t9 8). **create-train-3** - 0/20 both modes.

Measured: thinking off now breaks far fewer files and then loops on reads instead of finishing; thinking on is flat.
Theory, untested: 210 of the 310 take-over rows teach a read as the step after a red pytest, so the student learned
"read after red" without the edit that follows it; rows cut to the repairing edit, or a read-repeat cap, would test it.

## 2026-12-16 - t10 read cap: half the reads, same loop

Screened t10 thinking off on the basic check (plain and clauses, repeat 3) with `nudge/unchanged-read` on top of the
basic-check set. A read of a whole file that hasn't changed since the last read returns a note instead of its text.
Runs: `runs/2026-12-16-basic-check-t10-unchanged-read/`.

| t10 thinking off | plain | plain + note | clauses | clauses + note |
|---|---|---|---|---|
| Passed | 0/24 | 0/24 | 0/24 | 1/24 |
| Median calls | 312.5 | 227 | 268.5 | 210.5 |
| Reads, all sessions | 6,214 | 3,486 | 6,002 | 3,505 |
| Median reads of the most-read file | 227.5 | 146.5 | 192 | 141.5 |
| Median edits | 18 | 15 | 14.5 | 16 |
| Notes returned | - | 2,990 | - | 3,168 |
| Call after a note: read / bash / edit+write | - | 1,949 / 772 / 254 | - | 2,254 / 597 / 300 |

Measured: the note roughly halves the reads but the student reads again after two notes in three, and edits don't
rise, so the loop survives - the same result as the t5 screen on 2026-12-04. Capping reads at the harness treats the
symptom; the next step is the data, take-over rows cut so the step after a red test is the repairing edit.

## 2026-12-17 - t11: repeat reads cut from the rows, loop gone

t11 is t10's mix with `data_takeover_broken_b2` in place of b1: the same take-overs with every teacher step that only
re-read a file already in the context cut (`build_sft.py --drop-repeat-reads`), 102 rows where b1 had 310, and read-
first rows 2 where b1 had 210. Resumed from t9; 1,472 rows, 5.6M tokens, val 0.457, marker 37/37.

- **Quote probe** - docstrings 19/20 (t10 2, t9 0), nested 17/20 (t10 19), literals 17/20 (t10 20), empty and empty
  single 20/20.
- **Basic check 19/96 (t10 11, t9 19).** Thinking on 12 (plain 6, clauses 6), off 7 (plain 3, clauses 4; t10 0).
- **The read loop, thinking off:** median calls 135 and 181.5 (t10 312.5 and 268.5), reads 1,520 and 2,008 (t10 6,214
  and 6,002), median edits 45 and 58 (t10 18 and 14.5).
- **Broken files** - sessions with a parse error in any tool result (one regex over all three, so not the counts in the
  t9/t10 sections): off t9 20, t10 8, t11 20; on t9 24, t10 29, t11 23.
- **Held-out OCR** - on 18/100, off 9/100 (t10 18 and 7). **create-train-3** - 0/20 both modes.

Measured: cutting the repeat reads from the rows removed the loop the harness note could not, and brought thinking off
back to t9's level with edits taking the reads' place. The broken files t10 had cut came back with it, so t11 ties t9
and the best is still t7cl at 29/96. Theory, untested: b1's long rows carried the repair lesson in volume (3.4M tokens
against b2's 0.47M); more take-over sessions cut the b2 way would test whether the repair lesson returns without the loop.

## 2026-12-17 - teacher replay: the lab Qwen against Mellum at b1's take-over moments

Mellum is no longer served on the lab, so take-over batch b2 (`out/takeover-broken-b2.sh`, student t11, three sessions
at once) uses the lab's `qwen3.8-flash-next-iq3_xxs`. `r1d/teacher_replay.py` checks the swap offline: for each b1
take-over it rebuilds the Python files from the conversation the teacher was handed, gives that moment to the candidate,
serves its reads and applies its edits, and stops at its first bash. A repair is every broken file compiling at that
point; Mellum's recorded calls are scored the same way. One sample per moment, 86 moments that rebuilt.

| At b1's moments | Mellum (recorded) | Qwen, session's mode | Qwen, thinking off |
|---|---|---|---|
| Thinking-on moments (47) | 30 | 10 | 22 |
| Thinking-off moments (39) | 14 | 25 | 25 |
| Reads before the first change | 115 (all 86) | 39 (all 86) | 2 (the 47 on) |

Measured: with thinking on, Qwen reads first and stops at a test run before changing anything; with thinking off it
repairs as often as Mellum overall (47 of 86 against 44) and almost never reads first. The score is a proxy: a teacher
that runs the tests first to see the error is scored as failing, and the hidden grade still gates every row.

b2 restarted at 09:16 with `TAKEOVER_THINKING=off` (`takeover.ts` now turns the teacher's thinking off once it takes
over). The first 40 minutes, run in the session's mode, are kept in `runs/2026-12-17-takeover-broken-b2-session-thinking`
(42 sessions, 15 take-overs) and won't be built into rows. b2's rows will be built with `build_sft.py --modes off`, since a
teacher that answered with thinking off has no thinking to teach in the on mode.

## 2026-12-17 - b2: the teacher loops with thinking off, so a repeat cap

b2 ran at about 36 sessions an hour, not the 63 the first 40 minutes suggested. Stopped at 12:15 after 108 sessions
(kept in `runs/2026-12-17-takeover-broken-b2-loops`): 40 of its 53 take-over sessions passed, against 33 in 91 for b1,
but 11 of the 53 had the teacher repeat one call 25 to 586 times, 10 of them to the 1,200 s deadline. The worst ran
`find . -name "*.md"` 586 times; another ran one `python3 -c` split 222 times. The 11 used about 3¼ hours of slot time.
One other session made 6 teacher requests at about 3 minutes each, a lab under load, not a pattern.

Five of the looping sessions passed. Two fixes, both test-first:

- **`takeover.ts`:** once the teacher has taken over, the same call a third time (`TAKEOVER_REPEAT_CAP`, default 3)
  with no write or edit between is blocked, logged as `repeat-cap`, and the session ends.
- **`build_sft.py`:** `teacher_loops` skips any segment where a taught call repeats three times with no write or edit
  between (`teacher-loop-run-skipped`), a backstop for runs made without the cap.

A dry build of the stopped run gave 161 rows; none came from the 5 looping passes (2 caught by the filter, 3 already
dropped as misaligned after compaction). b2 restarted at 12:20 with the cap.

## 2026-12-17 - b2 again: a busy lab, and local Mellum with thinking off as the teacher

b2 restarted at 12:20 with the repeat cap. The cap fired 3 times and no session looped to the deadline, but the lab
Qwen's two slots were held by two other conversations of about 45k and 51k tokens. A teacher request took 2 to 11
minutes (a 15-token probe took 3 min 20 s), so b2 ran 58 sessions in four hours and take-over passes fell to 14 of 31
(6 sessions cut off at the deadline). Stopped at 16:15; kept in `runs/2026-12-17-takeover-broken-b2-cap-busy-lab`.

To get a teacher off the shared lab, the base Mellum Q4 was served on this Mac (`llama-server -np 1 -c 65536`, port
8001) and replayed on b1's 86 broken-file moments with `REPLAY_THINKING=off`. Requests took about 4 s. A first try
crashed on a 500: llama-server refuses a reply whose tool call is not JSON, so `teacher_replay.py` now counts that as
the candidate's miss (test first). The full replay had no such reply.

| Moments | Mellum recorded (lab, session's mode) | Qwen, thinking off | Mellum local Q4, thinking off |
|---|---|---|---|
| Thinking-on (47) | 30 | 22 | 13 |
| Thinking-off (39) | 14 | 25 | 19 |
| All 86 | 44 | 47 | 32 |
| Reads before the first change | 115 | 2 (on 47) | 81 |

Measured: Mellum with thinking off repairs least of the three and still reads first (77 of 86 first calls are a
read). Thinking off is what made Qwen a good teacher; it doesn't do the same for Mellum. Local Mellum in the session's
mode is not measured yet, so whether the Q4 here matches the recorded 44 is open.

Local Mellum Q4 in the session's mode (no `REPLAY_THINKING`), same 86 moments, 16:30-17:30:

| Moments | Mellum recorded (lab) | Mellum local, session's mode | Mellum local, thinking off | Qwen, thinking off |
|---|---|---|---|---|
| Thinking-on (47) | 30 | 22 | 13 | 22 |
| Thinking-off (39) | 14 | 19 | 19 | 25 |
| All 86 | 44 | 41 | 32 | 47 |
| Reads before the first change | 115 | 105 | 81 | 2 (on 47) |

3 of the 86 replies were tool calls the server could not parse, counted as misses. One replay per arm at temperature
0.6, so a gap of 3 (41 against 44, 44 against 47) is a screen, not a ranking. Local Mellum in the session's mode is
close to the recorded lab Mellum and reads first just as much (78 of 86 first calls); thinking off costs it 9 on the
thinking-on moments.

## 2026-12-18 - b2 on local Mellum, and the b3 rows

b2 ran from 2026-12-17 19:02 to 2026-12-18 08:25 with local Mellum Q4 (llama.cpp :8001, one slot) as the teacher in
the session's mode and the repeat cap at 3: 360 sessions, about 25 an hour against the busy lab's 15.

| Wave | Take-overs passed | Student alone passed | Repeat cap | Deadline |
|---|---|---|---|---|
| Thinking on (180) | 48 of 95 | 10 of 85 | 6 | 14 |
| Thinking off (180) | 28 of 103 | 23 of 77 | 65 | 16 |

Measured: with thinking off, Mellum repeats itself far more (65 caps against 6) and its take-overs pass about half as
often, the same direction as the thinking-off replay (32 of 86 against 41). Failing sessions took 13.6 of the 18.7
session-hours in the thinking-on wave and 14.3 of 16.7 in the thinking-off wave.

The passing take-overs built into `r1d/data_takeover_broken_b3`: 476 rows (train 426, valid 50, 2.4M tokens), with
repeat reads cut (115 steps). First call per row: bash 194, edit 146, text only 62, write 46, read 16, scaffold 12.
No passing run was skipped as a loop. See the folder's SOURCE.md.
