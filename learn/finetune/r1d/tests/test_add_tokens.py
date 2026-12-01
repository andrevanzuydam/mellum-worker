"""Adding DeepSeek's tool markers to the distill as real tokens, in its spare embedding rows."""
import json
import sys
from pathlib import Path

import numpy as np
from tokenizers import Tokenizer

sys.path.insert(0, str(Path(__file__).parent.parent))
from add_tokens import TOOL_TOKENS, add_to_tokenizer, init_rows  # noqa: E402

HF = Path.home() / "models/r1d-1.5b/hf"
SAMPLE = ("<｜Assistant｜>ok<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>function<｜tool▁sep｜>read\n```json\n"
          '{"path": "a.py"}\n```<｜tool▁call▁end｜><｜tool▁calls▁end｜><｜end▁of▁sentence｜>')


def tokenizers():
    tok_json = json.loads((HF / "tokenizer.json").read_text())
    cfg = json.loads((HF / "tokenizer_config.json").read_text())
    new_json, new_cfg = add_to_tokenizer(tok_json, cfg, TOOL_TOKENS, start=151665)
    return Tokenizer.from_str(json.dumps(tok_json)), Tokenizer.from_str(json.dumps(new_json)), new_cfg


def test_the_markers_were_not_tokens_before():
    old, _, _ = tokenizers()
    assert all(len(old.encode(t, add_special_tokens=False).ids) > 1 for t in TOOL_TOKENS)


def test_each_marker_is_one_token_in_the_spare_rows():
    _, new, cfg = tokenizers()
    ids = [new.encode(t, add_special_tokens=False).ids for t in TOOL_TOKENS]
    assert ids == [[151665 + i] for i in range(len(TOOL_TOKENS))]
    assert max(i for [i] in ids) < 151936  # inside the existing embedding matrix: no resize
    assert {cfg["added_tokens_decoder"][str(151665 + i)]["content"] for i in range(len(TOOL_TOKENS))} == set(TOOL_TOKENS)


def test_a_tool_call_keeps_its_markers_whole_and_round_trips():
    _, new, _ = tokenizers()
    ids = new.encode(SAMPLE, add_special_tokens=False).ids
    assert sum(i >= 151665 for i in ids) == 5
    assert new.decode(ids, skip_special_tokens=False) == SAMPLE


def test_ordinary_text_tokenizes_exactly_as_before():
    old, new, _ = tokenizers()
    text = "def f(x):\n    return x + 1  # tool call, function, json ``` <think>ok</think>"
    assert old.encode(text).ids == new.encode(text).ids


def test_new_rows_start_at_the_mean_of_their_pieces_and_nothing_else_moves():
    rng = np.random.default_rng(0)
    w = rng.standard_normal((20, 4)).astype(np.float32)
    out = init_rows(w, {17: [1, 2, 3], 18: [5]})
    assert np.allclose(out[17], w[[1, 2, 3]].mean(0)) and np.allclose(out[18], w[5])
    keep = [i for i in range(20) if i not in (17, 18)]
    assert np.array_equal(out[keep], w[keep]) and out.shape == w.shape


def test_transformers_sees_the_same_ids_the_gguf_converter_will(tmp_path):
    """The converter reads the vocabulary through transformers: every old special token keeps its id."""
    from transformers import AutoTokenizer
    tok_json = json.loads((HF / "tokenizer.json").read_text())
    cfg = json.loads((HF / "tokenizer_config.json").read_text())
    new_json, new_cfg = add_to_tokenizer(tok_json, cfg, TOOL_TOKENS, start=151665)
    (tmp_path / "tokenizer.json").write_text(json.dumps(new_json))
    (tmp_path / "tokenizer_config.json").write_text(json.dumps(new_cfg))
    (tmp_path / "config.json").write_text((HF / "config.json").read_text())  # picks the Qwen2 tokenizer path
    old, new = AutoTokenizer.from_pretrained(HF), AutoTokenizer.from_pretrained(tmp_path)
    vocab = new.get_vocab()
    for t in tok_json["added_tokens"]:
        assert vocab[t["content"]] == t["id"], t["content"]
    assert [vocab[t] for t in TOOL_TOKENS] == list(range(151665, 151674))
    assert new.eos_token_id == old.eos_token_id and new.bos_token_id == old.bos_token_id


def test_the_thinking_switch_tokens_follow_the_tool_markers():
    from add_tokens import NEW_TOKENS, THINK_TOKENS
    assert NEW_TOKENS == TOOL_TOKENS + THINK_TOKENS and THINK_TOKENS == ["<｜think▁on｜>", "<｜think▁off｜>"]
    tok_json = json.loads((HF / "tokenizer.json").read_text())
    cfg = json.loads((HF / "tokenizer_config.json").read_text())
    new_json, _ = add_to_tokenizer(tok_json, cfg, NEW_TOKENS, start=151665)
    new = Tokenizer.from_str(json.dumps(new_json))
    assert [new.encode(t, add_special_tokens=False).ids for t in THINK_TOKENS] == [[151674], [151675]]


