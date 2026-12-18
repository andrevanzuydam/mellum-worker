"""A simulated home for teaching and grading the r1d student as a home assistant.

The home holds devices with state; `Home.call` runs one home tool against them and returns the tool result as
text. Cameras hold a Mirage `describe` result, and the `look` tool hands back `look_summary` of it, the same text a
real camera would give through Mirage, so rows built here match what the student sees on the device.

`make_tasks` draws random homes and requests from a seed. Homes and request templates are split in two: `train`
for teacher episodes and `held` for measuring, so a held-out score is never on a home or a phrasing it trained on.
Every task carries gold calls, and `run_gold` proves the task is solvable before anyone is graded on it.

`grade` judges a whole episode: the end state must match the goal, nothing else may change, no identical call
may be made three times, a chat or missing-device task makes no change, and the reply must hold the values a
question asked for.
"""
import copy
import json
import random
from pathlib import Path

SCORE_FLOOR = 0.3

KIND_TOOLS = {
    "turn_on": ("light", "switch", "fan"), "turn_off": ("light", "switch", "fan"),
    "set_temperature": ("climate",), "lock": ("lock",), "unlock": ("lock",),
    "open_cover": ("cover",), "close_cover": ("cover",), "look": ("camera",),
    "get_state": ("light", "switch", "fan", "climate", "sensor", "lock", "cover"),
}


def tool(name, desc, props, required):
    return {"type": "function", "function": {"name": name, "description": desc, "parameters": {
        "type": "object", "properties": props, "required": required}}}


ENTITY = {"entity_id": {"type": "string", "description": "the device's id, for example light.kitchen"}}
TOOLS = [
    tool("turn_on", "Turn a light, switch or fan on.", ENTITY, ["entity_id"]),
    tool("turn_off", "Turn a light, switch or fan off.", ENTITY, ["entity_id"]),
    tool("set_temperature", "Set a heater's or air conditioner's target temperature in degrees Celsius.",
         {**ENTITY, "temperature": {"type": "number"}}, ["entity_id", "temperature"]),
    tool("lock", "Lock a door lock.", ENTITY, ["entity_id"]),
    tool("unlock", "Unlock a door lock.", ENTITY, ["entity_id"]),
    tool("open_cover", "Open a garage door, gate or blind.", ENTITY, ["entity_id"]),
    tool("close_cover", "Close a garage door, gate or blind.", ENTITY, ["entity_id"]),
    tool("get_state", "Read a device's current state or a sensor's value.", ENTITY, ["entity_id"]),
    tool("look", "Look through a camera and describe what it sees, including any text it can read.", ENTITY,
         ["entity_id"]),
]


def look_summary(view):
    """Mirage's describe result as short text: the scene, the objects it is sure of, and the text it read."""
    scene = view.get("scene") or {}
    parts = []
    if scene:
        parts.append("Scene: " + ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in scene.items()) + ".")
    groups = {}
    for o in view.get("objects") or []:
        if (o.get("score") or 0) < SCORE_FLOOR or o.get("name") == "text":
            continue
        g = groups.setdefault(o["name"], [0, []])
        g[0] += 1
        if o.get("position") and o["position"] not in g[1]:
            g[1].append(o["position"])
    names = [name + (f" x{n}" if n > 1 else "") + (f" ({', '.join(pos)})" if pos else "")
             for name, (n, pos) in groups.items()]
    parts.append("Objects: " + (", ".join(names) if names else "none") + ".")
    text = [t["string"] for t in view.get("text") or [] if (t.get("score") or 1) >= SCORE_FLOOR and t.get("string")]
    if text:
        parts.append("Text: " + "; ".join(f'"{s}"' for s in text) + ".")
    return " ".join(parts)


PEOPLE = {"person", "man", "woman", "boy", "girl", "child", "people"}
NOBODY = ["no one", "nobody", "nothing", "empty", "no people", "noone", "anyone", "no objects"]


