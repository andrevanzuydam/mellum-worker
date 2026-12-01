"""Give DeepSeek-R1-Distill-Qwen-1.5B DeepSeek's tool-call markers as real tokens.

The distill's chat template already writes `<｜tool▁calls▁begin｜>` and friends, but its tokenizer has no such
tokens: each marker is split into several pieces, and the model was never taught to emit them. Its embedding
matrices have 271 spare rows (ids 151665-151935), so the markers become added tokens in those rows with no
resize. Each new row (input embedding and output head, which are not tied) starts as the mean of the rows of the
pieces the marker used to split into; every existing row is left exactly as it was.

    uv run --with mlx --with tokenizers --with numpy python r1d/add_tokens.py SRC_HF_DIR OUT_DIR
    uv run --with mlx --with tokenizers --with numpy python r1d/add_tokens.py --quotes SRC_HF_DIR OUT_DIR
    uv run --with mlx --with tokenizers --with numpy python r1d/add_tokens.py --escapes SRC_HF_DIR OUT_DIR
    uv run --with mlx --with tokenizers --with numpy python r1d/add_tokens.py --escapes-single SRC_HF_DIR OUT_DIR
"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np

TOOL_TOKENS = ["<｜tool▁calls▁begin｜>", "<｜tool▁calls▁end｜>", "<｜tool▁call▁begin｜>", "<｜tool▁call▁end｜>",
               "<｜tool▁sep｜>", "<｜tool▁outputs▁begin｜>", "<｜tool▁outputs▁end｜>", "<｜tool▁output▁begin｜>",
               "<｜tool▁output▁end｜>"]
THINK_TOKENS = ["<｜think▁on｜>", "<｜think▁off｜>"]  # the thinking switch (ADR 0012)
NEW_TOKENS = TOOL_TOKENS + THINK_TOKENS
START = 151665
# Escaped quotes as they appear in a JSON tool argument; the triple first so it wins the longest match. Plain (not
# special) so llama.cpp keeps them in the text. Added on top of a model that already has NEW_TOKENS (--quotes).
QUOTE_TOKENS = ['\\"\\"\\"', '\\"']
QUOTE_START = START + len(NEW_TOKENS)
# Every JSON escape the student writes in tool arguments (--escapes): in the data over half the escaped newlines fuse
# with the character before them. The escaped backslash is needed so `\\\\n` and `\\\\"` keep their meaning.
ESCAPE_TOKENS = QUOTE_TOKENS + ['\\\\', '\\n', '\\t']
# The same without the triple (--escapes-single): `\"\"\"` sat one backslash from an empty string closed by the JSON
# quote, and u900-esc began writing `""` as three quotes. Each escape keeps its vocabulary id, so no row is added.
SINGLE_ESCAPE_TOKENS = ESCAPE_TOKENS[1:]
PLAIN_TOKENS = set(TOOL_TOKENS) | set(ESCAPE_TOKENS)
TEMPLATE = Path(__file__).parent / "deepseek_tools.jinja"


def new_ids(tok_json, tokens, start):
    """{token: id} for the tokens not already in the vocabulary, numbered from `start` in order."""
    vocab = tok_json["model"]["vocab"]
    fresh = [t for t in tokens if t not in vocab]
    return {t: start + i for i, t in enumerate(fresh)}


def add_to_tokenizer(tok_json, cfg, tokens, start):
    """(tokenizer.json, tokenizer_config.json) with `tokens` added from id `start`; a token already in the
    vocabulary keeps its id (it becomes an added token, so it is always split out whole, but takes no new row)."""
    tok_json, cfg = json.loads(json.dumps(tok_json)), json.loads(json.dumps(cfg))
    taken = {t["id"] for t in tok_json["added_tokens"]} | set(tok_json["model"]["vocab"].values())
    # transformers' Qwen2 tokenizer rebuilds its special tokens from added_tokens_decoder whenever that section
    # exists, so it must list every added token, the old ones too, or they are laid out again at new ids
    decoder = cfg.setdefault("added_tokens_decoder", {})
    for t in tok_json["added_tokens"]:
        decoder.setdefault(str(t["id"]), {k: v for k, v in t.items() if k != "id"})
    fresh = new_ids(tok_json, tokens, start)
    for content in tokens:
        tid = fresh.get(content, tok_json["model"]["vocab"].get(content))
        assert content in tok_json["model"]["vocab"] or tid not in taken, f"id {tid} is already used"
        # tool markers are plain added tokens, like <think> and DeepSeek's own: llama.cpp drops special tokens
        # from the text its tool-call parser reads. The switch tokens only ever sit in the prompt.
        entry = {"content": content, "single_word": False, "lstrip": False, "rstrip": False,
                 "normalized": False, "special": content not in PLAIN_TOKENS}
        tok_json["added_tokens"].append({"id": tid, **entry})
        cfg.setdefault("added_tokens_decoder", {})[str(tid)] = entry
    return tok_json, cfg


def init_rows(weight, pieces):
    """`weight` with each new row {id: piece ids} set to the mean of its pieces' rows; other rows untouched."""
    out = weight.copy()
    for tid, ids in pieces.items():
        out[tid] = weight[ids].mean(0)
    return out


