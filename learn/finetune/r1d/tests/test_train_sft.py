"""The training loss counts the completion only, and the marker check reads the right positions."""
import sys
from pathlib import Path

import mlx.core as mx
import mlx.nn as nn
from mlx_lm.models.qwen2 import Model, ModelArgs

sys.path.insert(0, str(Path(__file__).parent.parent))
from train_sft import completion_loss, marker_hits, pick_examples, switchable_checkpoint  # noqa: E402

mx.random.seed(0)
ARGS = ModelArgs(model_type="qwen2", hidden_size=16, num_hidden_layers=1, intermediate_size=32, num_attention_heads=2,
                 rms_norm_eps=1e-6, vocab_size=20, num_key_value_heads=1, tie_word_embeddings=False)


def test_loss_is_mean_cross_entropy_over_completion_tokens_only():
    model = Model(ARGS)
    ids, n_prompt = mx.array([1, 2, 3, 4, 5, 6, 7]), 4
    logits = model(ids[None, :-1])[0]
    want = nn.losses.cross_entropy(logits[n_prompt - 1:], ids[n_prompt:]).mean()
    assert mx.allclose(completion_loss(model, ids, n_prompt), want, atol=1e-5)


def test_marker_hits_counts_marker_targets_the_model_ranks_first():
    logits = mx.zeros((4, 20))
    logits = logits.at[1, 17].add(5.0).at[3, 2].add(5.0)
    targets = mx.array([3, 17, 9, 17])  # markers (id 17) at positions 1 and 3; only position 1 is ranked first
    assert marker_hits(logits, targets, marker=17) == (1, 2)


def test_a_resumed_run_takes_exactly_the_examples_the_first_run_skipped():
    import random
    rows = [{"i": i} for i in range(50)]
    first = pick_examples(rows, seed=0, start=0, count=20)
    rest = pick_examples(rows, seed=0, start=20, count=0)
    ref = list(rows); random.seed(0); random.shuffle(ref)  # what the first v2 run did
    assert first == ref[:20] and rest == ref[20:]
    assert len(rest) == 30 and not {r["i"] for r in first} & {r["i"] for r in rest}
    assert rows == [{"i": i} for i in range(50)]  # the caller's list is not shuffled in place


def test_checkpointing_switches_per_example_and_leaves_the_gradients_unchanged(monkeypatch):
    """Checkpointing reruns each layer's forward in the backward pass: worth it only for long examples."""
    model = Model(ARGS); model.freeze(); model.model.layers[0].self_attn.q_proj.unfreeze()
    ids = mx.array([1, 2, 3, 4, 5, 6, 7])
    grad = lambda: nn.value_and_grad(model, completion_loss)(model, ids, 4)[1]
    plain = grad()
    calls = []
    real = mx.checkpoint
    monkeypatch.setattr(mx, "checkpoint", lambda f: calls.append(1) or real(f))
    state, restore = switchable_checkpoint(model.model.layers[0])
    try:
        state["on"] = False
        off = grad()
        assert calls == []
        state["on"] = True
        on = grad()
        assert calls
    finally:
        restore()
    for g in (off, on):
        assert all(mx.allclose(a, b, atol=1e-6) for a, b in zip(nn.utils.tree_flatten(g), nn.utils.tree_flatten(plain))
                   for a, b in [(a[1], b[1])])


def test_a_data_source_may_name_how_many_rows_to_take():
    from train_sft import split_source
    assert split_source("r1d/data_sft_v2@1200") == ("r1d/data_sft_v2", 1200)
    assert split_source("r1d/data_takeover_b1") == ("r1d/data_takeover_b1", 0)


def test_first_call_reads_the_tool_name_after_thinking():
    from train_sft import first_call
    call = "<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>function<｜tool▁sep｜>edit\n```json\n{}\n```"
    assert first_call("look first\n</think>\n\n" + call) == "edit"
    assert first_call("just text, no call") is None


def test_repeat_calls_adds_copies_of_rows_whose_first_call_is_named():
    from train_sft import repeat_calls
    edit = {"completion": "<｜tool▁sep｜>edit\n"}
    read = {"completion": "<｜tool▁sep｜>read\n"}
    out = repeat_calls([edit, read], {"edit", "write"}, 3)
    assert out.count(edit) == 3 and out.count(read) == 1
    assert repeat_calls([edit, read], set(), 3) == [edit, read]