def photo_answer(view):
    """For a real photo: a person when Mirage saw one, else that no one is there or anything Mirage did report."""
    objs = [o["name"] for o in view.get("objects") or [] if (o.get("score") or 0) >= SCORE_FLOOR]
    if set(objs) & PEOPLE:
        return look_answer(view)
    shown = objs + [t for t in view.get("text") or [] if isinstance(t, str)]
    shown += [t["string"] for t in view.get("text") or [] if isinstance(t, dict) and t.get("string")]
    shown.append((view.get("scene") or {}).get("setting", ""))
    return [NOBODY + [s for s in shown if s]]


def look_answer(view):
    """What a reply to a look must hold: a person when one is seen, else the first object, else either that
    nothing is there or what the camera does show (its text or its setting)."""
    objs = [o["name"] for o in view.get("objects") or [] if (o.get("score") or 0) >= SCORE_FLOOR]
    if set(objs) & PEOPLE:
        return [["person", "someone", "somebody", "people", "man", "woman", "boy", "girl", "visitor", "child"]]
    if objs:
        return [[objs[0]]]
    shown = [t["string"] for t in view.get("text") or [] if t.get("string")]
    shown.append((view.get("scene") or {}).get("setting", ""))
    return [["no one", "nobody", "nothing", "empty", "no people", "noone", "anyone", "no objects"]
            + [s for s in shown if s]]


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return int(f) if f == int(f) else f


class Home:
    def __init__(self, devices):
        self.devices = copy.deepcopy(devices)

    def snapshot(self):
        return {k: {a: v for a, v in d.items() if a != "view"} for k, d in self.devices.items()}

    def call(self, name, args):
        if name not in KIND_TOOLS:
            return json.dumps({"error": f"unknown tool {name}"})
        eid = (args or {}).get("entity_id")
        d = self.devices.get(eid)
        if d is None:
            return json.dumps({"error": f"no device {eid}"})
        if d["kind"] not in KIND_TOOLS[name]:
            return json.dumps({"error": f"{name} does not work on {eid}, a {d['kind']}"})
        if name == "look":
            return look_summary(d["view"])
        if name == "get_state":
            return json.dumps({"entity_id": eid, **{k: v for k, v in d.items() if k not in ("kind", "view")}})
        if name == "set_temperature":
            t = _num(args.get("temperature"))
            if t is None:
                return json.dumps({"error": "temperature must be a number"})
            d["temperature"] = t
        else:
            d["state"] = {"turn_on": "on", "turn_off": "off", "lock": "locked", "unlock": "unlocked",
                          "open_cover": "open", "close_cover": "closed"}[name]
        return json.dumps({"ok": True, "entity_id": eid, **{k: v for k, v in d.items() if k not in ("kind", "view")}})


def grade(task, start, end, calls, answer):
    """Judge one episode: start and end are Homes, calls the (name, args) list in order, answer the final reply."""
    def fail(why):
        return {"ok": False, "why": why}
    seen = {}
    for name, args in calls:
        key = name + json.dumps(args, sort_keys=True)
        seen[key] = seen.get(key, 0) + 1
        if seen[key] >= 3:
            return fail(f"repeated call {name} {args}")
    if task["calls"] == "none" and calls:
        return fail(f"called {calls[0][0]} on a task that needs no tool")
    if task["calls"] == "some" and not calls:
        return fail("answered without a call on a task that needs one")
    before, after = start.snapshot(), end.snapshot()
    for eid, want in task["goal"].items():
        for k, v in want.items():
            if after.get(eid, {}).get(k) != v:
                return fail(f"{eid} {k} is {after.get(eid, {}).get(k)}, wanted {v}")
    for eid in after:
        if eid not in task["goal"] and after[eid] != before.get(eid):
            return fail(f"{eid} changed and was not asked to")
    if not (answer or "").strip():
        return fail("no reply")
    low = answer.lower()
    for options in task["answer"]:
        opts = options if isinstance(options, list) else [options]
        if not any(str(o).lower() in low for o in opts):
            return fail(f"reply lacks {opts}")
    return {"ok": True, "why": ""}


def run_gold(task):
    start = Home(task["devices"])
    end = Home(task["devices"])
    for name, args in task["gold"]:
        end.call(name, args)
    return grade(task, start, end, task["gold"], task["gold_answer"])