def main(src, out, tokens=NEW_TOKENS, start=START, template=True):
    import mlx.core as mx
    from tokenizers import Tokenizer

    src, out = Path(src), Path(out)
    if out.exists():
        raise SystemExit(f"{out} exists: build into a new folder")
    tok_json = json.loads((src / "tokenizer.json").read_text())
    cfg = json.loads((src / "tokenizer_config.json").read_text())
    old = Tokenizer.from_str(json.dumps(tok_json))
    fresh = new_ids(tok_json, tokens, start)
    pieces = {tid: old.encode(t, add_special_tokens=False).ids for t, tid in fresh.items()}
    new_json, new_cfg = add_to_tokenizer(tok_json, cfg, tokens, start)
    if template and TEMPLATE.is_file():
        new_cfg["chat_template"] = TEMPLATE.read_text()
    shutil.copytree(src, out, ignore=shutil.ignore_patterns(".cache", "*.safetensors", "figures"))
    (out / "tokenizer.json").write_text(json.dumps(new_json, ensure_ascii=False, indent=2))
    (out / "tokenizer_config.json").write_text(json.dumps(new_cfg, ensure_ascii=False, indent=2))
    report = {"tokens": {t: {"id": tid, "was": pieces[tid]} for t, tid in fresh.items()},
              "reused": [t for t in tokens if t not in fresh]}
    for f in sorted(src.glob("*.safetensors")):
        w = mx.load(str(f))
        for name in ("model.embed_tokens.weight", "lm_head.weight"):
            if name in w:
                dtype = w[name].dtype
                rows = init_rows(np.array(w[name].astype(mx.float32)), pieces)
                w[name] = mx.array(rows).astype(dtype)
                report[name] = list(w[name].shape)
        mx.save_safetensors(str(out / f.name), w, metadata={"format": "pt"})
    (out / "ADDED_TOKENS.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    if sys.argv[1] == "--quotes":  # SRC already has NEW_TOKENS; keep its template
        main(*sys.argv[2:4], tokens=QUOTE_TOKENS, start=QUOTE_START, template=False)
    elif sys.argv[1] == "--escapes":  # likewise, with every JSON escape
        main(*sys.argv[2:4], tokens=ESCAPE_TOKENS, start=QUOTE_START, template=False)
    elif sys.argv[1] == "--escapes-single":  # every JSON escape, quotes one at a time
        main(*sys.argv[2:4], tokens=SINGLE_ESCAPE_TOKENS, start=QUOTE_START, template=False)
    else:
        main(*sys.argv[1:3])
