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

### A 12B model has it too

Mellum 2.1's tokenizer has no `\n` token at all, and it fuses quotes with brackets and commas (`(\"`, `\")`,
`\",`). Mellum copes better, because it's bigger, but escapes still cost it. An edit probe
([`r1d/edit_probe.py`](https://github.com/andrevanzuydam/mellum-worker/blob/main/learn/finetune/r1d/edit_probe.py))
hands the model a file in a `read` result and asks for one small `edit`. The score is whether its `oldText` is
found once in the file, out of 20:

| Task | Lab Mellum, off | Lab Mellum, on | Tsunami, off | Tsunami, on |
| --- | --- | --- | --- | --- |
| plain code | 20 | 20 | 20 | 20 |
| docstring | 0 (20 left as text) | 15 (5 left as text) | 20 (5 broke the file) | 19 |
| regex | 3 (17 no call) | 7 (12 no call) | 17 | 2 (15 no call) |
| string escapes | 16 of 18 | 1 of 18 | 8 | 3 |
| blank lines | 16 (4 no call) | 18 | 12 (8 no call) | 19 |

"Off" and "on" are the thinking setting. Lab Mellum runs on vLLM, and Tsunami, the tuned Mellum, on llama.cpp.
Three escape failures show up:

- **A call left as text.** Lab Mellum wrote Python inside the call's JSON (`"oldText": """…"""`, `r"\\d"`, a
  lone `\d`). The server's parser couldn't read it, so the call came back as reply text and the step was lost.
- **A tab for `\t`.** The file holds the two characters backslash and t. The model wrote the JSON escape `"\t"`,
  which is a real tab, so the text it quoted isn't in the file. Both models made this mistake on both servers:
  17 of 18 for lab Mellum with thinking on, 12 and 11 of 20 for Tsunami.
- **Thinking that runs out.** In 8 more tries of Tsunami's regex edit with thinking on, 5 hit the 6,000-token
  cap while still reasoning and 1 hit it partway through the call. The reasoning was spent drafting `\\d`
  against `\d`, ending with lines like "I'm really not sure". Only 2 made the call, at 2,471 and 3,671 tokens.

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

### Catching a call left as text

One of the three failures can be fixed in the harness, with no training. The remedy unit
`context/repair-tool-calls` watches each reply. When it finds a `<tool_call>` block the server couldn't parse, it
turns the Python strings into JSON strings and makes the block a real tool call. It's in the base preset, so
every tier loads it. Its core, from
[`extensions/mellum-call-repair.ts`](https://github.com/andrevanzuydam/mellum-worker/blob/e4e25388/extensions/mellum-call-repair.ts):

```ts
/** The text a Python string body holds: the usual backslash escapes read, any other backslash kept. A raw
 * string is read the same way, because the model writes them with JSON's doubled backslashes (`r"\\d"`). */
function unescape(body: string): string {
	const map: Record<string, string> = { n: "\n", t: "\t", r: "\r", "\\": "\\", '"': '"', "'": "'" };
	return body.replace(/\\([\s\S])/g, (all, c: string) => map[c] ?? all);
}
```

A tab for `\t` is valid JSON with the wrong meaning, so it needs the file to decide. A second unit,
`tool/edit-escape-fallback`, checks an edit before it runs. If the old text isn't in the file once, it tries the
other escape readings (a tab as backslash-t, backslash-n as a newline, doubled backslashes as single). If exactly
one is in the file once, the edit uses that reading, with the new text read the same way, and the result tells
the model what changed. It steps back when the new text would leave a quote open, so a bad edit still fails and
the model tries again. It's in the base preset, so every tier loads it, though no suite has measured it yet. The thinking runaway can't be caught this way: it
happens before any call exists.

### The token code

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

The run `u900-esc` repeated u900-t3 exactly, with the same data, seed and settings, and changed only the
tokenizer. It was probed every 100 updates and stopped at update 418, because it was getting worse:

| Quote probe task | u900-t3 (final) | esc @100 | esc @200 | esc @300 | esc @400 |
| --- | --- | --- | --- | --- | --- |
| No quotes | 20 | 15 | 20 | 20 | 17 |
| Empty string | 15 | 16 | 17 | 5 | 7 |
| Docstring | 0 | 3 | 3 | 7 | 2 |
| Plain strings | 19 | 15 | 20 | 20 | 16 |

Every empty-string failure at update 300 ended `== \"\"\"`: three quotes where two were needed. The training data
was checked and doesn't teach it (every call's JSON parses, the tokenizer round-trips exactly, and 3 of 2,548 rows
hold a broken write, none of this shape). The theory is that the `\"\"\"` token sits one backslash away from an
empty string closed by the JSON quote, `\"\""`, so learning it for docstrings pulled empty strings towards it.
The validation loss stayed below u900-t3's the whole time, so it didn't show any of this.

`u900-esc1` drops that token: `\"`, `\\`, `\n` and `\t` only, each at its own vocabulary id, so no row is
added and the only difference from u900-t3 is how escapes are split. It was stopped at update 178, because the probe
peaked early and wandered after:

| Quote probe task | u900-t3 (final) | esc1 @50 | esc1 @100 | esc1 @150 |
| --- | --- | --- | --- | --- |
| No quotes | 20 | 19 | 16 | 20 |
| Empty string | 15 | 19 | 12 | 16 |
| Docstring | 0 | 16 | 4 | 11 |
| Plain strings | 19 | 17 | 18 | 18 |

So the tokens do fix docstrings, from 0 to between 4 and 16 of 20 at every checkpoint. Empty strings still slip to
three quotes now and then (all 4 misses at update 150 end `== """`), with no shortcut token to blame, so that
miss is the count of quotes, not how they're split.

The basic check didn't move. Its first runs were also faulty: thinking on and off ran at once against one
llama-server whose 4 slots shared a single 32,768-token cache, so most runs died with "Context size has been
exceeded" at 12k to 24k tokens of their own. Rerun with a slot of 32,768 each (`-np 2 -c 65536 --no-kv-unified`, 0
context errors), on u900-t3's exact remedies, one run per suite:

