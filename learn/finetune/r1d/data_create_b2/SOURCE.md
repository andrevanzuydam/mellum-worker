# data_create_b2: whole teacher runs on create-train and create-train-2, with the scaffold tool on

Built 2026-12-04 with:

    uv run --no-project --with jinja2 --with tokenizers python r1d/build_sft.py \
        --source-all-phases ../../runs/2026-12-04-teacher-scaffold \
        --source-all-phases ../../runs/2026-12-04-teacher-ct2 --format deepseek \
        --tokenizer ~/models/r1d-1.5b/hf-tooltokens-v3 --out r1d/data_create_b2

- **Why:** u900-t4, trained on data_create_b1, made the named module in 8 of 8 basic-check sessions with thinking
  on and passed 4 of 8 (u900-t3: 0), but never called `tool/scaffold`, which lab Mellum used from its description
  alone. These rows show the teacher calling it, on the create-train tasks and on 20 bigger ones (two or three
  functions or a small class each, `suites/create-train-2`).
- **Source:** teacher batches (lab Mellum, the baseline-worker shape plus `tool/scaffold`, set with
  `EXTRA=tool/scaffold r1d/teacher_batch.sh`), 3 runs a task:
  - `runs/2026-12-04-teacher-scaffold`, the 20 create-train tasks: 54 of 60 passed; `scaffold` called in 42
    sessions; calls bash 293, read 201, edit 125, write 36, scaffold 42.
  - `runs/2026-12-04-teacher-ct2`, the 20 create-train-2 tasks: 51 of 60 passed (ct2-csvrow and ct2-wrap 0 of
    3); `scaffold` called in 32 sessions; calls bash 412, read 277, edit 142, write 81, scaffold 32.
  Only passing runs give rows. The basic check is held out (`build_sft.held_out`); none of these tasks is in it.
- **Gates:** as `build_sft.py` (failed steps, calls whose Python does not parse, and calls with empty arguments
  are not taught). Each session's own tool list goes into its rows, so `scaffold` is in the tools preamble.

Build output:

    examples: {'failed-step-skipped': 58, 'bad-python-skipped': 16, 'no-arguments-skipped': 18, 'ok': 2922}
    train 2618 examples, 9649596 tokens
    valid 304 examples, 1228854 tokens

1,309 teacher steps x 2 modes. First call per step: bash 543 (41%), read 362 (28%), edit 161 (12%), text only
104 (8%), write 75 (6%), scaffold 64 (5%).
