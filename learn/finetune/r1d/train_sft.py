"""Supervised training for the 1.5B distill: LoRA on every layer plus the nine new tool-token rows only.

The embedding table and the language-model head are wrapped (r1d/rows.py) so only the rows of the tokens
r1d/add_tokens.py added can move; every other row is frozen. Loss is cross-entropy on the completion only, and
the head runs only on completion positions (a 20K-token example would otherwise need a 12 GB logits table).

At each evaluation it reports the validation loss and the marker hit rate: of the positions where the next token
is `<｜tool▁calls▁begin｜>` (a call starting), how often the model ranks it first. Step 0 is the before.

    uv run --with mlx-lm==0.32.2 --with tokenizers python r1d/train_sft.py \
        --model ~/models/r1d-1.5b/hf-tooltokens --data r1d/data_sft_v1 --out r1d/adapters_sft_v1
"""
import argparse
import json
import random
import re
import sys
import time
from pathlib import Path

import mlx.core as mx
import mlx.nn as nn

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
START, N_NEW, MARKER = 151665, 11, 151665  # 9 tool markers + 2 thinking-switch tokens; MARKER = <｜tool▁calls▁begin｜>
LORA_KEYS = ["self_attn.q_proj", "self_attn.k_proj", "self_attn.v_proj", "self_attn.o_proj",
             "mlp.gate_proj", "mlp.up_proj", "mlp.down_proj"]


def completion_loss(model, ids, n_prompt, sep=None, decision_weight=0.0):
    """Mean cross-entropy over the completion tokens of one example (ids = prompt + completion).

    With `decision_weight`, plus that weight times the mean cross-entropy of the tokens right after each `sep` (the
    tool separator), i.e. the tool names: in the mean alone a long step's choice of tool weighs far less than a short
    step's."""
    h = model.model(ids[None, :-1])[0, n_prompt - 1:]
    targets = ids[n_prompt:]
    ce = nn.losses.cross_entropy(model.lm_head(h), targets)
    if not decision_weight or sep is None or targets.size < 2:
        return ce.mean()
    at = mx.concatenate([mx.array([False]), targets[:-1] == sep])
    n = at.sum()
    if n.item() == 0:
        return ce.mean()
    return ce.mean() + decision_weight * (ce * at).sum() / n


def switchable_checkpoint(layer):
    """Gradient checkpointing for every layer of type(layer), switchable per call: ({"on": bool}, restore).

    Like mlx-lm's grad_checkpoint (which is always on), but a short example can skip the rerun of each layer's
    forward pass in the backward pass, which costs about a third more compute and saves memory it does not need."""
    cls = type(layer)
    fn = cls.__call__
    state = {"on": True}

    def call(model, *args, **kwargs):
        if not state["on"]:
            return fn(model, *args, **kwargs)

        def inner(params, *args, **kwargs):
            model.update(params)
            return fn(model, *args, **kwargs)
        return mx.checkpoint(inner)(model.trainable_parameters(), *args, **kwargs)

    cls.__call__ = call
    return state, lambda: setattr(cls, "__call__", fn)


def pick_examples(rows, seed, start, count):
    """rows shuffled with `seed` (as random.seed + random.shuffle), then [start:start+count] (count 0: to the end).

    A resumed run (--start-example) takes exactly the examples an earlier run with the same seed did not."""
    import random
    rows = list(rows)
    random.Random(seed).shuffle(rows)
    return rows[start:start + count] if count else rows[start:]


def split_source(spec):
    """"dir@N" -> (dir, N): take N rows of that set (sampled with the run's seed); a bare "dir" -> (dir, 0), all."""
    path, _, n = spec.partition("@")
    return path, int(n) if n else 0


def split_range(spec):
    """"dir@S:N" -> (dir, S, N): skip the S rows an earlier run with the same seed took, then take N;
    "dir@N" -> (dir, 0, N); a bare "dir" -> (dir, 0, 0), all."""
    path, _, rest = spec.partition("@")
    if ":" in rest:
        start, _, n = rest.partition(":")
        return path, int(start), int(n)
    return path, 0, int(rest) if rest else 0


def eval_paths(specs, skip):
    """The sets whose valid rows feed the eval sample: every --data set except those named in --eval-skip."""
    gone = {x.rstrip("/") for x in skip}
    return [path for path, _, _ in map(split_range, specs) if path.rstrip("/") not in gone]


def first_call(completion):
    """The name of the first tool the completion calls, or None when it only writes text."""
    _, sep, rest = completion.partition("<｜tool▁sep｜>")
    return rest.split("\n", 1)[0].strip() or None if sep else None


def repeat_calls(rows, names, times):
    """rows, with each row whose first call is in `names` present `times` times in all: weights those steps up."""
    out = list(rows)
    for r in rows:
        if first_call(r["completion"]) in names:
            out += [r] * (times - 1)
    return out


