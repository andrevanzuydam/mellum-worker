# data_takeover_broken_b1: the teacher repairing files t9 broke

Built 2026-12-15 with:

    uv run --no-project --with jinja2 --with tokenizers python r1d/build_sft.py \
        --source-all-phases ../../runs/2026-12-10-takeover-broken-b1 --teacher mellum --format deepseek \
        --tokenizer ~/models/r1d-1.5b/hf-tooltokens-v3 --out r1d/data_takeover_broken_b1

- **Source:** take-over batch `runs/2026-12-10-takeover-broken-b1` (`out/takeover-broken-b1.sh`, local).
  The student was u900-t9 on llama.cpp, the teacher `lab/mellum` on vLLM. create-train, create-train-2 and
  create-train-3, thinking on and off, repeat 2: 240 sessions. `TAKEOVER_POINTS=broken-file`, so the teacher
  took over only when pytest, ruff or python reported a file that does not parse.
- **Take-overs:** 91, of which 33 passed hidden tests and quality:

  | Suite | On: taken / passed | Off: taken / passed |
  |---|---|---|
  | create-train | 13 / 10 | 12 / 5 |
  | create-train-2 | 17 / 13 | 11 / 3 |
  | create-train-3 | 20 / 2 | 18 / 0 |

- **Gates and row format:** as in `data_takeover_b1`; only the teacher's steps after the switch are taught.
- **Git:** one session in this batch committed to and pushed this repo (`1441eba6`, reverted); the harness
  now fences git and npm inside the run. No row carries a git command.

Build output:

    examples: {'takeover-run-not-passed': 186, 'no-takeover': 21, 'misaligned': 25, 'student-step-not-taught': 96,
               'ok': 310, 'over-budget': 36}
    train 310 examples, 3412014 tokens
    valid 0 examples, 0 tokens

First call per row: read 210, bash 52, edit 34, text only 14.

A first build with `--teacher lab/mellum` produced no rows: the trace records the teacher's model as `mellum`.
