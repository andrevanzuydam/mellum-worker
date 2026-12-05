# What goes into the 1.5B's distillation

The single record of every source that feeds the student's training data, so any future run can be rebuilt or
extended. Add a row for every teacher batch before its data is used. Decisions: docs/adr/0005, 0009, 0010.

## Teacher

- **Model:** Mellum 2.1 (`/models/mellum`), served by vLLM on the lab box `nvidia-rtx4500` (192.168.88.99),
  reached at `http://192.168.88.99:11490/mellum/v1` (vLLM flags: `--reasoning-parser qwen3`,
  `--tool-call-parser hermes`, `--max-model-len 65536`, `--max-num-seqs 16`, fp8 KV cache).
- **Harness profile:** `learn/code/profile-lab` (same sampling as the llama.cpp Mellum profile: temperature 1.0,
  top-p 0.95, top-k 20).
- **Harness shape** (the student's inference shape, ADR 0009): `--arm vanilla --remedy
  "preset:baseline-worker,context/trim-tool-output,context/narrow-tools,prompt/think-briefly"`.

## Held out from all training

The AgentClinic family (`easy`, `medium`, `hard`, and Satyrn's `agentclinic-*`), the Python eval tasks
(`suites/py-features`), and every public benchmark (BFCL, EvalPlus, Aider).

## Training tasks

| Source | Tasks | Notes |
|---|---|---|
| `suites/py-features-train` | 12 | Python 3.14/3.15 features; the teacher lacks some APIs, so many runs fail but their successful calls still count |
| Satyrn self-host + `format_number` | 6 | converted into the git-ignored `learn/code/suites-local/satyrn-train` (no Satyrn content in this repo) with `uv run --no-project python ../finetune/satyrn_suites.py --tasks <satyrn-evals>/src/satyrn_evals/tasks --out suites-local/satyrn-train --only format_number --only selfhost-... --check`; `selfhost-preflight-quiet` and `selfhost-speed-probe` left out: their known-good fixes fail their own check (speed-probe's failure was hidden by the old substring grader, ADR 0011) |
| `suites/scratch-train` | 7 | build-from-scratch versions of 7 tools-train tasks: the module removed, a spec naming the file to create; built by its `make_suite.py`; each grader red without the module and green with the reference; for take-over runs (below) |
| `suites/create-train` | 20 | small tasks that start by creating the module the prompt names, the whole spec in the prompt (the step the student's data barely shows: 24 of 4,962 steps write a new module); functions unlike the held-out basic check's, the request worded four ways, none the basic check's; built by its `make_suite.py`, each grader red without the module and green with the reference |
| `suites/edit-train` | 105 | short editing exercises from tools-train tasks' finished code, six kinds: inline (one comparison, number, sign, boolean or `and`/`or`, 18), line (a statement or block dropped, 20), import (an import dropped, 19), stub (a whole function body to write, 21), rename (a public function renamed in the tests, the code to follow across files, 7), find (an inline bug, no visible test, a report made from the failing test's name, 20); each kept only where the grader goes green to red (and, for renames, the renamed code turns it green); except find, the grader's test sits in `tests/`; wordings our own, rotated per kind; built by its `make_suite.py` (11 tests in `learn/code/tests/test_edit_train.py`) |
| `suites/tools-train` | 24 | varied tool use in small stdlib projects, never AgentClinic; each proven by `py_features.py --root suites/tools-train check` (reference green, workaround red, base red) |

## Teacher batches

| Date | Run folder | Tasks | Repeats | Shape | Result |
|---|---|---|---|---|---|
| 2026-11-28 | `runs/2026-11-28-teacher-v2` | 24 tools-train + 12 py-features-train + 6 satyrn-train (speed-probe removed before its sessions started) | 3 | as above, 4 parallel, deadline 1,200 s | 126 sessions run, 46 passed: tools-train 42/72, Satyrn 3/18, py-features-train 1/39 (the teacher lacks the new APIs); 05:08 |
| 2026-11-28 | `runs/2026-11-28-takeover-b1` | 7 scratch-train (spec in `specs/` for all) | 3 | **take-over**: the student (sft-v3-u900, llama.cpp) runs until its first mistake, then Mellum (lab) answers in the same session (`r1d/takeover.ts`, profile `profile-r1d-takeover`); thinking on; 3 parallel | 21 runs; 19 taken over (2 never tripped a mistake point); 16 passed the hidden tests, 9 passed tests and quality checks (7 failed complexity or lint); 0 tool calls left inside thinking |
| 2026-11-29 | `runs/2026-11-29-takeover-b2` | 7 scratch-train, spec location and wording rotated | 6 | take-over, as b1 | 42 runs; 41 taken over; 12 passed tests and quality (sc-csv-dedupe and sc-safe-writer 0/6) |
| 2026-11-29 | `runs/2026-11-29-takeover-edit-b1` | 105 edit-train exercises (inline, line, import, stub, find, rename) | 1 | take-over, `TAKEOVER_LOOKS=4` | 105 taken over (the student finished none itself); 94 passed tests and quality: find 15/20, import 18/19, inline 17/18, line 19/20, rename 7/7, stub 18/21 |
| 2026-11-30 | `runs/2026-11-30-takeover-edit-b2` | 171 edit-train exercises (105 from b1 + 66 new) | 1 | take-over with takeover-t1 as the student; a failed edit or write is now a take-over point | 171 runs, 147 passed tests and quality: find 23/32, import 28/30, inline 29/31, line 35/40, rename 8/8, stub 24/30; 10:31 to 11:30 |
| 2026-12-03 | `runs/2026-12-03-teacher-create` | 20 create-train | 3 | full teacher runs, `SUITES=suites/create-train r1d/teacher_batch.sh 2026-12-03-teacher-create 3 4` (lab Mellum, baseline-worker shape); 13 minutes | 60 runs; 57 passed the hidden tests, 56 passed tests and quality (ct-duration, -fizzbuzz, -luhn and -palindrome 2/3); the named module made by `write` in 59, within the first 4 calls in 33; calls: bash 304, read 178, write 128 (19%, against 3.3% in the u900-t3 data), edit 80; 751 requests |
| 2026-12-04 | `runs/2026-12-04-teacher-scaffold` | 20 create-train | 3 | full teacher runs with `tool/scaffold`, `SUITES=suites/create-train EXTRA=tool/scaffold r1d/teacher_batch.sh 2026-12-04-teacher-scaffold 3 4`; 14 minutes | 60 runs; 54 passed; `scaffold` called in 42; calls: bash 293, read 201, edit 125, write 36, scaffold 42 |
| 2026-12-04 | `runs/2026-12-04-teacher-ct2` | 20 create-train-2 | 3 | full teacher runs with `tool/scaffold`, `SUITES=suites/create-train-2 EXTRA=tool/scaffold r1d/teacher_batch.sh 2026-12-04-teacher-ct2 3 4`; 21 minutes | 60 runs; 51 passed (ct2-csvrow and ct2-wrap 0/3); `scaffold` called in 32; calls: bash 412, read 277, edit 142, write 81, scaffold 32 |
| 2026-12-05 | `runs/2026-12-05-teacher-clauses` | 20 create-train + 20 create-train-2 | 3 | full teacher runs with `tool/scaffold` and `check/spec-clauses`, `SUITES="suites/create-train suites/create-train-2" EXTRA="tool/scaffold,check/spec-clauses" r1d/teacher_batch.sh 2026-12-05-teacher-clauses 3 4`; 65 minutes | 120 runs; 106 passed (create-train 57/60, create-train-2 49/60); the unit sent the teacher back in 86; calls: bash 1,230, read 804, edit 521, write 157, scaffold 77; data set `data_clauses_b1` (4,110 rows, 1,396 after a unit message) |
| 2026-11-28 | `runs/2026-11-28-teacher-smoke` | py3.14-zstd-bytes | 1 | as above | plumbing check: 19 requests, 17 calls, 2 errors; task failed (API unknown to the teacher) |

## Data sets built from it

| Set | Status | Notes |
|---|---|---|
| `data_create_b1` | current | create-train teacher runs, both modes: 1,122 train, 108 valid; 47 steps write a new module; see its SOURCE.md |
| `data_create_b2` | current | create-train and create-train-2 teacher runs with `tool/scaffold` on, both modes: 2,618 train, 304 valid; first call scaffold in 64 of 1,309 steps, write in 75; see its SOURCE.md |
| `data_takeover_b1` | current | the teacher's steps after each take-over, from the 9 runs that passed tests **and** quality, both modes: 356 train, 0 valid (9 runs, below the every-10th split); see its SOURCE.md |
| `data_takeover_b2` | current | as b1, from batch 2's 12 strict passes: 392 train, 16 valid; see its SOURCE.md |
| `data_takeover_edit_b1` | current | the teacher's steps on the 94 edit exercises that passed strictly: 1,786 train, 154 valid; edits are 13% of taught steps; see its SOURCE.md |
| `data_takeover_edit_b2` | current | the teacher's steps on edit-b2's 147 strict passes, takeover-t1 as the student: 2,588 train, 278 valid; edits are 14% of rows; see its SOURCE.md |
| `data_quotes_v1` | current | the 84 train rows (42 per mode) from the current sets whose tool call writes an escaped empty string, for the quote rebalance; see its SOURCE.md |
| `data_sft_v2` | current | from teacher-v2, both thinking modes, 5,104 train / 734 valid; see its SOURCE.md |
| `data_sft_v1` | **superseded** | tool results cut to 400 + 200 characters, unlike inference: 31% of examples act on a result seen only in part; also mostly AgentClinic (2,865 of 3,208), now held out |

## Training runs on these sets

| Date | Adapters | Start | Data | Settings | Result |
|---|---|---|---|---|---|
| 2026-11-29 | `adapters_r1d_takeover_t1` | `adapters_r1d_sft_v2_rest/0900` | `data_takeover_edit_b1` + `data_takeover_b1` + `data_takeover_b2` + 1,000 rows of `data_sft_v2` (replay) | `--repeat-calls edit,write --repeat-times 3` (applies to the replay rows too); 4,704 rows, 23.4M tokens; rank 8, lr 1e-4, accum 4; script `out/r1d-takeover-t1.sh` (local, not committed) | done, 1,176 updates; val loss 0.636 to 0.620, marker rate 38/38 at the end; fused as `takeover-t1-Q8_0.gguf`; edit check 0/4 but edits in every task; Easy 0/4 arms |
| 2026-11-30 | `adapters_r1d_takeover_t2` | `adapters_r1d_takeover_t1` (final) | `data_takeover_edit_b2` + 800 sampled rows of `data_sft_v2`, thinking-on rows only (`--modes on`) | no edit weighting; script `out/r1d-takeover-t2.sh` (local), 1,694 rows, 7.5M tokens | done, 423 updates; val loss 0.906 to 0.886 (best 0.875 at 300), marker rate 37/37; fused as `takeover-t2-Q8_0.gguf`; edit check 0/4; basic check 0/16 (t1 2/16 hidden tests, 1 strict; sft-v3-u900 0/16); Easy 0/4 arms |
| 2026-11-30 | `adapters_r1d_quotes_q1` | `adapters_r1d_takeover_t2` (final) | `data_quotes_v1` + 300 rows of `data_sft_v2` + 150 rows of `data_takeover_edit_b2` | `--repeat-match` on escaped empty strings, `--repeat-match-times 4`; 798 rows, 4.1M tokens; script `out/r1d-quotes-q1.sh` (local) | done, 199 updates; val loss 0.615 to 0.652, marker rate 38/38; fused as `quotes-q1-Q8_0.gguf`; quote probe empty string 9/20 (6 bad JSON), no gain on t2 8/20, plain string 14/20 (t2 17); basic check 0/16; not kept |
| 2026-11-30 | `adapters_r1d_u900_t3` | `adapters_r1d_sft_v2_rest/0900` | 1,200 rows of `data_takeover_edit_b2` + `data_takeover_b1` + `data_takeover_b2` + 600 rows of `data_sft_v2`, both modes | no edit/write weighting (t1 had 3x, the theory behind t1's broken empty strings); 2,548 rows, 13.2M tokens; script `out/r1d-u900-t3.sh` (local) | done, 637 updates, 5 h 35 min; val loss 0.690 to 0.684 (low 0.670 at 550), marker rate 38/38; fused as `u900-t3-Q8_0.gguf`; quote probe: empty string 15/20 (t1 0, u900 20), docstring 0/20 (11 bad JSON), plain string 19, no quotes 20; basic check thinking on 1/8 strict (unique) + median tests only, off 0/8 |
| 2026-12-01 | `adapters_r1d_u900_qt` | fresh LoRA on `hf-u900-quotes` (sft-v3-u900 fused, then `add_tokens.py --quotes`: escaped quotes as whole tokens, `\\"` keeps id 2105, `\\"\\"\\"` new at 151676) | as u900-t3 | as u900-t3, `--new-rows 12`; script `out/r1d-u900-qt.sh` (local) | stopped at update 0 (2026-12-01): superseded by u900-esc, which adds the other escapes |
| 2026-12-01 | `adapters_r1d_u900_esc` | fresh LoRA on `hf-u900-escapes` (sft-v3-u900 fused, then `add_tokens.py --escapes`: `\"`, `\\`, `\n`, `\t` keep their vocabulary ids as added tokens, `\"\"\"` new at 151676) | as u900-t3 | as u900-t3, `--new-rows 12`; script `out/r1d-u900-esc.sh` (local) | stopped at update 418 (2026-12-01): quote probe at 100/200/300/400 = 15/16/3/15, 20/17/3/20, 20/5/7/20, 17/7/2/16 against u900-t3's 20/15/0/19; empty strings became `"""` |
| 2026-12-01 | `adapters_r1d_u900_esc1` | fresh LoRA on `hf-u900-esc-single` (sft-v3-u900 fused, then `add_tokens.py --escapes-single`: `\"`, `\\`, `\n`, `\t` at their vocabulary ids, no triple token, no new row) | as u900-t3 | as u900-t3 (`--new-rows 11`); basic check on u900-t3's exact remedies; script `out/r1d-u900-esc1.sh` (local) | stopped 2026-12-02 at update 178 (val 0.670 @150). Quote probe @50 19/19/16/17, @100 16/12/4/18, @150 20/16/11/18. Basic check (fixed rig, one 32k slot per arm) @50 and @150: 0/8 on, 0/8 off; u900-t3 on the same rig also 0/8, 0/8 |
| 2026-12-03 | `adapters_r1d_u900_t4` | `adapters_r1d_u900_t3` (final) | `data_create_b1` + 300 rows of `data_sft_v2` + 300 of `data_takeover_edit_b2`, both modes | as u900-t3; 1,722 rows, 6.1M tokens; then the basic check on the edit-missing-file screen's remedies (`out/bc-t4.sh`); script `out/r1d-u900-t4.sh` (local) | stopped at update 250 of 430 (15:45) with no error in its log, cause not found; resumed from the update-200 checkpoint on the 922 examples it had not reached (`--start-example 800`, same seed) as `adapters_r1d_u900_t4r`, script `out/r1d-u900-t4-resume.sh` (local); val loss 0.538 at 0, 0.526 at 200, marker rate 39/39; resumed run val loss 0.517 at 230, marker rate 38/39. Basic check (`runs/2026-12-02-basic-check-t4`, n=1 a suite): thinking on 4/8, off 1/8 (u900-t3 0/8 and 0/8 on the same remedies); module created 8/8 on, 4/8 off; with `tool/scaffold` on, 2/8 and 1/8 and 0 scaffold calls |
| 2026-12-04 | `adapters_r1d_u900_t5` | `adapters_r1d_u900_t4r` (final) | `data_create_b2` + 300 rows of `data_create_b1` + 200 each of `data_sft_v2` and `data_takeover_edit_b2`, both modes | 3,318 rows, 12.5M tokens; then the basic check, repeat 3, u900-t4 and u900-t5 on the scaffold screen's remedies (`out/bc-t5.sh`); script `out/r1d-u900-t5.sh` (local) | val loss 0.616. Basic check, 24 a mode: t5 2/24 on, 4/24 off; t4 3/24, 2/24. Scaffold used in 42 of 48 t5 sessions (t4: 0); thinking off stalls re-reading files after the scaffold |
| 2026-12-05 | `adapters_r1d_u900_t6dw` | `adapters_r1d_u900_t5` (final) | 600 rows of `data_create_b2`, both modes, `--decision-weight 1.0`; control `adapters_r1d_u900_t6ct` the same with no weight | 150 updates; stub-fill probe (`out/fill_probe.py`) on checkpoints 50/100/final, then the basic check, repeat 3 (`out/bc-t6dw.sh`); scripts `out/r1d-t6dw.sh`, `out/r1d-t6ct.sh` (local) | val loss 0.530 (control 0.544). Fills of 112, final: off 45 (control 2, t5 3), on 1 (control 10, t5 13). Basic check: off 4/24, on 3/24; thinking off now always writes its module but fails on wrong logic and a repeated `python -c` bash loop |
