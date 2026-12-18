"""Photo probe: send each labelled home photo (home_photos/labels.jsonl) straight to a vision model and score its
yes/no answers for person, vehicle, animal and night against my labels, as the Mirage numbers in home_photos/SOURCE.md.

The photos are fetched once into PHOTO_DIR (out/home-photos). Serve a vision model with its projector, then

    llama-server -m Qwen3VL-2B-Thinking-Q8_0.gguf --mmproj mmproj-Qwen3VL-2B-Thinking-Q8_0.gguf --jinja --port 8096
    uv run --no-project python learn/finetune/r1d/photo_probe.py
"""
import base64
import json
import os
import re
import statistics
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
URL = os.environ.get("PROBE_URL", "http://127.0.0.1:8096/v1/chat/completions")
PHOTO_DIR = Path(os.environ.get("PHOTO_DIR", HERE.parent / "out" / "home-photos"))
OUT = os.environ.get("PROBE_OUT", str(HERE.parent / "out" / "photo-probe.jsonl"))
FIELDS = ("person", "vehicle", "animal", "night")
QUESTION = ("This is a frame from a home security camera. Answer with JSON only, using yes or no for each field: "
            '{"person": is there a person, "vehicle": is there a car, van or other vehicle, '
            '"animal": is there a dog, cat or other animal, "night": is it night or dark}.')
YES, NO = {"yes", "true", "y"}, {"no", "false", "n"}


def parse_answers(reply):
    text = reply.rsplit("</think>", 1)[-1]
    got = {}
    for m in re.finditer(r'"(person|vehicle|animal|night)"\s*:\s*"?([A-Za-z]+)"?', text):
        v = m.group(2).lower()
        got[m.group(1)] = True if v in YES else False if v in NO else None
    return {f: got.get(f) for f in FIELDS}


def score(rows):
    """rows: (answers, labels) pairs; per field, how many true cases were found, how many false alarms, and how
    many replies gave no readable answer."""
    s = {f: {"found": 0, "of": 0, "false": 0, "neg": 0, "none": 0} for f in FIELDS}
    for got, want in rows:
        for f in FIELDS:
            if got[f] is None:
                s[f]["none"] += 1
                continue
            if want[f]:
                s[f]["of"] += 1
                s[f]["found"] += got[f]
            else:
                s[f]["neg"] += 1
                s[f]["false"] += got[f]
    return s


def ask(image, thinking):
    data = base64.b64encode(image.read_bytes()).decode()
    body = {"messages": [{"role": "user", "content": [
        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{data}"}},
        {"type": "text", "text": QUESTION}]}],
        "temperature": 0.6, "top_p": 0.95, "max_tokens": 4096, "chat_template_kwargs": {"enable_thinking": thinking}}
    req = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    t = time.time()
    try:
        r = json.load(urllib.request.urlopen(req, timeout=900))
    except urllib.error.HTTPError as e:
        return {"error": e.read().decode(errors="ignore")[:300]}, time.time() - t, {}
    return r["choices"][0]["message"], time.time() - t, r.get("usage", {})


def main():
    labels = [json.loads(l) for l in open(HERE / "home_photos" / "labels.jsonl")]
    out = open(OUT, "a")
    for thinking in (False, True):
        rows, walls, prompt_tokens = [], [], []
        for lab in labels:
            msg, wall, usage = ask(PHOTO_DIR / lab["file"], thinking)
            reply = (msg.get("reasoning_content") or "") + "</think>" + (msg.get("content") or "") if "error" not in msg else ""
            got = parse_answers(reply)
            rows.append((got, lab))
            walls.append(wall)
            prompt_tokens.append(usage.get("prompt_tokens", 0))
            out.write(json.dumps({"file": lab["file"], "thinking": thinking, "got": got, "wall": round(wall, 2),
                                  "usage": usage, "message": msg}) + "\n")
            out.flush()
        print(f"thinking {'on' if thinking else 'off'}: median wall {statistics.median(walls):.1f} s, median prompt "
              f"{statistics.median(prompt_tokens)} tokens", flush=True)
        for f, v in score(rows).items():
            print(f"  {f:8} found {v['found']}/{v['of']}, false alarms {v['false']}/{v['neg']}, no answer {v['none']}",
                  flush=True)


if __name__ == "__main__":
    main()
