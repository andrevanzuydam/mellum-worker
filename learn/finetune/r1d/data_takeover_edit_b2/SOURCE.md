# data_takeover_edit_b2: the teacher finishing edits that takeover-t1 started

Built 2026-11-30 with:

    uv run --no-project --with jinja2 --with tokenizers python r1d/build_sft.py \
        --source-all-phases ../../runs/2026-11-30-takeover-edit-b2 --teacher mellum --format deepseek \
        --tokenizer ~/models/r1d-1.5b/hf-tooltokens-v3 --out r1d/data_takeover_edit_b2

- **Source:** take-over batch `runs/2026-11-30-takeover-edit-b2`, one run per exercise in
  `learn/code/suites/edit-train` (171 exercises: the 105 from edit-b1 plus 66 new ones). The student was
  takeover-t1, not sft-v3-u900. `TAKEOVER_LOOKS=4`. A failed edit or write is now a take-over point
  (`change-failed`), so the teacher's recovery from the student's own miss is in the data.
- **Runs:** 171. 147 passed hidden tests and quality. By kind: find 23/32, import 28/30, inline 29/31,
  line 35/40, rename 8/8, stub 24/30. The take-over points were not logged for this batch (no `TAKEOVER_LOG`).
- **Gates and row format:** as in `data_takeover_b1`.

Build output:

    examples: {'student-step-not-taught': 601, 'failed-step-skipped': 55, 'bad-python-skipped': 1, 'ok': 2866,
               'takeover-run-not-passed': 24}
    train 2588 examples, 10098082 tokens
    valid 278 examples, 1097377 tokens

First call per training row: bash 1,088 (42%), read 820 (31%), edit 386 (14%), text only 266 (10%), write 28 (1%).

The largest train file is 43 MB, under the 45 MB limit.

## Correction 2026-12-02: empty calls removed

92 of 2866 rows taught a call with empty `{}` arguments. The teacher's JSON did not parse, so Pi
rejected the call ("Invalid arguments") before it ran, and no tool result marked the step failed. `build_sft.py` now
skips such a step (`calls_with_no_arguments`, counted as `no-arguments-skipped`). These rows were removed in place;
a rebuild of `data_takeover_b1` with the gate gave exactly the same rows as the filter.
