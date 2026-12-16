# data_takeover_broken_b2: the broken-file take-overs cut to the repair

Built 2026-12-16 with:

    uv run --no-project --with jinja2 --with 'tokenizers<1' python r1d/build_sft.py \
        --source-all-phases ../../runs/2026-12-10-takeover-broken-b1 --teacher mellum --format deepseek \
        --drop-repeat-reads --tokenizer ~/models/r1d-1.5b/hf-tooltokens-v3 --out r1d/data_takeover_broken_b2

- **Source:** the same take-over batch as `data_takeover_broken_b1` (`runs/2026-12-10-takeover-broken-b1`, 240
  sessions, 91 taken over, 33 passed hidden tests and quality). See that folder's SOURCE.md for the batch.
- **The cut:** `--drop-repeat-reads` removes each taught teacher step that only reads files already written or read
  earlier in the conversation, with its results, from the conversation itself. The step after it then follows the
  result the read came after, so the row after a red test shows the edit or the test run. 122 steps were cut.
- **Why:** t10 trained on b1, where 210 of 310 rows taught a read straight after a red result, and with thinking
  off it read the same file hundreds of times a session (research note, 2026-12-15 and 2026-12-16 sections).

Build output:

    examples: {'takeover-run-not-passed': 186, 'no-takeover': 21, 'misaligned': 25, 'student-step-not-taught': 96,
               'repeat-read-cut': 122, 'ok': 102}
    train 102 examples, 466948 tokens
    valid 0 examples, 0 tokens

First call per row (b1 in brackets): edit 34 (34), bash 52 (52), text only 14 (14), read 2 (210). The 36 b1 rows
over the 24,576-token budget now fit, since their repeat reads are gone.

`tokenizers` 1.0.0 dropped `Tokenizer.encode` from the Python API, so the build pins `tokenizers<1`.