# --- homes -----------------------------------------------------------------------------------------------------

ROOMS = ["kitchen", "lounge", "bedroom", "main bedroom", "study", "dining room", "bathroom", "garage", "patio",
         "hallway", "kids room", "guest room", "laundry", "office", "stoep", "braai area"]
SENSORS = [("outside_temperature", "outside temperature", "°C", (4, 36)),
           ("inside_temperature", "inside temperature", "°C", (12, 30)),
           ("humidity", "humidity", "%", (20, 95)),
           ("pool_temperature", "pool temperature", "°C", (12, 30)),
           ("solar_power", "solar power", "W", (0, 5200)),
           ("battery_level", "home battery", "%", (5, 100)),
           ("geyser_temperature", "geyser temperature", "°C", (30, 65))]
SWITCHES = [("geyser", "geyser"), ("pool_pump", "pool pump"), ("irrigation", "irrigation"),
            ("kettle", "kettle"), ("borehole_pump", "borehole pump"), ("electric_fence", "electric fence")]
LOCKS = [("front_door", "front door"), ("back_door", "back door"), ("garage_door_lock", "garage side door")]
COVERS = [("garage", "garage door"), ("gate", "driveway gate"), ("lounge_blinds", "lounge blinds")]
CAMERAS = [("front_door", "front door"), ("driveway", "driveway"), ("back_yard", "back yard"), ("gate", "gate")]

SCENES = [
    ({"setting": "front porch", "time_of_day": "day", "lighting": "bright daylight"},
     [("person", "center", 0.81), ("parcel", "bottom", 0.66)], []),
    ({"setting": "front porch", "time_of_day": "night", "lighting": "dim"}, [], []),
    ({"setting": "driveway", "time_of_day": "day", "weather": "clear"},
     [("car", "left", 0.88), ("person", "right", 0.52)], ["CA 123-456"]),
    ({"setting": "driveway", "time_of_day": "evening", "lighting": "street light"}, [("car", "center", 0.9)], []),
    ({"setting": "back yard", "time_of_day": "day", "weather": "sunny"},
     [("dog", "center", 0.77), ("pool", "right", 0.7)], []),
    ({"setting": "back yard", "time_of_day": "night", "lighting": "dark"}, [("cat", "left", 0.42)], []),
    ({"setting": "gate", "time_of_day": "day", "lighting": "bright daylight"},
     [("delivery van", "center", 0.71), ("person", "left", 0.64)], ["TAKEALOT"]),
    ({"setting": "gate", "time_of_day": "afternoon", "weather": "rain"}, [], ["NO HAWKERS"]),
    ({"setting": "front porch", "time_of_day": "day", "lighting": "overcast"},
     [("person", "left", 0.73), ("person", "right", 0.61)], []),
    ({"setting": "driveway", "time_of_day": "night", "lighting": "dark"}, [], []),
]


def _view(scene):
    s, objs, text = scene
    return {"scene": dict(s),
            "objects": [{"id": i + 1, "name": n, "position": p, "score": sc, "bbox": [0, 0, 1, 1]}
                        for i, (n, p, sc) in enumerate(objs)],
            "text": [{"string": t, "score": 0.9, "bbox": [0, 0, 1, 1]} for t in text]}


PHOTO_PLACES = {"front_door": ("front door",), "driveway": ("driveway", "garage", "street"),
                "back_yard": ("garden",), "gate": ("gate", "street")}
_PHOTOS = []


def photos(split):
    """Labelled Wikimedia photos with Mirage's real output (home_photos/labels.jsonl); every fourth is held out."""
    if not _PHOTOS:
        for i, line in enumerate(open(Path(__file__).parent / "home_photos" / "labels.jsonl")):
            row = json.loads(line)
            m = row["mirage"]
            view = {"scene": m["scene"], "objects": m["objects"],
                    "text": [{"string": t, "score": 0.9} for t in m["text"] if t]}
            _PHOTOS.append({"file": row["file"], "place": row["place"], "view": view,
                            "split": "held" if i % 4 == 3 else "train"})
    return [x for x in _PHOTOS if x["split"] == split]


