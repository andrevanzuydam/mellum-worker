"""Supervised examples in the DeepSeek tool format, cut from passing runs."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from build_sft import examples, render  # noqa: E402

TOOLS = [{"type": "function", "function": {"name": "read", "parameters": {"type": "object"}}}]
CALL = [{"id": "c0", "type": "function", "function": {"name": "read", "arguments": "{\"path\": \"a.py\"}"}}]
MSGS = [
    {"role": "system", "content": "Work."},
    {"role": "user", "content": "Fix a.py."},
    {"role": "assistant", "content": "", "reasoning_content": "Look first.", "tool_calls": CALL},
    {"role": "tool", "content": "x = 1"},
    {"role": "assistant", "content": "Done.", "reasoning_content": "It is fine."},
]


def test_one_example_per_scored_step_prompt_ends_in_open_thinking():
    ex = examples(MSGS, [2, 4], TOOLS, failed=set(), modes=("on",))
    assert len(ex) == 2
    assert ex[0]["prompt"].endswith("<｜User｜>Fix a.py.<｜Assistant｜><｜think▁on｜><think>\n")
    assert ex[0]["completion"] == ("Look first.\n</think>\n\n<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>function"
                                   "<｜tool▁sep｜>read\n```json\n{\"path\": \"a.py\"}\n```<｜tool▁call▁end｜>"
                                   "<｜tool▁calls▁end｜><｜end▁of▁sentence｜>")
    assert ex[1]["prompt"].endswith("<｜tool▁output▁begin｜>x = 1<｜tool▁output▁end｜><｜tool▁outputs▁end｜>"
                                    "<｜Assistant｜><｜think▁on｜><think>\n")
    assert ex[1]["completion"] == "It is fine.\n</think>\n\nDone.<｜end▁of▁sentence｜>"


def test_prompt_plus_completion_is_the_full_rendered_conversation_with_thinking_on_the_last_turn():
    ex = examples(MSGS, [4], TOOLS, failed=set(), modes=("on",))[0]
    whole = render(MSGS, TOOLS)
    assert (ex["prompt"] + ex["completion"]).replace("<｜think▁on｜><think>\nIt is fine.\n</think>\n\n", "") == whole


def test_a_step_whose_call_failed_is_not_taught():
    assert [e["step"] for e in examples(MSGS, [2, 4], TOOLS, failed={2}, modes=("on",))] == [4]


def test_history_keeps_no_thinking():
    ex = examples(MSGS, [4], TOOLS, failed=set())[0]
    assert "Look first." not in ex["prompt"]


def test_held_out_suites_are_refused():
    from build_sft import held_out
    for s in ("easy", "medium", "hard", "satyrn-agentclinic-repair-depth-2", "py3.14-zstd-archive"):
        assert held_out(s), s
    for s in ("tt-log-analyser", "py3.14-zstd-bytes", "satyrn-format_number"):
        assert not held_out(s), s


def test_each_step_gives_both_modes_and_off_drops_only_the_thinking():
    on, off = examples(MSGS, [4], TOOLS, failed=set())
    assert (on["mode"], off["mode"]) == ("on", "off")
    assert off["prompt"].endswith("<｜Assistant｜><｜think▁off｜><think>\n\n</think>\n\n")
    assert off["completion"] == "Done.<｜end▁of▁sentence｜>"
    assert on["completion"].endswith(off["completion"])
    assert on["prompt"].removesuffix("<｜think▁on｜><think>\n") == off["prompt"].removesuffix("<｜think▁off｜><think>\n\n</think>\n\n")


MELLUM_TEMPLATE = Path.home() / "projects/mellum-worker/.models/Mellum2.1-12B-A2.5B-Thinking-6bit/chat_template.jinja"


def test_mellum_format_both_modes_match_its_own_template():
    from build_sft import Format
    fmt = Format.load("mellum", MELLUM_TEMPLATE)
    on2, off2, on4, off4 = examples(MSGS, [2, 4], TOOLS, failed=set(), fmt=fmt)
    assert on2["prompt"].endswith("<|im_start|>assistant\n")
    assert on2["completion"] == ('<think>\nLook first.\n</think>\n\n<tool_call>\n{"name": "read", "arguments": {"path": "a.py"}}'
                                 '\n</tool_call><|im_end|>\n')
    assert off2["prompt"].endswith("<|im_start|>assistant\n<think>\n\n</think>\n\n")
    assert off2["completion"] == '<tool_call>\n{"name": "read", "arguments": {"path": "a.py"}}\n</tool_call><|im_end|>\n'
    assert "Look first." in on4["prompt"]       # on: earlier thinking stays in history, as Mellum sees it
    assert "Look first." not in off4["prompt"]  # off: no thinking was ever produced
    assert off4["completion"] == "Done.<|im_end|>\n"


def test_switch_point_counts_the_students_turns_before_the_teachers_first_request():
    from build_sft import switch_point
    student = {"type": "provider_request", "payload": {"model": "r1d", "messages": [
        {"role": "user", "content": "go"}]}}
    teacher = {"type": "provider_request", "payload": {"model": "mellum", "messages": [
        {"role": "user", "content": "go"}, {"role": "assistant", "content": "", "tool_calls": CALL},
        {"role": "tool", "content": "x"}, {"role": "assistant", "content": "", "tool_calls": CALL},
        {"role": "tool", "content": "ENOENT"}]}}
    assert switch_point([student, student, teacher, teacher], "mellum") == 2
    assert switch_point([student, student], "mellum") is None


def test_only_the_teachers_steps_after_the_switch_are_kept():
    from build_sft import teacher_steps
    msgs = [{"role": "user"}, {"role": "assistant"}, {"role": "tool"}, {"role": "assistant"}, {"role": "tool"},
            {"role": "assistant"}, {"role": "tool"}, {"role": "assistant"}]
    assert teacher_steps(msgs, [1, 3, 5, 7], students=2) == [5, 7]
    assert teacher_steps(msgs, [1, 3, 5, 7], students=0) == [1, 3, 5, 7]


def test_a_step_that_writes_python_that_does_not_parse_is_bad():
    from build_sft import writes_bad_python
    good = {"role": "assistant", "tool_calls": [{"function": {"name": "write", "arguments":
            '{"path": "a.py", "content": "def f():\\n    return 1\\n"}'}}]}
    bad = {"role": "assistant", "tool_calls": [{"function": {"name": "write", "arguments":
           '{"path": "a.py", "content": "def f(:\\n"}'}}]}
    text = {"role": "assistant", "tool_calls": [{"function": {"name": "write", "arguments":
            '{"path": "notes.md", "content": "def f(:"}'}}]}
    assert not writes_bad_python(good) and writes_bad_python(bad) and not writes_bad_python(text)
    assert not writes_bad_python({"role": "assistant", "content": "done"})


def test_a_call_with_no_arguments_is_never_taught():
    """Pi rejects a call whose JSON does not parse ("Invalid arguments") before it runs, so no tool
    result marks it failed, and the next request carries it as `{}`. Taught, it is an empty call."""
    from build_sft import calls_with_no_arguments
    empty = {"role": "assistant", "tool_calls": [{"function": {"name": "edit", "arguments": "{}"}}]}
    blank = {"role": "assistant", "tool_calls": [{"function": {"name": "bash", "arguments": ""}}]}
    real = {"role": "assistant", "tool_calls": [{"function": {"name": "read", "arguments": '{"path": "a.py"}'}}]}
    assert calls_with_no_arguments(empty) and calls_with_no_arguments(blank)
    assert not calls_with_no_arguments(real)
    assert not calls_with_no_arguments({"role": "assistant", "content": "done"})


def test_a_takeover_run_counts_only_when_tests_and_quality_both_pass():
    from build_sft import takeover_run_ok
    assert takeover_run_ok({"passed": True, "tests_passed": True, "quality_ok": True})
    assert not takeover_run_ok({"passed": False, "tests_passed": True, "quality_ok": False})
    assert not takeover_run_ok({"passed": False, "tests_passed": False, "quality_ok": True})
    assert not takeover_run_ok({})


def test_the_basic_coding_check_is_never_trained_on():
    from build_sft import held_out
    assert held_out("bc-clamp") and held_out("bc-temperature")
    assert not held_out("e-word-freq-line-1")


def _call(name, **args):
    import json
    return {"id": name, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


def _turn(*calls):
    return {"role": "assistant", "content": "", "tool_calls": list(calls)}


def test_a_taught_read_of_a_file_already_in_the_context_is_cut_from_the_conversation():
    from build_sft import drop_repeat_reads
    msgs = [{"role": "user", "content": "go"},
            _turn(_call("write", path="a.py", content="x = 1\n")), {"role": "tool", "content": "ok"},  # 1 student
            _turn(_call("bash", command="pytest")), {"role": "tool", "content": "SyntaxError"},       # 3 teacher
            _turn(_call("read", path="./a.py")), {"role": "tool", "content": "x = 1\n"},             # 5 repeat read
            _turn(_call("edit", path="a.py", oldText="1", newText="2")), {"role": "tool", "content": "ok"},  # 7
            _turn(_call("read", path="b.py")), {"role": "tool", "content": "y"},                     # 9 first read
            {"role": "assistant", "content": "Done."}]                                              # 11
    out, scored, failed, dropped = drop_repeat_reads(msgs, [3, 5, 7, 9, 11], {9})
    assert dropped == 1
    assert [m["role"] for m in out] == ["user", "assistant", "tool", "assistant", "tool", "assistant", "tool",
                                        "assistant", "tool", "assistant"]
    assert out[5]["tool_calls"][0]["function"]["name"] == "edit"
    assert scored == [3, 5, 7, 9] and failed == {7}


def test_a_read_mixed_with_another_call_or_made_by_the_student_stays():
    from build_sft import drop_repeat_reads
    msgs = [{"role": "user", "content": "go"},
            _turn(_call("read", path="a.py")), {"role": "tool", "content": "x"},                     # 1 student
            _turn(_call("read", path="a.py")), {"role": "tool", "content": "x"},                     # 3 student repeat
            _turn(_call("read", path="a.py"), _call("bash", command="pytest")),                      # 5 mixed
            {"role": "tool", "content": "x"}, {"role": "tool", "content": "red"}]
    out, scored, failed, dropped = drop_repeat_reads(msgs, [5], set())
    assert dropped == 0 and out == msgs and scored == [5]


def test_a_run_where_the_teacher_repeats_one_call_three_times_with_no_change_between_is_a_loop():
    from build_sft import teacher_loops
    run = lambda: (_turn(_call("bash", command="pytest -v")), {"role": "tool", "content": "red"})  # noqa: E731
    edit = (_turn(_call("edit", path="a.py", oldText="1", newText="2")), {"role": "tool", "content": "ok"})
    msgs = [{"role": "user", "content": "go"}, *run(), *run(), *edit, *run(), *run()]
    # twice, a change, twice: work, not a loop
    assert not teacher_loops(msgs, [1, 3, 5, 7, 9])
    msgs += [*run()]
    assert teacher_loops(msgs, [1, 3, 5, 7, 9, 11])
    # the student's own repeats before the take-over are not the teacher's loop
    assert not teacher_loops(msgs, [11])
