"""Home episodes become training rows only when the episode passed, and a step whose call errored is not taught."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from home_env import TOOLS  # noqa: E402
from home_rows import episode_rows  # noqa: E402


def call(name, args, cid="c1"):
    return {"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


def episode(ok=True, thinking="off", error_first=False, reply="The kitchen light is on.", reasoning=""):
    msgs = [{"role": "system", "content": "You are a home assistant."},
            {"role": "user", "content": "Turn on the kitchen light."}]
    if error_first:
        msgs += [{"role": "assistant", "content": "", "tool_calls": [call("turn_on", {"entity_id": "light.kitchn"})]},
                 {"role": "tool", "tool_call_id": "c1", "content": '{"error": "no device light.kitchn"}'}]
    a = {"role": "assistant", "content": "", "tool_calls": [call("turn_on", {"entity_id": "light.kitchen"})]}
    if reasoning:
        a["reasoning_content"] = reasoning
    msgs += [a, {"role": "tool", "tool_call_id": "c1", "content": '{"ok": true}'},
             {"role": "assistant", "content": reply}]
    return {"i": 0, "seed": 1, "split": "train", "kind": "action", "ok": ok, "thinking": thinking,
            "messages": msgs, "tools": TOOLS}


def test_a_failed_episode_gives_no_rows():
    rows, why = episode_rows(episode(ok=False))
    assert rows == [] and why["episode-failed"] == 1


def test_an_off_episode_teaches_each_step_in_off_mode_only():
    rows, _ = episode_rows(episode())
    assert len(rows) == 2 and {r["mode"] for r in rows} == {"off"}
    assert "light.kitchen" in rows[0]["completion"] and "<｜tool▁calls▁begin｜>" in rows[0]["completion"]
    assert rows[1]["completion"].startswith("The kitchen light is on.")


def test_an_errored_step_is_not_taught_but_stays_in_history():
    rows, why = episode_rows(episode(error_first=True))
    assert len(rows) == 2 and why["errored-step-skipped"] == 1
    assert all("light.kitchn\"}" not in r["completion"] for r in rows)
    assert "light.kitchn" in rows[0]["prompt"]


def test_an_on_episode_teaches_both_modes_with_thinking_on():
    rows, _ = episode_rows(episode(thinking="on", reasoning="The user wants the kitchen light."))
    on = [r for r in rows if r["mode"] == "on"]
    assert {r["mode"] for r in rows} == {"on", "off"}
    assert "The user wants the kitchen light." in on[0]["completion"]


def test_a_long_reply_drops_the_episode():
    rows, why = episode_rows(episode(reply="word " * 200))
    assert rows == [] and why["reply-too-long"] == 1


def test_an_episode_graded_before_the_call_rule_is_dropped_when_it_made_no_call():
    ep = episode()
    ep["messages"] = ep["messages"][:2] + [{"role": "assistant", "content": "The kitchen light is on."}]
    rows, why = episode_rows(ep)
    assert rows == [] and why["no-call-on-a-tool-task"] == 1