def repeat_matching(rows, pattern, times):
    """rows, with each row whose tool calls (not its thinking) match `pattern` present `times` times in all."""
    if not pattern:
        return list(rows)
    rx = re.compile(pattern)
    out = list(rows)
    for r in rows:
        _, sep, calls = r["completion"].partition("<｜tool▁sep｜>")
        if sep and rx.search(calls):
            out += [r] * (times - 1)
    return out


def keep_modes(rows, modes):
    """Only the rows of the named thinking modes ("on", "off"); every row when `modes` is empty."""
    return [r for r in rows if not modes or r.get("mode") in modes]


def marker_hits(logits, targets, marker=MARKER):
    """(positions where the model ranks `marker` first, positions whose target is `marker`)."""
    at = targets == marker
    return int((at & (logits.argmax(-1) == marker)).sum().item()), int(at.sum().item())


def apply_cache_limit(gb: float):
    """Cap MLX's cache of freed buffers at `gb` gigabytes (0: leave MLX's default). The cache is reuse, not working
    memory: uncapped it held 38 GB on a 48 GB Mac for a run whose peak was 12.5 GB, and with other jobs running the
    Mac panicked. The cap changes no result, only how much freed memory MLX keeps."""
    if not gb:
        return None
    limit = int(gb * 1024**3)
    mx.set_cache_limit(limit)
    return limit