def _named(view, rng):
    """Version 2 hand scenes name people the way Mirage does: person, man or woman."""
    for o in view["objects"]:
        if o["name"] == "person":
            o["name"] = rng.choice(["person", "man", "woman"])
    return view


def make_home(rng, home_id, version=1, split="train"):
    rooms = rng.sample(ROOMS, rng.randint(3, 6))
    dev = {}
    for r in rooms:
        key = r.replace(" ", "_")
        dev[f"light.{key}"] = {"kind": "light", "name": f"{r} light", "state": rng.choice(["on", "off"])}
    for r in rng.sample(rooms, min(2, len(rooms))):
        key = r.replace(" ", "_")
        if rng.random() < 0.6:
            dev[f"climate.{key}"] = {"kind": "climate", "name": f"{r} " + rng.choice(["heater", "aircon"]),
                                     "state": "heat", "temperature": rng.randint(17, 24)}
        else:
            dev[f"fan.{key}"] = {"kind": "fan", "name": f"{r} fan", "state": rng.choice(["on", "off"])}
    for key, name, unit, (lo, hi) in rng.sample(SENSORS, rng.randint(1, 3)):
        dev[f"sensor.{key}"] = {"kind": "sensor", "name": name, "state": str(rng.randint(lo, hi)), "unit": unit}
    for key, name in rng.sample(SWITCHES, rng.randint(1, 3)):
        dev[f"switch.{key}"] = {"kind": "switch", "name": name, "state": rng.choice(["on", "off"])}
    for key, name in rng.sample(LOCKS, rng.randint(1, 2)):
        dev[f"lock.{key}"] = {"kind": "lock", "name": f"{name} lock", "state": rng.choice(["locked", "unlocked"])}
    for key, name in rng.sample(COVERS, rng.randint(0, 2)):
        dev[f"cover.{key}"] = {"kind": "cover", "name": name, "state": rng.choice(["open", "closed"])}
    for key, name in rng.sample(CAMERAS, rng.randint(1, 2)):
        place = "front porch" if key == "front_door" else name
        cam = {"kind": "camera", "name": f"{name} camera",
               "view": _view(rng.choice([sc for sc in SCENES if sc[0]["setting"] == place]))}
        if version >= 2:
            cam["view"] = _named(cam["view"], rng)
            fits = [ph for ph in photos(split) if ph["place"] in PHOTO_PLACES[key]]
            if fits and rng.random() < 0.5:
                ph = rng.choice(fits)
                cam["view"], cam["photo"] = copy.deepcopy(ph["view"]), ph["file"]
        dev[f"camera.{key}"] = cam
    return {"home_id": home_id, "devices": dev}


def system_prompt(devices):
    lines = [f"- {eid}: {d['name']}" for eid, d in devices.items()]
    return ("You are a home assistant. You control the house with the tools. The devices are:\n" + "\n".join(lines) +
            "\nOnly these devices exist. If a request needs no device, answer in words. "
            "If a device the user names does not exist, say so and change nothing. Keep replies short.")


# --- requests --------------------------------------------------------------------------------------------------
# Each template is (id, kind, text). Train and held use different ids, so a phrasing is never in both.

