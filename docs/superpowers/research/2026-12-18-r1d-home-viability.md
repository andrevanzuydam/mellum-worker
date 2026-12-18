# r1d as a home assistant on a Raspberry Pi: a first screen (2026-12-18)

Question: could the r1d student (u900-t11) answer plain questions and drive home tools on a small board like a
Raspberry Pi? A screen, not a decision: one quantisation, one tool set, 3 samples a prompt, run on this Mac.

## Size and speed

- **Q4_K_M of t11:** 1.04 GiB (`~/models/r1d-1.5b/gguf/u900-t11-Q4_K_M.gguf`, quantised from an f16 export of
  `hf-u900-t11`). The CPU-only server (`-ngl 0 -t 4 -c 8192 -np 1`) held 985 MB resident.
- **llama-bench, CPU, 4 threads** (t12 training on the GPU at the same time): prompt 42 tok/s, generation 21 tok/s.
  A Pi 5 has far less memory bandwidth, so this is a ceiling; a run on a Pi would settle the real figure.
- **Cache:** about 28 KB a token from the model's shape (28 layers, 2 KV heads of 128, f16), so 8k of context is
  about 0.23 GB. Arithmetic, not measured on a Pi.

## Questions and home tools

`learn/finetune/r1d/home_probe.py`: 8 plain questions with a checkable answer, and 10 home requests against a Home
Assistant-shaped tool set (`turn_on`, `turn_off`, `set_temperature`, `get_state`) over five named devices, two of which
need no call. Each prompt 3 times, temperature 0.6.

| Set | Thinking off | Thinking on |
|---|---|---|
| Questions | 19/24, median 0.7 s | 16/24, median 5.1 s |
| Home (chat API) | 0/30 | 2/30, median 16.8 s |
| Home, raw completion, rescored by hand-rule | 1/30 | 12/30 |

Through the chat API most home replies were HTTP 500: llama-server refuses a call to a tool that isn't in the list.
Read raw (`/completion` on the rendered prompt), the first tool called:

- **Thinking off:** read 19, bash 4, write 3, edit 1, set_temperature 2, get_state 1. The student reaches for its
  trained coding tools, often with the right device as the argument (`read {"entity_id": "light.kitchen"}`).
- **Thinking on:** turn_on 5, turn_off 5, set_temperature 5, get_state 5, text 6, and 4 coding or made-up calls.
  With thinking, it mostly reads the offered tools.

The raw rescore counts a reply right when the first call's name matches and the device id appears in the output, a
looser rule than the probe's, so 12/30 is an upper bound.

Measured: t11 answers simple questions quickly with thinking off, and does not use offered home tools with thinking
off. Theory, until a batch runs: take-over rows on home tasks (a teacher calling the home tools, as in b3) would move
the thinking-off reflex from the coding tools to whatever tools a session offers.

## 2026-12-18 - vision through Mirage, and a simulated home to teach on

**Vision.** Mirage (Cactus Compute, `cactus-compute` 4.3.1, Apache 2.0, about 22 MB) runs locally on the M3 Max: about a
second to load, 0.4 to 4 s to describe a photo (median 1.2 s), 0.12 to 0.17 s to fill a fixed form. Telemetry goes off
with `CACTUS_TELEMETRY=0`. The package fetches a prebuilt engine for Linux on 64-bit ARM, so a Pi on a 64-bit OS is
covered in code; not run on a Pi. On 34 labelled Wikimedia home photos (`learn/finetune/r1d/home_photos/`), describe
found people 5/5 (2 false alarms in 29), vehicles 5/5 (1 in 29), animals 2/5, night 3/3 (1 in 31). The forms missed
both people and every vehicle, so the student's `look` tool returns a text summary of describe, not a form.

**The design.** Vision and voice stay outside the 1.5B as tools: Mirage behind `look(camera)`, Whistle (same package)
turning speech into the user's message. The student learns which tool to call and to answer from what comes back.
Fusing image features into r1d is a theory with a much higher GPU cost and no paired data; not tried.

**The simulated home** (`r1d/home_env.py`, `home_run.py`, `home_rows.py`): random houses with lights, fans, heaters,
sensors, switches, locks, covers and cameras; six kinds of task (action, query, look, all-lights, missing device,
chat); train and held splits that never share a house or a phrasing. The grader judges the end state, unasked changes,
a call repeated three times, and the reply. Version 2 puts a real photo's Mirage output behind half the cameras, with
every fourth photo held out.

**Baseline, held version 1, 60 tasks:** t12 thinking off 4/60, median 6 steps (it uses the home tools now, but keeps
calling after the job is done and never answers). Thinking on, t11: running.

**Teacher pilot** (local Mellum Q4, train split, 40 tasks): thinking off 38/40 (both misses called a tool on a device
that doesn't exist), thinking on 40/40, median 2 steps. A dry-run row build: 215 rows, no errored steps.

**Next:** batch 1 (600 version 2 tasks per mode), then h1 from t11 on the home rows plus a coding mix (b3 left out,
since t12 dropped docstrings from 19/20 to 2/20). Theory until h1 is measured: home rows move the held score well past
4/60 without losing the coding checks.