def test_tool_markers_are_plain_added_tokens_so_llama_server_parses_them():
    """llama.cpp drops control (special) tokens from the text its tool-call parser reads; a call then arrives as
    `functionbash` with the separator gone. Like `<think>`, and like DeepSeek's own tokenizer, the markers are
    non-special added tokens. The switch tokens stay special: they are only ever in the prompt."""
    from add_tokens import NEW_TOKENS, THINK_TOKENS
    tok_json = json.loads((HF / "tokenizer.json").read_text())
    cfg = json.loads((HF / "tokenizer_config.json").read_text())
    new_json, new_cfg = add_to_tokenizer(tok_json, cfg, NEW_TOKENS, start=151665)
    added = {t["content"]: t["special"] for t in new_json["added_tokens"]}
    decoder = {v["content"]: v["special"] for v in new_cfg["added_tokens_decoder"].values()}
    for table in (added, decoder):
        assert [table[t] for t in TOOL_TOKENS] == [False] * 9
        assert [table[t] for t in THINK_TOKENS] == [True, True]
    new = Tokenizer.from_str(json.dumps(new_json))
    assert new.encode(SAMPLE, add_special_tokens=False).ids == tokenizers()[1].encode(SAMPLE, add_special_tokens=False).ids
    assert new.decode(new.encode(SAMPLE, add_special_tokens=False).ids, skip_special_tokens=True).count("<｜tool▁sep｜>") == 1


V3 = Path.home() / "models/r1d-1.5b/hf-tooltokens-v3"
QSAMPLES = ['    \\"\\"\\"Return x squared.\\"\\"\\"\\n', 'return s == \\"\\"\\n', 'f(\\"\\")', '\\"Hello, \\" + name']


def quote_tokenizers():
    from add_tokens import QUOTE_TOKENS, QUOTE_START
    tok_json = json.loads((V3 / "tokenizer.json").read_text())
    cfg = json.loads((V3 / "tokenizer_config.json").read_text())
    new_json, new_cfg = add_to_tokenizer(tok_json, cfg, QUOTE_TOKENS, start=QUOTE_START)
    return Tokenizer.from_str(json.dumps(tok_json)), Tokenizer.from_str(json.dumps(new_json)), new_json, new_cfg


def test_escaped_quotes_become_two_plain_tokens_after_the_switch_tokens():
    """An escaped quote in a JSON tool argument splits differently by context (`Ġ\\"`, `.\\"`, `\\"\\` fused with the
    next escape's backslash). `\\"` and `\\"\\"\\"` as tokens make each quote, and a docstring's three, one choice.
    `\\"` is already vocabulary id 2105: it keeps that id (no new row), only the triple takes a spare row."""
    from add_tokens import QUOTE_TOKENS, QUOTE_START
    assert QUOTE_TOKENS == ['\\"\\"\\"', '\\"'] and QUOTE_START == 151676
    _, new, new_json, new_cfg = quote_tokenizers()
    assert [new.encode(t, add_special_tokens=False).ids for t in QUOTE_TOKENS] == [[151676], [2105]]
    for table in ({t["content"]: t["special"] for t in new_json["added_tokens"]},
                  {v["content"]: v["special"] for v in new_cfg["added_tokens_decoder"].values()}):
        assert [table[t] for t in QUOTE_TOKENS] == [False, False]  # plain: llama.cpp keeps them in the text


def test_a_docstring_is_one_token_and_an_empty_string_is_two_quote_tokens():
    _, new, _, _ = quote_tokenizers()
    doc, empty = (new.encode(s, add_special_tokens=False).ids for s in QSAMPLES[:2])
    assert doc.count(151676) == 2 and 2105 not in doc
    assert empty.count(2105) == 2 and 151676 not in empty
    for s in QSAMPLES:
        ids = new.encode(s, add_special_tokens=False).ids
        assert new.decode(ids, skip_special_tokens=False) == s


def test_only_the_triple_takes_a_new_row():
    from add_tokens import QUOTE_TOKENS, QUOTE_START, new_ids
    tok_json = json.loads((V3 / "tokenizer.json").read_text())
    assert new_ids(tok_json, QUOTE_TOKENS, QUOTE_START) == {QUOTE_TOKENS[0]: 151676}


