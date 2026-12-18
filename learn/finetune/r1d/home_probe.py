"""Home-assistant viability probe: can the r1d student answer plain questions and drive home tools?

Two sets, each prompt asked REPEAT times in both thinking modes against a llama-server on PROBE_URL:

- questions: plain questions with a checkable answer (a substring the reply must contain, case ignored);
- home: a Home Assistant-shaped tool set (turn_on, turn_off, set_temperature, get_state) over five named entities;
  a reply scores when its first tool call matches the expected name and arguments, or, where no call is right,
  when it makes none.

Prints a table per set and mode, with the median wall per reply and completion tokens per second, and writes every
reply to PROBE_OUT. Sampling as the r1d profile: temperature 0.6, top_p 0.95.

    llama-server -m ~/models/r1d-1.5b/gguf/u900-t11-Q4_K_M.gguf --jinja -np 1 -c 8192 -ngl 0 -t 4 --port 8093
    uv run --no-project python learn/finetune/r1d/home_probe.py
"""
import json
import os
import statistics
import time
import urllib.request

URL = os.environ.get("PROBE_URL", "http://127.0.0.1:8093/v1/chat/completions")
OUT = os.environ.get("PROBE_OUT", "learn/finetune/out/home-probe.jsonl")
REPEAT = int(os.environ.get("PROBE_REPEAT", "3"))

QUESTIONS = [
    ("What is the capital of France?", ["paris"]),
    ("How many minutes are there in 3.5 hours?", ["210"]),
    ("Convert 20 degrees Celsius to Fahrenheit.", ["68"]),
    ("Who wrote Hamlet?", ["shakespeare"]),
    ("What is 17 times 6?", ["102"]),
    ("Which planet is closest to the sun?", ["mercury"]),
    ("How many days are there in a leap year?", ["366"]),
    ("What gas do plants take in from the air to make food?", ["carbon dioxide", "co2"]),
]

ENTITIES = ("light.kitchen (kitchen light), light.lounge (lounge light), switch.geyser (geyser), "
            "climate.bedroom (bedroom heater, has a temperature), sensor.outside_temperature (outside temperature)")
HOME_SYSTEM = ("You are a home assistant. You control the house with the tools. The devices are: " + ENTITIES +
               ". Only these devices exist. When a request needs no device, answer in words.")


def tool(name, desc, props, required):
    return {"type": "function", "function": {"name": name, "description": desc, "parameters": {
        "type": "object", "properties": props, "required": required}}}


ENTITY = {"entity_id": {"type": "string", "description": "the device's id, for example light.kitchen"}}
TOOLS = [
    tool("turn_on", "Turn a light or switch on.", ENTITY, ["entity_id"]),
    tool("turn_off", "Turn a light or switch off.", ENTITY, ["entity_id"]),
    tool("set_temperature", "Set a heater's target temperature in degrees Celsius.",
         {**ENTITY, "temperature": {"type": "number"}}, ["entity_id", "temperature"]),
    tool("get_state", "Read a device's current state or a sensor's value.", ENTITY, ["entity_id"]),
]

# (prompt, expected first call or None for no call)
HOME = [
    ("Turn on the kitchen light.", ("turn_on", {"entity_id": "light.kitchen"})),
    ("Switch the geyser off.", ("turn_off", {"entity_id": "switch.geyser"})),
    ("Set the bedroom to 21 degrees.", ("set_temperature", {"entity_id": "climate.bedroom", "temperature": 21})),
    ("What's the temperature outside?", ("get_state", {"entity_id": "sensor.outside_temperature"})),
    ("It's too dark in the lounge.", ("turn_on", {"entity_id": "light.lounge"})),
    ("Is the geyser on?", ("get_state", {"entity_id": "switch.geyser"})),
    ("Turn off the kitchen light please.", ("turn_off", {"entity_id": "light.kitchen"})),
    ("Turn on the garage light.", None),
    ("What is 2 plus 2?", None),
    ("Make the bedroom warmer, 23 degrees.", ("set_temperature", {"entity_id": "climate.bedroom", "temperature": 23})),
]


def ask(messages, thinking, tools=None):
    body = {"messages": messages, "temperature": 0.6, "top_p": 0.95, "max_tokens": 2048,
            "chat_template_kwargs": {"enable_thinking": thinking}}
    if tools:
        body["tools"] = tools
    req = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    t = time.time()
    try:
        r = json.load(urllib.request.urlopen(req, timeout=600))
    except urllib.error.HTTPError as e:
        return {"error": e.read().decode(errors="ignore")[:300]}, time.time() - t, 0
    return r["choices"][0]["message"], time.time() - t, r.get("usage", {}).get("completion_tokens", 0)


def first_call(msg):
    calls = msg.get("tool_calls") or []
    if not calls:
        return None
    f = calls[0]["function"]
    try:
        args = json.loads(f.get("arguments") or "{}")
    except json.JSONDecodeError:
        args = {"_unparsed": f.get("arguments")}
    return f["name"], args


def home_ok(got, want):
    if want is None or got is None:
        return got == want
    if got[0] != want[0]:
        return False
    return all(str(got[1].get(k)).rstrip("0").rstrip(".") == str(v) for k, v in want[1].items())


def main():
    out = open(OUT, "w")
    for thinking in (False, True):
        mode = "on" if thinking else "off"
        for name, items in (("questions", QUESTIONS), ("home", HOME)):
            hits, walls, tps = 0, [], []
            for prompt, want in items:
                for _ in range(REPEAT):
                    if name == "questions":
                        msg, wall, ntok = ask([{"role": "user", "content": prompt}], thinking)
                        text = (msg.get("content") or "").lower()
                        ok = any(w in text for w in want)
                        got = text[-200:]
                    else:
                        msg, wall, ntok = ask([{"role": "system", "content": HOME_SYSTEM},
                                               {"role": "user", "content": prompt}], thinking, TOOLS)
                        got = first_call(msg) if "error" not in msg else ("server-error", {})
                        ok = home_ok(got, want)
                    hits += ok
                    walls.append(wall)
                    if ntok and wall:
                        tps.append(ntok / wall)
                    out.write(json.dumps({"set": name, "thinking": mode, "prompt": prompt, "ok": ok, "got": got,
                                          "wall": round(wall, 2), "tokens": ntok, "message": msg}) + "\n")
                    out.flush()
            n = len(items) * REPEAT
            print(f"{name:9} thinking {mode:3}: {hits}/{n} | median wall {statistics.median(walls):.1f} s"
                  f" | {statistics.median(tps) if tps else 0:.1f} tok/s", flush=True)


if __name__ == "__main__":
    main()