def main():
    from mlx.utils import tree_flatten
    import mlx.optimizers as optim
    from mlx_lm import load
    from mlx_lm.tuner.utils import linear_to_lora_layers
    from tokenizers import Tokenizer
    from pairs_io import read_pairs
    from rows import RowDeltaEmbedding, RowDeltaHead

    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--data", action="append", required=True,
                    help="a pair set; repeat to mix several; dir@N takes N rows of it, sampled with --seed")
    ap.add_argument("--repeat-calls", default="", help="comma list of tools, e.g. edit,write: weight steps that call them")
    ap.add_argument("--repeat-match", default="", help="regex on a row's tool calls: weight rows that match it")
    ap.add_argument("--repeat-match-times", type=int, default=1, help="how many times in all each matching row appears")
    ap.add_argument("--modes", default="", help="comma list of thinking modes to keep, e.g. on (empty: all)")
    ap.add_argument("--repeat-times", type=int, default=1, help="how many times in all each such training row appears")
    ap.add_argument("--eval-skip", action="append", default=[],
                    help="a --data set whose valid rows stay out of the eval sample (keeps val loss comparable)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--decision-weight", type=float, default=0.0,
                    help="extra weight on each tool-name token (the token after the tool separator); 0: plain mean")
    ap.add_argument("--examples", type=int, default=0, help="train on this many (0 = all), sampled with seed 0")
    ap.add_argument("--rank", type=int, default=8)
    ap.add_argument("--scale", type=float, default=2.0)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--accum", type=int, default=4)
    ap.add_argument("--eval-every", type=int, default=50, help="in updates")
    ap.add_argument("--eval-n", type=int, default=40)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--new-rows", type=int, default=N_NEW, help="trainable new-token rows from id 151665 (0: none, e.g. Mellum)")
    ap.add_argument("--lora-layers", type=int, default=0, help="LoRA on the last N layers (0: all)")
    ap.add_argument("--lora-keys", choices=["all-linear", "default"], default="all-linear",
                    help="all-linear: attention and MLP projections (dense models); default: mlx-lm's choice (MoE models)")
    ap.add_argument("--resume", default="", help="adapters.safetensors to start from (optimizer state starts fresh)")
    ap.add_argument("--start-example", type=int, default=0, help="skip this many shuffled examples (what an earlier run used)")
    ap.add_argument("--checkpoint-above", type=int, default=0,
                    help="gradient checkpointing only for examples longer than this many tokens (0: always)")
    ap.add_argument("--marker", default="<｜tool▁calls▁begin｜>", help="the token that starts a tool call, for the hit rate")
    ap.add_argument("--cache-limit-gb", type=float, default=0,
                    help="cap MLX's cache of freed buffers (0: MLX's default, which can grow far past the peak)")
    a = ap.parse_args()
    apply_cache_limit(a.cache_limit_gb)
    out = Path(a.out)
    if out.exists():
        raise SystemExit(f"{out} exists: train into a new folder")
    out.mkdir(parents=True)
    random.seed(a.seed); mx.random.seed(a.seed)

    model_dir = Path(a.model).expanduser()
    model, _ = load(str(model_dir))
    tok = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
    model.freeze()
    lora = {"rank": a.rank, "scale": a.scale, "dropout": 0.0}
    if a.lora_keys == "all-linear":
        lora["keys"] = LORA_KEYS
    n_layers = a.lora_layers or len(model.model.layers)
    linear_to_lora_layers(model, n_layers, lora)
    if a.new_rows:
        model.model.embed_tokens = RowDeltaEmbedding(model.model.embed_tokens, START, a.new_rows)
        model.lm_head = RowDeltaHead(model.lm_head, START, a.new_rows)
    if a.resume:
        model.load_weights(a.resume, strict=False)
        print(f"resumed from {a.resume}", flush=True)
    marker = tok.token_to_id(a.marker)
    assert marker is not None, f"{a.marker} is not a single token in this tokenizer"
    ckpt, _ = switchable_checkpoint(model.model.layers[0])
    n_train = sum(v.size for _, v in tree_flatten(model.trainable_parameters()))
    print(f"trainable parameters: {n_train:,}", flush=True)

    def encode(row):
        p = tok.encode(row["prompt"], add_special_tokens=False).ids
        c = tok.encode(row["completion"], add_special_tokens=False).ids
        return mx.array(p + c), len(p)

    train, valid = [], []
    for spec in a.data:
        path, start, n = split_range(spec)
        train += pick_examples(read_pairs(path, "train"), a.seed, start, n)
    for path in eval_paths(a.data, a.eval_skip):
        valid += read_pairs(path, "valid")
    modes = {x for x in a.modes.split(",") if x}
    train, valid = keep_modes(train, modes), keep_modes(valid, modes)
    names = {x for x in a.repeat_calls.split(",") if x}
    train = repeat_calls(train, names, a.repeat_times)
    train = repeat_matching(train, a.repeat_match, a.repeat_match_times)
    train = pick_examples(train, a.seed, a.start_example, a.examples)
    valid = random.Random(1).sample(valid, min(a.eval_n, len(valid)))
    # the marker check needs examples that start a call
    print(f"train {len(train)} examples, {sum(r['tokens'] for r in train):,} tokens; eval {len(valid)}", flush=True)

    def evaluate(step):
        losses, hit, total = [], 0, 0
        for row in valid:
            ids, n_p = encode(row)
            h = model.model(ids[None, :-1])[0, n_p - 1:]
            logits = model.lm_head(h)
            targets = ids[n_p:]
            losses.append(nn.losses.cross_entropy(logits, targets).mean().item())
            h1, t1 = marker_hits(logits, targets, marker)
            hit, total = hit + h1, total + t1
        rec = {"update": step, "val_loss": round(sum(losses) / len(losses), 5),
               "marker_hits": hit, "marker_positions": total, "marker_rate": round(hit / max(total, 1), 4)}
        print("[eval]", json.dumps(rec), flush=True)
        return rec

    opt = optim.AdamW(learning_rate=a.lr, weight_decay=0.0)
    sep = tok.token_to_id("<｜tool▁sep｜>")
    loss_and_grad = nn.value_and_grad(
        model, lambda m, ids, n_p: completion_loss(m, ids, n_p, sep=sep, decision_weight=a.decision_weight))
    log = {"settings": vars(a), "trainable_parameters": n_train, "train": [], "eval": [evaluate(0)]}

    def save(name):
        mx.save_safetensors(str(out / name), dict(tree_flatten(model.trainable_parameters())))

    acc_grads, acc_loss, step, t0 = None, 0.0, 0, time.time()
    n_updates = len(train) // a.accum
    for i, row in enumerate(train):
        ids, n_p = encode(row)
        ckpt["on"] = ids.size > a.checkpoint_above
        loss, grads = loss_and_grad(model, ids, n_p)
        acc_grads = grads if acc_grads is None else nn.utils.tree_map(lambda x, y: x + y, acc_grads, grads)
        acc_loss += loss.item()
        if (i + 1) % a.accum:
            continue
        opt.update(model, nn.utils.tree_map(lambda g: g / a.accum, acc_grads))
        mx.eval(model.parameters(), opt.state)
        step += 1
        mins = (time.time() - t0) / 60
        print(f"[train] update {step}/{n_updates}: loss {acc_loss / a.accum:.4f} | {mins:.1f} min, "
              f"~{mins / step * (n_updates - step):.0f} min left, peak {mx.get_peak_memory() / 1e9:.1f} GB", flush=True)
        log["train"].append({"update": step, "loss": round(acc_loss / a.accum, 5)})
        acc_grads, acc_loss = None, 0.0
        if step % a.eval_every == 0 or step == n_updates:
            log["eval"].append(evaluate(step))
            save(f"{step:04d}_adapters.safetensors")
            (out / "log.json").write_text(json.dumps(log, indent=1))
    save("adapters.safetensors")
    (out / "adapter_config.json").write_text(json.dumps({
        "fine_tune_type": "lora", "num_layers": n_layers, "lora_parameters": lora,
        "new_rows": {"start": START, "n": a.new_rows}}, indent=1))
    (out / "log.json").write_text(json.dumps(log, indent=1))
    print("=== TRAINING DONE", flush=True)


if __name__ == "__main__":
    main()