def test_text_without_escaped_quotes_and_the_tool_markers_tokenize_as_before():
    old, new, _, _ = quote_tokenizers()
    for text in ["def f(x):\n    return \"a\" + 'b'  # json\\n", SAMPLE]:
        assert old.encode(text, add_special_tokens=False).ids == new.encode(text, add_special_tokens=False).ids


def escape_tokenizer():
    from add_tokens import ESCAPE_TOKENS, QUOTE_START
    tok_json = json.loads((V3 / "tokenizer.json").read_text())
    cfg = json.loads((V3 / "tokenizer_config.json").read_text())
    new_json, new_cfg = add_to_tokenizer(tok_json, cfg, ESCAPE_TOKENS, start=QUOTE_START)
    vocab = tok_json["model"]["vocab"]
    return Tokenizer.from_str(json.dumps(tok_json)), Tokenizer.from_str(json.dumps(new_json)), vocab, new_json


def test_every_json_escape_is_one_token_whatever_comes_before_it():
    """In tool-call data over half the escaped newlines fuse with the character before (`)\`+`n`, `:\`+`n`,
    `\`+`ndef`). With the escapes as added tokens a newline is always the same token."""
    from add_tokens import ESCAPE_TOKENS, new_ids
    _, new, vocab, new_json = escape_tokenizer()
    assert ESCAPE_TOKENS == ['\\"\\"\\"', '\\"', '\\\\', '\\n', '\\t']
    assert all(t in vocab for t in ESCAPE_TOKENS[1:])  # only the triple takes a row
    assert new_ids(json.loads((V3 / "tokenizer.json").read_text()), ESCAPE_TOKENS, 151676) == {'\\"\\"\\"': 151676}
    nl = vocab['\\n']
    for code in ['f(x)\\n', 'if x:\\n', 'a = 1\\n\\n\\ndef g():\\n', 'xs[0]\\n', 'def f():\\n\\treturn 1\\n']:
        ids = new.encode(code, add_special_tokens=False).ids
        assert ids.count(nl) == code.count('\\n'), (code, new.encode(code, add_special_tokens=False).tokens)
        assert new.decode(ids, skip_special_tokens=False) == code


def test_an_escaped_backslash_is_never_read_as_part_of_the_next_escape():
    """JSON `\\\\n` is a backslash then n (code printing a literal \n), not an escaped newline; JSON `\\\\"` is a
    backslash that ends a string, not an escaped quote."""
    _, new, vocab, _ = escape_tokenizer()
    bs, nl, q = vocab['\\\\'], vocab['\\n'], vocab['\\"']
    ids = new.encode('print(\\"a\\\\nb\\")', add_special_tokens=False).ids
    assert nl not in ids and bs in ids and ids.count(q) == 2
    ids = new.encode('x\\\\"', add_special_tokens=False).ids
    assert q not in ids and ids[-2] == bs


def test_escape_tokens_leave_plain_text_alone():
    old, new, _, _ = escape_tokenizer()
    for text in ["def f(x):\n    return \"a\" + 'b'\n", SAMPLE]:
        assert old.encode(text, add_special_tokens=False).ids == new.encode(text, add_special_tokens=False).ids


def test_single_escape_tokens_spell_every_quote_run_one_quote_at_a_time():
    """With `\\"\\"\\"` as a token, an empty string closed by the JSON quote (`\\"\\""`) sits one backslash from a
    docstring's quotes, and u900-esc began writing `""` as `\"\"\"` (2026-12-01). Without it, two quotes and
    three quotes are two and three of the same token, and every escape keeps its vocabulary id: no new row."""
    from add_tokens import SINGLE_ESCAPE_TOKENS, QUOTE_START, new_ids
    tok_json = json.loads((V3 / "tokenizer.json").read_text())
    cfg = json.loads((V3 / "tokenizer_config.json").read_text())
    assert SINGLE_ESCAPE_TOKENS == ['\\"', '\\\\', '\\n', '\\t']
    assert new_ids(tok_json, SINGLE_ESCAPE_TOKENS, QUOTE_START) == {}
    new_json, _ = add_to_tokenizer(tok_json, cfg, SINGLE_ESCAPE_TOKENS, start=QUOTE_START)
    new, vocab = Tokenizer.from_str(json.dumps(new_json)), tok_json["model"]["vocab"]
    q = vocab['\\"']
    for code, quotes in [('return s == \\"\\""', 2), ('\\"\\"\\"Doc.\\"\\"\\"', 6), ('x = \\"\\"\\n', 2), ('\\"\\"\\"\\"', 4)]:
        ids = new.encode(code, add_special_tokens=False).ids
        assert ids.count(q) == quotes, (code, new.encode(code, add_special_tokens=False).tokens)
        assert new.decode(ids, skip_special_tokens=False) == code
