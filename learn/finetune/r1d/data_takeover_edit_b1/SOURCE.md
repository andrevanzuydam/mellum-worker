# data_takeover_edit_b1: the teacher finishing small edits the student started

Built 2026-11-29 with:

    uv run --no-project --with jinja2 --with tokenizers python r1d/build_sft.py \
        --source-all-phases ../../runs/2026-11-29-takeover-edit-b1 --teacher mellum --format deepseek \
        --tokenizer ~/models/r1d-1.5b/hf-tooltokens-v3 --out r1d/data_takeover_edit_b1

- **Source:** take-over batch `runs/2026-11-29-takeover-edit-b1`, one run per exercise in
  `learn/code/suites/edit-train` (105 exercises, six kinds: inline change, missing line, missing import, stub
  to fill, find the bug from a failing-test report, rename across code and tests). Each exercise is working
  `tools-train` code with one verified change, checked red by its grader before use. `TAKEOVER_LOOKS=4`, so the
  teacher takes over after 4 looks with no change instead of 8.
- **Runs:** 105, all taken over: the student finished no edit on its own. 94 passed hidden tests and quality.
  By kind: find 15/20, import 18/19, inline 17/18, line 19/20, rename 7/7, stub 18/21.
- **Gates and row format:** as in `data_takeover_b1`.

Build output:

    examples: {'student-step-not-taught': 419, 'failed-step-skipped': 38, 'bad-python-skipped': 0, 'ok': 1940,
               'takeover-run-not-passed': 11}
    train 1786 examples, 6903220 tokens
    valid 154 examples, 576639 tokens

970 teacher steps x 2 modes. First call per step: bash 398 (41%), read 336 (34%), edit 128 (13%), text only 94
(9%), write 14 (1%). Even on edit exercises the edit is one step in eight, so training should weight edit
steps up rather than take the set as it is.

The train file is 35 MB, under the 45 MB limit.