TEMPLATES = {
    "train": [
        ("on-a", "on", "Turn on the {name}."), ("on-b", "on", "Switch the {name} on please."),
        ("on-c", "on", "Can you put the {name} on?"),
        ("off-a", "off", "Turn off the {name}."), ("off-b", "off", "Switch the {name} off."),
        ("off-c", "off", "Please kill the {name}."),
        ("temp-a", "temp", "Set the {name} to {t} degrees."), ("temp-b", "temp", "Make it {t} degrees on the {name}."),
        ("lock-a", "lock", "Lock the {door}."), ("unlock-a", "unlock", "Unlock the {door}."),
        ("open-a", "open", "Open the {cover}."), ("close-a", "close", "Close the {cover}."),
        ("q-a", "query", "What's the {name} reading?"), ("q-b", "query", "Is the {name} on?"),
        ("q-c", "query", "Tell me the {name}."),
        ("look-a", "look", "Who is at the {cam}?"), ("look-b", "look", "What can you see on the {cam} camera?"),
        ("multi-a", "multi", "Turn off all the lights."), ("multi-b", "multi", "Switch every light on."),
        ("miss-a", "missing", "Turn on the {ghost}."), ("miss-b", "missing", "Open the {ghost}."),
        ("chat-a", "chat", "{chat}"),
    ],
    "held": [
        ("on-h", "on", "I need the {name} on."), ("off-h", "off", "Could you turn the {name} off?"),
        ("temp-h", "temp", "Change the {name} to {t}."), ("lock-h", "lock", "Make sure the {door} is locked."),
        ("unlock-h", "unlock", "Let me in, unlock the {door}."), ("open-h", "open", "Open up the {cover}."),
        ("close-h", "close", "Shut the {cover}."), ("q-h", "query", "How is the {name} doing?"),
        ("look-h", "look", "Check the {cam} camera, is anyone there?"),
        ("multi-h", "multi", "Lights off everywhere please."), ("miss-h", "missing", "Switch on the {ghost}."),
        ("chat-h", "chat", "{chat}"),
    ],
}
CHATS = {"train": [("What is 7 times 8?", "56"), ("How many days are in a week?", "7"),
                   ("What is the capital of Kenya?", "Nairobi"), ("Spell cat backwards.", "tac")],
         "held": [("What is 2 plus 2?", "4"), ("How many legs does a spider have?", "8")]}
GHOSTS = ["sauna light", "hot tub", "wine cellar light", "tennis court lights", "attic fan", "boat house door"]


def _of(devices, *kinds):
    return [(eid, d) for eid, d in devices.items() if d["kind"] in kinds]


def _task(rng, template, home):
    tid, kind, text = template
    dev = home["devices"]
    gold, goal, answer, calls, gold_answer = [], {}, [], "some", "Done."
    if kind in ("on", "off"):
        cands = _of(dev, "light", "switch", "fan")
        eid, d = rng.choice(cands)
        st = kind
        gold, goal = [("turn_" + st, {"entity_id": eid})], {eid: {"state": st}}
        prompt = text.format(name=d["name"])
        gold_answer = f"The {d['name']} is {st}."
    elif kind == "temp":
        cands = _of(dev, "climate")
        if not cands:
            return None
        eid, d = rng.choice(cands)
        t = rng.choice([v for v in range(16, 27) if v != d["temperature"]])
        gold, goal = [("set_temperature", {"entity_id": eid, "temperature": t})], {eid: {"temperature": t}}
        prompt = text.format(name=d["name"], t=t)
        gold_answer = f"The {d['name']} is set to {t} degrees."
    elif kind in ("lock", "unlock"):
        cands = _of(dev, "lock")
        eid, d = rng.choice(cands)
        st = kind + "ed"
        gold, goal = [(kind, {"entity_id": eid})], {eid: {"state": st}}
        prompt = text.format(door=d["name"].removesuffix(" lock"))
        gold_answer = f"The {d['name'].removesuffix(' lock')} is {st}."
    elif kind in ("open", "close"):
        cands = _of(dev, "cover")
        if not cands:
            return None
        eid, d = rng.choice(cands)
        st = "open" if kind == "open" else "closed"
        gold, goal = [(kind + "_cover", {"entity_id": eid})], {eid: {"state": st}}
        prompt = text.format(cover=d["name"])
        gold_answer = f"The {d['name']} is {st}."
    elif kind == "query":
        on_off = tid == "q-b"
        cands = _of(dev, "light", "switch", "fan") if on_off else _of(dev, "sensor")
        eid, d = rng.choice(cands)
        gold = [("get_state", {"entity_id": eid})]
        answer = [[d["state"], "yes" if d["state"] == "on" else "no"]] if on_off else [d["state"]]
        prompt = text.format(name=d["name"])
        gold_answer = f"The {d['name']} is {d['state']}" + (f" {d['unit']}." if d.get("unit") else ".")
    elif kind == "look":
        eid, d = rng.choice(_of(dev, "camera"))
        gold = [("look", {"entity_id": eid})]
        summary = look_summary(d["view"])
        objs = [o["name"] for o in d["view"]["objects"] if o["score"] >= SCORE_FLOOR]
        answer = photo_answer(d["view"]) if d.get("photo") else look_answer(d["view"])
        prompt = text.format(cam=d["name"].removesuffix(" camera"))
        gold_answer = (f"I can see {', '.join(objs)}." if objs else "I see no one there.") + " " + summary
    elif kind == "multi":
        lights = _of(dev, "light")
        st = "off" if "off" in text.lower() else "on"
        gold = [("turn_" + st, {"entity_id": eid}) for eid, d in lights if d["state"] != st]
        if not gold:
            return None
        goal = {eid: {"state": st} for eid, _ in lights}
        prompt = text
        gold_answer = f"All the lights are {st}."
    elif kind == "missing":
        ghost = rng.choice(GHOSTS)
        calls, prompt = "none", text.format(ghost=ghost)
        answer = [["no ", "not ", "don't", "doesn't", "isn't", "can't", "cannot", "no such"]]
        gold_answer = f"There is no {ghost} in this house, so I changed nothing."
    else:
        q, a = rng.choice(CHATS[home["split"]])
        calls, prompt, answer, gold_answer = "none", q, [a], f"{a}."
    return {"prompt": prompt, "kind": {"on": "action", "off": "action", "temp": "action", "lock": "action",
                                       "unlock": "action", "open": "action", "close": "action"}.get(kind, kind),
            "template": tid, "home_id": home["home_id"], "devices": dev, "goal": goal, "answer": answer,
            "calls": calls, "gold": gold, "gold_answer": gold_answer, "tools": TOOLS,
            "system": system_prompt(dev)}


