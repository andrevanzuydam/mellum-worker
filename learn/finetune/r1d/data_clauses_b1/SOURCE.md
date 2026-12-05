# data_clauses_b1: whole teacher runs on create-train and create-train-2, with tool/scaffold and check/spec-clauses on

Built 2026-12-05 with:

    uv run --no-project --with jinja2 --with tokenizers python r1d/build_sft.py \
        --source-all-phases ../../runs/2026-12-05-teacher-clauses --format deepseek \
        --tokenizer ~/models/r1d-1.5b/hf-tooltokens-v3 --out r1d/data_clauses_b1

- **Why:** the u900-t6dw basic check failed mostly on dropped spec clauses: a module that builds the first clause
  of the spec and loses a later one (`unique` without `key=`, `median` sorting the caller's list, the initials
  format), with the student's own tests never naming the dropped clause. The untouched base model makes the same
  misses when asked for the module in one reply (31/64 thinking on, 14/64 off). These rows show the teacher being
  sent back by `check/spec-clauses` and testing the clauses it skipped.
- **Source:** one teacher batch (lab Mellum, the baseline-worker shape plus `tool/scaffold,check/spec-clauses`,
  set with `SUITES="suites/create-train suites/create-train-2" EXTRA="tool/scaffold,check/spec-clauses"
  r1d/teacher_batch.sh 2026-12-05-teacher-clauses 3 4`), 3 runs a task, 65 minutes:
  - `runs/2026-12-05-teacher-clauses`: 106 of 120 passed (create-train 57/60, create-train-2 49/60; ct2-brackets,
    ct2-csvrow and ct2-wrap 0 of 3). The unit sent the teacher back in 86 sessions. Calls: bash 1,230, read 804,
    edit 521, write 157, scaffold 77.
  Only passing runs give rows. The basic check is held out (`build_sft.held_out`); none of these tasks is in it.
- **Gates:** as `build_sft.py` (failed steps, calls whose Python does not parse, and calls with empty arguments
  are not taught; 6 segments that did not align are dropped).
- **What the unit adds:** 1,396 of the 4,110 rows (698 a mode) come after a `check/spec-clauses` message, from 77
  sessions. The message is a user turn after the teacher has already said it is finished. Right after it, the
  teacher's first call was read 118 times, bash 60, edit 18, text 16 (of 212, both modes); 168 rows after a
  message write or edit a file under `tests/`.
- **Caution:** these rows teach the student to answer the unit's message, so they fit runs with
  `check/spec-clauses` on. The rows before each message still teach finishing with an incomplete test, as every
  earlier set does. Whether the clause rows carry over to runs without the unit is a theory until a round is
  trained and screened both ways.

Build output:

    examples: {'failed-step-skipped': 105, 'bad-python-skipped': 5, 'no-arguments-skipped': 9, 'ok': 4110, 'misaligned': 6}
    train 3762 examples, 15249605 tokens
    valid 348 examples, 1644558 tokens