def test_keep_modes_drops_rows_of_other_thinking_modes():
    from train_sft import keep_modes
    on, off = {"mode": "on"}, {"mode": "off"}
    assert keep_modes([on, off, on], {"on"}) == [on, on]
    assert keep_modes([on, off], set()) == [on, off]


def test_repeat_matching_weights_rows_whose_tool_call_has_an_escaped_empty_string():
    from train_sft import repeat_matching
    sep = "<｜tool▁sep｜>write\n```json\n"
    empty = {"completion": 'think \\"\\" here\n</think>' + sep + '{"content":"x = \\"\\"\\n"}\n```'}
    triple = {"completion": sep + '{"content":"\\"\\"\\"Doc.\\"\\"\\"\\n"}\n```'}
    plain = {"completion": sep + '{"content":"x = 1\\n"}\n```'}
    rows = [empty, triple, plain]
    out = repeat_matching(rows, r'(?<!\\")\\"\\"(?!\\")', 3)
    assert out.count(empty) == 3 and out.count(triple) == 1 and out.count(plain) == 1
    assert repeat_matching(rows, "", 3) == rows
    thinking_only = {"completion": 'x = \\"\\"\n</think>no call'}
    assert repeat_matching([thinking_only], r'(?<!\\")\\"\\"(?!\\")', 3) == [thinking_only]


def test_decision_weight_adds_the_cross_entropy_of_each_tool_name_token():
    # A long fill step's tool name is 1 of hundreds of completion tokens; a read step's is 1 of about 25. The weight
    # gives the token after each tool separator (the tool's name) its own term, so the choice of tool is learned at
    # the same strength whatever follows it.
    model = Model(ARGS)
    sep = 9
    ids, n_prompt = mx.array([1, 2, 3, 4, 9, 5, 6, 7, 9, 8, 3]), 4  # completion 9 5 6 7 9 8 3: names 5 and 8
    logits = model(ids[None, :-1])[0][n_prompt - 1:]
    ce = nn.losses.cross_entropy(logits, ids[n_prompt:])
    want = ce.mean() + 2.0 * (ce[1] + ce[5]) / 2
    assert mx.allclose(completion_loss(model, ids, n_prompt, sep=sep, decision_weight=2.0), want, atol=1e-5)
    assert mx.allclose(completion_loss(model, ids, n_prompt, sep=sep, decision_weight=0.0), ce.mean(), atol=1e-5)
    plain = mx.array([1, 2, 3, 4, 5, 6, 7])
    assert mx.allclose(completion_loss(model, plain, 4, sep=sep, decision_weight=2.0), completion_loss(model, plain, 4),
                       atol=1e-5), "a completion with no tool call is unchanged"


def test_cache_limit_caps_mlx_buffer_cache_and_zero_leaves_the_default():
    from train_sft import apply_cache_limit
    before = mx.set_cache_limit(0)
    mx.set_cache_limit(before)
    try:
        assert apply_cache_limit(3) == 3 * 1024**3
        assert mx.set_cache_limit(before) == 3 * 1024**3, "the cap is what MLX now holds"
        assert apply_cache_limit(0) is None
        assert mx.set_cache_limit(before) == before, "0 leaves MLX's own limit alone"
    finally:
        mx.set_cache_limit(before)


def test_eval_skip_leaves_a_sets_valid_rows_out_of_the_eval_sample():
    from train_sft import eval_paths
    specs = ["r1d/data_ct3_b1_sq", "r1d/data_ocr_b1@2000"]
    assert eval_paths(specs, []) == ["r1d/data_ct3_b1_sq", "r1d/data_ocr_b1"]
    assert eval_paths(specs, ["r1d/data_ocr_b1"]) == ["r1d/data_ct3_b1_sq"]
    assert eval_paths(specs, ["r1d/data_ocr_b1/"]) == ["r1d/data_ct3_b1_sq"]


def test_a_data_source_may_skip_the_rows_an_earlier_run_took():
    from train_sft import pick_examples, split_range
    assert split_range("r1d/data_ocr_b1@2000:4000") == ("r1d/data_ocr_b1", 2000, 4000)
    assert split_range("r1d/data_ocr_b1@2000") == ("r1d/data_ocr_b1", 0, 2000)
    assert split_range("r1d/data_ocr_b1") == ("r1d/data_ocr_b1", 0, 0)
    rows = list(range(100))
    seen = pick_examples(rows, 0, 0, 20)
    fresh = pick_examples(rows, 0, 20, 30)
    assert not set(seen) & set(fresh) and len(fresh) == 30
