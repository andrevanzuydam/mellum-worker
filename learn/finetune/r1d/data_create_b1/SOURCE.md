# data_create_b1: whole teacher runs on create-train, tasks that start by creating the module they name

Built 2026-12-03 with:

    uv run --no-project --with jinja2 --with tokenizers python r1d/build_sft.py \
        --source-all-phases ../../runs/2026-12-03-teacher-create --format deepseek \
        --tokenizer ~/models/r1d-1.5b/hf-tooltokens-v3 --out r1d/data_create_b1

- **Why:** u900-t3's data writes a new non-test module in 24 of 4,962 steps, and on the basic check the student
  tries `edit` on a file that does not exist and almost never calls `write`. These rows teach that step.
- **Source:** teacher batch `runs/2026-12-03-teacher-create` (lab Mellum, baseline-worker shape): the 20
  `suites/create-train` tasks, 3 runs each. 56 of 60 passed the hidden tests and quality checks; only passing
  runs give rows. The basic check is held out (`build_sft.held_out`) and none of these tasks is in it.
- **Gates:** as `build_sft.py` (failed steps, calls whose Python does not parse, and calls with empty arguments
  are not taught).

Build output:

    examples: {'failed-step-skipped': 39, 'bad-python-skipped': 2, 'no-arguments-skipped': 1, 'ok': 1230}
    train 1122 examples, 3405569 tokens
    valid 108 examples, 302420 tokens

561 teacher steps x 2 modes. First call per step: bash 246 (44%), read 137 (24%), write 98 (17%), edit 29 (5%),
text only 51 (9%). 47 steps write a new non-test module and 47 a new test file; the median number of calls
before the first module write is 4.
