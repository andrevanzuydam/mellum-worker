# data_ct3_b1: whole teacher runs on create-train-3, the text-processing tasks, with tool/scaffold and check/spec-clauses on

Built 2026-12-06 with:

    uv run --no-project --with jinja2 --with tokenizers python r1d/build_sft.py \
        --source-all-phases ../../runs/2026-12-06-teacher-ct3 --format deepseek \
        --tokenizer ~/models/r1d-1.5b/hf-tooltokens-v3 --out r1d/data_ct3_b1

- **Why:** the basic check's three zero tasks (initials, runlength, temperature) have never passed in any round.
  Across 108 sessions they broke on a string that does not parse 34 times, wrong output 28 and a crash 19, and
  the base model passed them 1 of 48 when asked in one reply. The earlier sets hold few modules that read text by
  several rules or write it in an exact format. create-train-3 asks for that work (see its `make_suite.py`).
- **Source:** one teacher batch (lab Mellum, the baseline-worker shape plus `tool/scaffold,check/spec-clauses`,
  set with `SUITES=suites/create-train-3 EXTRA="tool/scaffold,check/spec-clauses"
  r1d/teacher_batch.sh 2026-12-06-teacher-ct3 3 4`), 3 runs a task, 93 minutes:
  - `runs/2026-12-06-teacher-ct3`: 36 of 60 passed the hidden tests, 14 of them the quality checks too. The other
    22 failed complexity only: a function over complexipy's cap of 10, mostly parsers that walk the text one
    character at a time (ct3-clock, -mask, -numwords and -query in all 3). 24 failed the tests, 20 of them on a
    single check, 13 on bad input that should raise. ct3-angle, -html, -ini, -money, -ranges and -version
    never passed the tests.
  - The unit sent the teacher back in 50 sessions. Calls: bash 1,017, read 672, edit 646, write 153, scaffold 43;
    2,674 requests.
  Rows come from the runs that passed the hidden tests, as `build_sft.py` does for every whole-run set; quality
  is not a gate here. The basic check is held out (`build_sft.held_out`); none of these tasks is in it.
- **Gates:** as `build_sft.py` (59 failed steps, 2 calls whose Python does not parse and 18 calls with empty
  arguments are not taught; 1 segment that did not align and 1 over budget are dropped). 1,611 rows: 1,326
  train, 285 valid.
- **Caution:** 882 of the 1,611 rows (802 train, 80 valid) come from the 22 runs that failed complexity, so most
  of this set teaches correct text code that is longer and more nested than the quality bar allows. The basic
  check grades the hidden tests only, so this does not lower its score, but a round trained on it may write more
  complex code. Andre chose on 2026-12-06 to train on all 36 runs, so the next round uses the whole set.
- **Also found:** one of the suite's own references, `parse_ini`, scores 15 on complexity. The references are only
  used to prove each grader, so no run is affected.
