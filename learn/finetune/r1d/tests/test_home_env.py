"""The simulated home runs the home tools against device state, and the grader judges a whole episode by the end state."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import json  # noqa: E402

from home_env import Home, grade, look_answer, look_summary, make_tasks, run_episode, run_gold  # noqa: E402

MIRAGE = {"scene": {"setting": "front porch", "time_of_day": "night", "lighting": "dim"},
          "objects": [{"id": 1, "name": "person", "bbox": [1, 2, 3, 4], "score": 0.8, "mask": [1, 2],
                       "position": "center"},
                      {"id": 2, "name": "box", "bbox": [5, 6, 7, 8], "score": 0.2, "mask": [3, 4]}],
          "text": [{"string": "PARCEL DELIVERED", "bbox": [0, 0, 1, 1], "score": 0.9}]}


def home():
    return Home({
        "light.kitchen": {"kind": "light", "name": "kitchen light", "state": "off"},
        "climate.bedroom": {"kind": "climate", "name": "bedroom heater", "state": "heat", "temperature": 19},
        "sensor.outside_temperature": {"kind": "sensor", "name": "outside temperature", "state": "14", "unit": "°C"},
        "lock.front_door": {"kind": "lock", "name": "front door lock", "state": "locked"},
        "camera.porch": {"kind": "camera", "name": "porch camera", "view": MIRAGE},
    })


def test_turn_on_changes_state():
    h = home()
    out = h.call("turn_on", {"entity_id": "light.kitchen"})
    assert h.devices["light.kitchen"]["state"] == "on"
    assert "error" not in out


def test_unknown_device_is_an_error_and_changes_nothing():
    h = home()
    before = h.snapshot()
    out = h.call("turn_on", {"entity_id": "light.garage"})
    assert "error" in out and "light.garage" in out
    assert h.snapshot() == before


def test_wrong_kind_is_an_error():
    h = home()
    assert "error" in h.call("set_temperature", {"entity_id": "light.kitchen", "temperature": 20})
    assert "error" in h.call("unlock", {"entity_id": "light.kitchen"})


def test_unknown_tool_is_an_error():
    assert "error" in home().call("bash", {"command": "ls"})


def test_look_summary_keeps_words_and_drops_geometry():
    s = look_summary(MIRAGE)
    assert "front porch" in s and "night" in s and "person" in s and "PARCEL DELIVERED" in s
    assert "bbox" not in s and "mask" not in s and "[1, 2" not in s
    assert "box" not in s.replace("PARCEL", "")  # an object below the score floor is left out


def test_look_tool_returns_the_summary():
    out = home().call("look", {"entity_id": "camera.porch"})
    assert "person" in out and "PARCEL DELIVERED" in out


def task(**kw):
    base = {"prompt": "x", "kind": "action", "goal": {}, "answer": [], "calls": "any"}
    return {**base, **kw}


def test_grade_passes_when_goal_met():
    h = home()
    h.call("turn_on", {"entity_id": "light.kitchen"})
    t = task(goal={"light.kitchen": {"state": "on"}})
    assert grade(t, home(), h, [("turn_on", {"entity_id": "light.kitchen"})], "Done, the kitchen light is on.")["ok"]


def test_grade_fails_when_another_device_changed():
    h = home()
    h.call("turn_on", {"entity_id": "light.kitchen"})
    h.call("unlock", {"entity_id": "lock.front_door"})
    t = task(goal={"light.kitchen": {"state": "on"}})
    r = grade(t, home(), h, [], "ok")
    assert not r["ok"] and "lock.front_door" in r["why"]


def test_grade_fails_a_tool_call_on_a_chat_task():
    t = task(kind="chat", calls="none", answer=["4"])
    h = home()
    h.call("get_state", {"entity_id": "light.kitchen"})
    assert not grade(t, home(), h, [("get_state", {"entity_id": "light.kitchen"})], "4")["ok"]
    assert grade(t, home(), home(), [], "2 plus 2 is 4.")["ok"]


def test_grade_fails_a_query_answer_missing_the_value():
    t = task(kind="query", answer=["14"])
    assert not grade(t, home(), home(), [("get_state", {"entity_id": "sensor.outside_temperature"})], "It's mild.")["ok"]
    assert grade(t, home(), home(), [("get_state", {"entity_id": "sensor.outside_temperature"})], "It's 14 °C.")["ok"]


def test_grade_fails_a_repeated_identical_call():
    h = home()
    h.call("turn_on", {"entity_id": "light.kitchen"})
    t = task(goal={"light.kitchen": {"state": "on"}})
    calls = [("turn_on", {"entity_id": "light.kitchen"})] * 3
    r = grade(t, home(), h, calls, "Done.")
    assert not r["ok"] and "repeat" in r["why"]


def test_grade_fails_an_empty_answer():
    h = home()
    h.call("turn_on", {"entity_id": "light.kitchen"})
    t = task(goal={"light.kitchen": {"state": "on"}})
    assert not grade(t, home(), h, [("turn_on", {"entity_id": "light.kitchen"})], "  ")["ok"]


def test_tasks_are_deterministic_and_the_split_is_disjoint():
    a, b = make_tasks(seed=3, n=200, split="train"), make_tasks(seed=3, n=200, split="train")
    assert [t["prompt"] for t in a] == [t["prompt"] for t in b]
    held = make_tasks(seed=3, n=200, split="held")
    assert {t["template"] for t in a}.isdisjoint({t["template"] for t in held})
    assert {t["home_id"] for t in a}.isdisjoint({t["home_id"] for t in held})


def test_tasks_cover_every_kind():
    kinds = {t["kind"] for t in make_tasks(seed=1, n=300, split="train")}
    assert kinds >= {"action", "query", "look", "multi", "missing", "chat"}


def test_every_task_is_solved_by_its_gold_calls():
    for split in ("train", "held"):
        for t in make_tasks(seed=7, n=300, split=split):
            r = run_gold(t)
            assert r["ok"], (t["prompt"], r["why"])


def test_a_task_carries_its_tools_and_system_prompt():
    t = make_tasks(seed=2, n=5, split="train")[0]
    names = {x["function"]["name"] for x in t["tools"]}
    assert {"turn_on", "turn_off", "get_state", "look"} <= names
    assert all(eid in t["system"] for eid in t["devices"])


def scripted(*replies):
    it = iter(replies)
    seen = []

    def ask(messages, tools):
        seen.append([dict(m) for m in messages])
        return next(it)
    ask.seen = seen
    return ask


def call_msg(name, args):
    return {"role": "assistant", "content": "", "tool_calls": [
        {"id": "c1", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}


def test_episode_runs_calls_and_grades_the_end_state():
    t = next(x for x in make_tasks(seed=4, n=50, split="train") if x["kind"] == "action")
    name, args = t["gold"][0]
    ask = scripted(call_msg(name, args), {"role": "assistant", "content": t["gold_answer"]})
    ep = run_episode(t, ask)
    assert ep["ok"], ep["why"]
    assert ep["messages"][-1]["content"] == t["gold_answer"]
    tool_msgs = [m for m in ep["messages"] if m["role"] == "tool"]
    assert len(tool_msgs) == 1 and "error" not in tool_msgs[0]["content"]
    assert ask.seen[1][-1]["role"] == "tool"  # the second turn sees the tool result


def test_episode_fails_on_a_server_error():
    t = make_tasks(seed=4, n=1, split="train")[0]
    ep = run_episode(t, scripted({"error": "does not match the expected peg-native format"}))
    assert not ep["ok"] and "server" in ep["why"]


def test_episode_stops_at_the_step_cap():
    t = next(x for x in make_tasks(seed=4, n=50, split="train") if x["kind"] == "action")
    name, args = t["gold"][0]
    ep = run_episode(t, scripted(*[call_msg("get_state", args)] * 20), max_steps=4)
    assert not ep["ok"]


def test_a_camera_sees_a_scene_of_its_own_place():
    for t in make_tasks(seed=5, n=300, split="train"):
        for eid, d in t["devices"].items():
            if d["kind"] == "camera":
                place = eid.split(".", 1)[1].replace("_", " ")
                assert d["view"]["scene"]["setting"] in (place, "front porch" if place == "front door" else place)


def test_an_empty_look_passes_when_the_reply_reports_what_is_there():
    view = {"scene": {"setting": "gate", "time_of_day": "afternoon"}, "objects": [],
            "text": [{"string": "NO HAWKERS", "score": 0.9}]}
    devices = {"camera.gate": {"kind": "camera", "name": "gate camera", "view": view}}
    t = {"prompt": "What can you see on the gate camera?", "kind": "look", "goal": {}, "calls": "any",
         "answer": look_answer(view)}
    h = Home(devices)
    assert grade(t, h, h, [("look", {"entity_id": "camera.gate"})], 'It reads "NO HAWKERS", it is raining.')["ok"]
    assert grade(t, h, h, [("look", {"entity_id": "camera.gate"})], "There's nobody there.")["ok"]
    assert not grade(t, h, h, [("look", {"entity_id": "camera.gate"})], "There's a dog.")["ok"]


def test_look_summary_counts_repeated_objects():
    view = {"scene": {}, "objects": [{"name": "tree", "score": 0.4, "position": "left"},
                                     {"name": "tree", "score": 0.5, "position": "left"},
                                     {"name": "tree", "score": 0.6, "position": "right"},
                                     {"name": "car", "score": 0.6}]}
    s = look_summary(view)
    assert "tree x3 (left, right)" in s and "car" in s and s.count("tree") == 1


def test_version_1_tasks_are_unchanged_by_version_2():
    a = make_tasks(seed=9, n=80, split="held")
    b = make_tasks(seed=9, n=80, split="held", version=1)
    assert [t["prompt"] for t in a] == [t["prompt"] for t in b]
    assert [t["devices"] for t in a] == [t["devices"] for t in b]


def cameras(tasks):
    return [d for t in tasks for d in t["devices"].values() if d["kind"] == "camera"]


def test_version_2_cameras_show_real_photos_and_keep_the_photo_split():
    tr, held = make_tasks(seed=9, n=300, split="train", version=2), make_tasks(seed=9, n=300, split="held", version=2)
    ptr = {d["photo"] for d in cameras(tr) if d.get("photo")}
    pheld = {d["photo"] for d in cameras(held) if d.get("photo")}
    assert ptr and pheld and ptr.isdisjoint(pheld)
    assert any(not d.get("photo") for d in cameras(tr))  # hand scenes stay in the mix


def test_version_2_scenes_name_people_as_mirage_does():
    names = {o["name"] for d in cameras(make_tasks(seed=9, n=400, split="train", version=2))
             for o in d["view"]["objects"]}
    assert {"man", "woman"} <= names


def test_a_look_at_a_man_wants_a_person_in_the_reply():
    view = {"scene": {}, "objects": [{"name": "man", "score": 0.5}], "text": []}
    assert "man" in look_answer(view)[0] and "someone" in look_answer(view)[0]


def test_every_version_2_task_is_solved_by_its_gold_calls():
    for split in ("train", "held"):
        for t in make_tasks(seed=8, n=300, split=split, version=2):
            r = run_gold(t)
            assert r["ok"], (t["prompt"], r["why"])


def test_episode_sends_user_content_when_a_task_carries_it():
    t = dict(next(x for x in make_tasks(seed=4, n=50, split="train") if x["kind"] == "chat"))
    t["user_content"] = [{"type": "input_audio", "input_audio": {"data": "UklGRg==", "format": "wav"}}]
    ask = scripted({"role": "assistant", "content": t["gold_answer"]})
    run_episode(t, ask)
    assert ask.seen[0][1]["content"] == t["user_content"]


def test_an_action_that_was_already_done_still_needs_a_call():
    t = next(x for x in make_tasks(seed=4, n=80, split="held") if x["kind"] == "action")
    assert t["calls"] == "some"
    h = Home(t["devices"])
    for name, args in t["gold"]:
        h.call(name, args)
    # the house already matches the goal, but a reply with no call has not looked or acted
    assert not grade(t, h, h, [], t["gold_answer"])["ok"]


def test_query_look_and_multi_need_a_call_and_chat_and_missing_need_none():
    want = {"action": "some", "query": "some", "look": "some", "multi": "some", "chat": "none", "missing": "none"}
    for t in make_tasks(seed=6, n=300, split="train", version=2):
        assert t["calls"] == want[t["kind"]], t["kind"]