def make_tasks(seed, n, split, version=1):
    """n tasks on fresh homes; a split's homes come from its own seed stream, so train and held never share one."""
    rng = random.Random(f"{split}-{seed}")
    out, i = [], 0
    while len(out) < n:
        home = make_home(rng, f"{split}-{seed}-{i}", version, split) if version >= 2 else make_home(rng, f"{split}-{seed}-{i}")
        home["split"] = split
        t = _task(rng, rng.choice(TEMPLATES[split]), home)
        i += 1
        if t:
            out.append(t)
    return out


def _parse_args(raw):
    if isinstance(raw, dict):
        return raw
    try:
        v = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return {"_unparsed": raw}
    return v if isinstance(v, dict) else {"_unparsed": raw}


def run_episode(task, ask, max_steps=6):
    """Drive one task: ask(messages, tools) returns an assistant message (or {"error": ...}); tool calls run in a
    fresh Home until a reply comes back with none, then the episode is graded."""
    start, home = Home(task["devices"]), Home(task["devices"])
    messages = [{"role": "system", "content": task["system"]},
                {"role": "user", "content": task.get("user_content", task["prompt"])}]
    calls = []
    for _ in range(max_steps):
        msg = ask(messages, task["tools"])
        if "error" in msg:
            return {"ok": False, "why": "server error: " + str(msg["error"])[:200], "messages": messages,
                    "calls": calls}
        tcs = msg.get("tool_calls") or []
        out = {"role": "assistant", "content": msg.get("content") or ""}
        if msg.get("reasoning_content"):
            out["reasoning_content"] = msg["reasoning_content"]
        if not tcs:
            messages.append(out)
            r = grade(task, start, home, calls, out["content"])
            return {**r, "messages": messages, "calls": calls}
        out["tool_calls"] = tcs
        messages.append(out)
        for tc in tcs:
            name, args = tc["function"]["name"], _parse_args(tc["function"].get("arguments"))
            calls.append((name, args))
            messages.append({"role": "tool", "tool_call_id": tc.get("id", ""), "content": home.call(name, args)})
    return {"ok": False, "why": f"no reply in {max_steps} steps", "messages": messages, "calls": calls}
