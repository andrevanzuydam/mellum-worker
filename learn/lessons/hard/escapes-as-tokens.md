---
title: Escapes as Tokens
tier: hard
number: H4
time: 8 min read · 6 h to run
track: lessons
position: 4
prerequisites: [lessons/hard/the-gate-is-a-proxy]
authors: [Andre van Zuydam]
backends: [llamacpp]
---

# Escapes as Tokens

A small model writing code through a tool call keeps breaking its quotes and newlines. The tokenizer splits each escape by its neighbours, so we give every escape one token of its own.

!!! abstract "Overview"

    **Questions**

    - Why does a fine-tuned 1.5B model write `""` correctly one week and break it the next?
    - Why didn't showing it more examples fix that?

    **Objectives**

    - Read how a tokenizer splits the escapes inside a JSON tool argument, and spot a split that moves with its neighbours.
    - Make each escape a whole token at its existing id, check that llama.cpp agrees, and train on the result.

## Problem

**Badge:** `screen`

The model writes code by calling `write` with the file as a JSON string, so every quote in the code reaches the
tokenizer as `\"` and every newline as `\n`. After a round of take-over training, a fine-tuned
DeepSeek-R1-Distill-Qwen-1.5B could no longer write an empty string: `return s.strip() == ""` came out with
a broken quote, the module wouldn't import, and the task failed before a single test ran. In the basic check,
4 of the 9 modules that failed on import failed on exactly that.

## Eval case

**Badge:** `screen`

