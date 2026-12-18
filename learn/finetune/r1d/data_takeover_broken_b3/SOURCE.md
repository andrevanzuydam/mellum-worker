# data_takeover_broken_b3: b2's broken-file take-overs, local Mellum as the teacher

Built 2026-12-18 with:

    uv run --no-project --with jinja2 --with 'tokenizers<1' python r1d/build_sft.py \
        --source-all-phases ../../runs/2026-12-17-takeover-broken-b2 --teacher mellum-q4 --format deepseek \
        --drop-repeat-reads --tokenizer ~/models/r1d-1.5b/hf-tooltokens-v3 --out r1d/data_takeover_broken_b3

- **Source:** take-over batch b2 (`runs/2026-12-17-takeover-broken-b2`, run by `out/takeover-broken-b2.sh`), 2026-12-17
  19:02 to 2026-12-18 08:25. The student is u900-t11 (Q8, llama.cpp :8091) on create-train, -2 and -3, both thinking
  modes, repeat 3: 360 sessions. The teacher takes over at a broken-file point only (`TAKEOVER_POINTS=broken-file`).
- **Teacher:** base Mellum 2.1 12B Q4_K_M on this Mac (llama.cpp :8001, one slot), in the session's own thinking mode,
  temperature 0.6, top_k 20. The lab was busy and its Qwen took 2 to 11 minutes a request; the replay of b1's 86
  broken-file moments had this teacher repair 41 against Qwen's 47 with thinking off (research note, 2026-12-17).
- **Repeat cap:** `TAKEOVER_REPEAT_CAP=3` ends a session once the teacher makes one call three times with no change
  between; it fired 6 times with thinking on and 65 times with thinking off. `build_sft.py` also skips any run whose
  taught steps loop (`teacher_loops`); none of the passing runs did.
- **Sessions:** thinking on 180 (taken over 95, 48 of those passed; student alone 10 passed), thinking off 180 (taken
  over 103, 28 passed; student alone 23 passed). Only passing take-overs give rows.
- **The cut:** `--drop-repeat-reads`, as in `data_takeover_broken_b2`: 115 teacher steps that only re-read a file already
  in the context were cut.

Build output:

    examples: {'takeover-run-not-passed': 251, 'no-takeover': 33, 'misaligned': 46, 'student-step-not-taught': 435,
               'failed-step-skipped': 4, 'bad-python-skipped': 0, 'no-arguments-skipped': 1, 'repeat-read-cut': 115,
               'ok': 476}
    train 426 examples, 2232201 tokens
    valid 50 examples, 205973 tokens

First call per row: bash 194, edit 146, text only 62, write 46, read 16, scaffold 12. Rows with thinking in the
completion: 211 of 476.
