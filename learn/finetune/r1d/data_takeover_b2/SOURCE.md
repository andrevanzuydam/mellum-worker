# data_takeover_b2: batch 2 of the teacher's corrections at the student's own mistakes

Built 2026-11-29 with:

    uv run --no-project --with jinja2 --with tokenizers python r1d/build_sft.py \
        --source-all-phases ../../runs/2026-11-29-takeover-b2 --teacher mellum --format deepseek \
        --tokenizer ~/models/r1d-1.5b/hf-tooltokens-v3 --out r1d/data_takeover_b2

- **Source:** take-over batch `runs/2026-11-29-takeover-b2`: the same 7 `scratch-train` tasks as b1, 6 runs each,
  with the spec's location and the prompt wording rotated so no single phrasing is learnt. Method, gates and
  row format are as in `data_takeover_b1` (see its SOURCE.md).
- **Runs:** 42; 41 taken over; 12 passed hidden tests and quality checks. sc-csv-dedupe and sc-safe-writer
  passed none of 6, so they add no rows.

Build output:

    examples: {'student-step-not-taught': 60, 'failed-step-skipped': 34, 'bad-python-skipped': 0, 'ok': 408,
               'takeover-run-not-passed': 30}
    train 392 examples, 2664356 tokens
    valid 16 examples, 56206 tokens

204 teacher steps x 2 modes. First call per step: bash 111 (54%), read 45 (22%), write 20 (9%), edit 16 (7%),
text only 12 (5%).

## Correction 2026-12-02: empty calls removed

4 of 408 rows taught a call with empty `{}` arguments. The teacher's JSON did not parse, so Pi
rejected the call ("Invalid arguments") before it ran, and no tool result marked the step failed. `build_sft.py` now
skips such a step (`calls_with_no_arguments`, counted as `no-arguments-skipped`). These rows were removed in place;
a rebuild of `data_takeover_b1` with the gate gave exactly the same rows as the filter.