The quote probe
([`r1d/quote_probe.py`](https://github.com/andrevanzuydam/mellum-worker/blob/cb3bb2bd/learn/finetune/r1d/quote_probe.py))
asks the served model for one small module, 20 times per task, with thinking off and the profile's sampling
(temperature 0.6, top_p 0.95), and parses each file it writes with `ast.parse`. The four tasks differ only
in the quotes the code needs: none, an empty string, a docstring, and a plain string.

## Evidence of the problem

**Badge:** `screen`

Files that parse, of 20 writes per task, one run each on llama.cpp
([note](https://github.com/andrevanzuydam/mellum-worker/blob/main/docs/superpowers/research/2026-11-28-tool-tokens-1-5b.md)):

| Task | u900 | t1 | t2 | quotes-q1 | u900-t3 |
| --- | --- | --- | --- | --- | --- |
| no quotes | 20 | 18 | 19 | 19 | 20 |
| empty string `""` | 20 | 0 | 8 | 9 | 15 |
| docstring | 5 | 7 | 3 | 7 | 0 |
| plain string | 18 | 20 | 17 | 14 | 19 |

Each training run moved the quotes somewhere else:

- **t1** is u900 plus the take-over data, with edit and write steps shown three times over.
- **t2** builds on t1.
- **quotes-q1** builds on t2 and shows the 84 empty-string rows four times over. That was the reweighting fix, and it moved the empty string by one.
- **u900-t3** is u900 plus the take-over data without the extra weight. It kept most of the empty strings, then lost every docstring: the model wrote the closing `\"\"\"` and kept adding quotes.

The tokenizer shows why. One escaped quote takes a different token depending on what sits next to it:

| JSON text | Tokens |
| --- | --- |
| a docstring opens, `    \"\"\"Return` | `Ġ\"`, `\"`, `\"`, `Return` |
| a docstring closes, `.\"\"\"\n` | `.\"`, `\"`, `\"\`, `n` |
| an empty string, `== \"\"\n` | `Ġ\"`, `\"\`, `n` |
| an empty string in brackets, `(\"\")` | `\"\`, `")` |

To close a docstring the model must pick `\"\` third, a quote fused with the backslash of the newline after
it. A plain `\"` there leaves it no clean way out. Newlines are worse, because there are more of them. Across
1,438 tool calls from the training data, 1,048 newlines were the clean `\n`. Over half the rest fused with
the character before them:

| Tokens | Count |
| --- | --- |
| `\` then `ndef` | 465 |
| `)\` then `n` | 427 |
| `:\` then `n` | 385 |
| `):\` then `n` | 211 |
| `()\` then `n` | 112 |

The model never sees a stable unit to count. The ```` ```json ```` fence around each call is fine: it always
sits in the same place and always splits the same way.

## Solution

**Badge:** `conjecture`

Make every JSON escape an added token, the way the tool-call markers became tokens. An added token is split
out of the text before the normal merges run, so it can't fuse with its neighbours.

- `\"`, `\\`, `\n` and `\t` are already in the vocabulary, so they keep their ids and take no new row.
- Only `\"\"\"` is new. It goes in spare row 151676 and starts as the average of three `\"`.
- A docstring's quotes become one token, and an empty string becomes two identical ones.
- `\\` has to be there too, or `\\n`, a literal backslash-n in code, would split as an escaped newline.
- All five are plain added tokens, not special ones, because llama.cpp leaves special tokens out of the text its tool-call parser reads.

### The code

The token lists, from
[`r1d/add_tokens.py`](https://github.com/andrevanzuydam/mellum-worker/blob/cb3bb2bd/learn/finetune/r1d/add_tokens.py#L28-L33):

```python
QUOTE_TOKENS = ['\\"\\"\\"', '\\"']
QUOTE_START = START + len(NEW_TOKENS)
# Every JSON escape the student writes in tool arguments (--escapes)
ESCAPE_TOKENS = QUOTE_TOKENS + ['\\\\', '\\n', '\\t']
PLAIN_TOKENS = set(TOOL_TOKENS) | set(ESCAPE_TOKENS)
```

A token that is already in the vocabulary keeps its id
([L37-L41](https://github.com/andrevanzuydam/mellum-worker/blob/cb3bb2bd/learn/finetune/r1d/add_tokens.py#L37-L41)):

```python
def new_ids(tok_json, tokens, start):
    """{token: id} for the tokens not already in the vocabulary, numbered from `start` in order."""
    vocab = tok_json["model"]["vocab"]
    fresh = [t for t in tokens if t not in vocab]
    return {t: start + i for i, t in enumerate(fresh)}
```

## Validation

**Badge:** `conjecture`

### Evidence of the solution

There is no trained arm yet. The run `u900-esc` repeats u900-t3 exactly, with the same data, seed and
settings, and changes only the tokenizer. Its probe and basic check will fill this table.

| Suite | Arm | Passes | Turns | Failed checks | Tool errors | Context | Wall | Output tokens | Nudges |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| basic-check | u900-t3 (before) | 1/16 | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| basic-check | u900-esc (after) | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |

### Quality and budget

Nothing has moved yet. The cost is one retrain of about 5.5 hours and one new embedding row.

### Checks

The tokenizer tests in
[`r1d/tests/test_add_tokens.py`](https://github.com/andrevanzuydam/mellum-worker/blob/cb3bb2bd/learn/finetune/r1d/tests/test_add_tokens.py)
were each shown failing before the code went in. They check that:

- a newline is the same token after any character;
- `\\n` and `\\"` keep their meaning;
- text with no escapes tokenizes exactly as before.

```text
$ uv run --no-project --with tokenizers --with numpy --with pytest --with transformers \
    --with mlx-lm==0.32.2 --with pyyaml python -m pytest r1d/tests/ -q
55 passed
```

On the served GGUF, llama.cpp's `/tokenize` gave the same ids as the Hugging Face tokenizer on four samples,
and `/detokenize` gave back the exact text.

## Interpretation

The weakest badge is `conjecture`: the tokenizer split and the probe failures are measured, the cure isn't.
What the evidence does show is that reweighting rows doesn't settle the problem. Each run trades one
escape for another, which is what you'd expect when the thing being taught has no stable token to attach
to. The tool-call markers had the same trouble until they became tokens. The open question is whether the
model learns the escapes cleanly once they're whole, without giving back the habit of acting that the
take-over data gave it.

### What to try next

- **Run `u900-esc`.** It targets the probe's docstring row first, then the basic check's passes. The quality risk is the fresh row for `\"\"\"`, which starts untrained.
- **Write code as raw text instead of a JSON string.** This removes escaping altogether. It needs a template and parser change on the serving side, so it costs more.

### Run it yourself

This page has no harness arm. To reproduce the tokenizer evidence, build the token set onto any fused
tool-token model and run the tests:

```bash
uv run --with mlx --with tokenizers --with numpy python learn/finetune/r1d/add_tokens.py --escapes SRC_HF_DIR OUT_DIR
```

!!! success "Key points"

    - In a JSON tool argument, the tokenizer splits each escaped quote and newline by its neighbours; over half the newlines in the training data fused with the character before them.
    - Reweighting the rows moved the failure between empty strings and docstrings and fixed neither (one screen per model, n = 20 per task).
    - `add_tokens.py --escapes` makes every JSON escape one token, at its existing id where it has one. llama.cpp agrees on the ids.
    - Whether that fixes the code the model writes is unmeasured until `u900-esc` runs.
