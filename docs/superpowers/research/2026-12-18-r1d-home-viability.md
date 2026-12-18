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