| Suite | Arm | Passes | Turns | Failed checks | Tool errors | Context | Wall | Output tokens | Nudges |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| basic-check | u900-t3, thinking on / off | 0/8, 0/8 | n/a | quality 5 / 1 | 281 / 633 | 32k a slot | n/a | n/a | 0 / 1 |
| basic-check | u900-esc1 @50, on / off | 0/8, 0/8 | n/a | quality 4 / 0 | 171 / 521 | 32k a slot | n/a | n/a | 0 |
| basic-check | u900-esc1 @150, on / off | 0/8, 0/8 | n/a | quality 5 / 0 | 158 / 1,018 | 32k a slot | n/a | n/a | 0 |

u900-t3's earlier 1 of 8 came from the faulty rig and didn't repeat. Neither model passes, and the runs show why:
with thinking off they make 57 to 542 calls, repeating one command (`uv run python -m pytest tests` 126 times,
`/usr/bin/python` 143 times) or rereading one file (152 times). `context/trim-tool-output` never fired, because no
single result came near its 8,000 characters; the flood is small results repeated. Quotes only matter once a run
gets as far as writing a file it keeps.

Adding `guard/repeat-loops` to the same remedies (2026-12-02, one run each) didn't change the score: every arm
still passed 0/8. The guard blocked 86 calls, 81 of them in esc1 @50 with thinking off, and the student mostly
sent the blocked call again. It can only catch repeated read, ls and find calls, because any bash, edit or write
clears its count, so the pytest and python floods pass straight through it. The rate of repeating a call that
just failed:

| Arm | Without the guard | With the guard |
| --- | --- | --- |
| u900-t3, thinking off | 51% | 28% |
| u900-t3, thinking on | 21% | 30% |
| u900-esc1 @50, thinking off | 74% | 67% |
| u900-esc1 @50, thinking on | 13% | 44% |

`guard_blocks` in run.json read 0 for all of these, because it counted only the foreground-server refusal. It
now counts every guard's blocks, and a recount of these runs gives the same 86.

`context/collapse-repeats` (2026-12-03, one run each) shows the model a run of identical failed calls once, with
the number of failures. It fired in 27 of 32 sessions and every arm still passed 0/8. With thinking off, u900-t3
repeated a failed call 24% of the time against 52% before; esc1 @50 went from 74% to 45%, but its failed calls
tripled and it swapped between two or three calls instead, so the loop only changed shape.

`context/collapse-cycles` (the same day) keeps each failed call once wherever its copies sit, so swapping is caught
too. u900-t3 with thinking off fell to 16% repeats, and every arm still passed 0/8. esc1 @50 stayed at 49%: 810 of
its 818 repeats came after it had been shown the single copy and its count, on calls already mangled such as reading
`/pyproject.tom.json` 198 times. Its loop doesn't come from the context, so changing the context can't end it.

For the fallback unit, 75 of Tsunami's probe edits (thinking off) were replayed through it. String escapes went
from 10 of 20 found to 15, regex from 17 to 18, and all 6 changed files parse. On the 177 missed edits in the
teacher traces it fixed 1, because most of those are the file misremembered, not an escape.

For the repair unit, 12 calls lab Mellum had left as text were replayed through it. It repaired all 12, and
each one's `oldText` was found once in the file. On Easy, three times each with the repair loaded, it fired
0 times:

| Suite | Arm | Passes | Turns | Failed checks | Tool errors | Context | Wall | Output tokens | Nudges |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Easy | lab Mellum, repair loaded | 3/3 | 26, 76, 71 | 0 | 4, 24, 14 | n/a | 127 to 177 s | n/a | 0 repairs |
| Easy | Tsunami, repair loaded | 3/3 | 19, 30, 22 | 0 | 1, 2, 0 | n/a | 65 to 141 s | n/a | 0 repairs |

### Quality and budget

Nothing has moved yet. The token fix costs one retrain of about 5.5 hours and one new embedding row. The repair
unit costs nothing when it doesn't fire, and on Easy it didn't, so Easy can't show whether it helps.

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

It isn't only a small-model problem. A 12B model that passes Easy every time still writes a tab for `\t`, still
loses calls by writing Python inside JSON, and can spend its whole thinking budget counting backslashes in a
one-line regex edit. The probe evidence for Mellum is `screen` too, and its two servers differ, so the table
compares failure shapes, not models.

### What to try next

- **Run `u900-esc1`.** It targets the probe's docstring row without trading away empty strings, then the basic check's passes. If quotes still swap, the token split isn't the cause.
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
    - Whether that fixes the code the model writes is unmeasured until `u900-esc1` runs. `u900-esc`, with a `\"\"\"` token, made empty strings worse.
    - Mellum has the same trouble: calls left as text, a tab written for `\t`, and thinking that runs out over backslashes (edit probe, n = 20 per task, screen).
    - `context/repair-tool-calls` turns a call left as text back into a tool call: 12 of 12 replayed calls repaired, 0 fires on Easy.
