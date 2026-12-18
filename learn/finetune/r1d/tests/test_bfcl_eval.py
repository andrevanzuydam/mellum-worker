"""The BFCL check: a reply's calls match the ground truth by name and by allowed values, in any order for parallel
calls, and an irrelevance case passes only with no call."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from bfcl_eval import calls_match, openai_tools, value_ok  # noqa: E402

FUNC = [{"name": "math.hypot", "description": "d", "parameters": {"type": "dict", "required": ["x", "y"], "properties": {
    "x": {"type": "integer"}, "y": {"type": "float"}, "z": {"type": "tuple", "items": {"type": "any"}}}}}]


def test_tools_become_openai_shape_with_safe_names():
    tools, names = openai_tools(FUNC)
    f = tools[0]["function"]
    assert f["name"] == "math_hypot" and names["math_hypot"] == "math.hypot"
    assert f["parameters"]["type"] == "object"
    assert f["parameters"]["properties"]["y"]["type"] == "number"
    assert f["parameters"]["properties"]["z"]["type"] == "array"
    assert "type" not in f["parameters"]["properties"]["z"]["items"]


def test_values_match_loosely_like_bfcl():
    assert value_ok(5, [5]) and value_ok(5.0, [5]) and value_ok(5, [5.0])
    assert value_ok("New York, NY", ["new york, ny"]) and not value_ok("Boston", ["new york, ny"])
    assert value_ok([1, 2], [[1, 2]]) and not value_ok([2, 1], [[1, 2]])
    assert value_ok({"size": "Large"}, [{"size": ["large"], "milk": ["", "oat"]}])
    assert not value_ok({"size": "large", "sugar": "yes"}, [{"size": ["large"]}])


def test_calls_match_by_name_and_args_and_optional_params():
    truth = [{"math.hypot": {"x": [4], "y": [5], "z": ["", 0]}}]
    names = {"math_hypot": "math.hypot"}
    assert calls_match([("math_hypot", {"x": 4, "y": 5})], truth, names)
    assert calls_match([("math_hypot", {"x": 4, "y": 5, "z": 0})], truth, names)
    assert not calls_match([("math_hypot", {"x": 4})], truth, names)
    assert not calls_match([("math_hypot", {"x": 4, "y": 5, "w": 1})], truth, names)
    assert not calls_match([("other", {"x": 4, "y": 5})], truth, names)
    assert not calls_match([], truth, names)


def test_parallel_calls_match_in_any_order_and_count_must_agree():
    truth = [{"play": {"artist": ["Taylor Swift"]}}, {"play": {"artist": ["Maroon 5"]}}]
    names = {"play": "play"}
    assert calls_match([("play", {"artist": "Maroon 5"}), ("play", {"artist": "Taylor Swift"})], truth, names)
    assert not calls_match([("play", {"artist": "Maroon 5"})], truth, names)
    assert not calls_match([("play", {"artist": "Maroon 5"}), ("play", {"artist": "Maroon 5"})], truth, names)


def test_a_parameter_named_type_is_a_name_not_a_keyword():
    f = [{"name": "f", "parameters": {"type": "dict", "properties": {
        "type": {"type": "string", "enum": ["a", "b"]}, "items": {"type": "dict", "properties": {"n": {"type": "float"}}}}}}]
    p = openai_tools(f)[0][0]["function"]["parameters"]
    assert p["properties"]["type"] == {"type": "string", "enum": ["a", "b"]}
    assert p["properties"]["items"]["properties"]["n"]["type"] == "number"


def test_sample_can_take_chosen_categories_with_the_same_cases():
    from bfcl_eval import sample
    some = sample(5, ["multiple", "irrelevance"])
    assert {c for c, _, _ in some} == {"multiple", "irrelevance"} and len(some) == 10
    full = [r["id"] for c, r, _ in sample(5) if c == "multiple"]
    assert [r["id"] for c, r, _ in some if c == "multiple"] == full


def test_a_seed_draws_a_different_sample_of_the_same_categories():
    from bfcl_eval import sample
    a = [r["id"] for _, r, _ in sample(10, ["multiple"])]
    b = [r["id"] for _, r, _ in sample(10, ["multiple"], seed=1)]
    assert len(b) == 10 and a != b and len(set(a) & set(b)) < 5
