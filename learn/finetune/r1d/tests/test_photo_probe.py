"""The photo probe reads a vision model's yes/no answers out of its reply and scores them against the labels."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from photo_probe import parse_answers, score  # noqa: E402


def test_parse_reads_json_after_thinking():
    reply = 'Let me look.</think>\n```json\n{"person": "yes", "vehicle": "no", "animal": false, "night": "No"}\n```'
    assert parse_answers(reply) == {"person": True, "vehicle": False, "animal": False, "night": False}


def test_parse_gives_none_for_a_missing_or_unreadable_field():
    assert parse_answers("I can't tell.") == {"person": None, "vehicle": None, "animal": None, "night": None}
    assert parse_answers('{"person": "maybe"}')["person"] is None


def test_score_counts_found_and_false_alarms_and_unanswered():
    rows = [({"person": True, "vehicle": False, "animal": None, "night": False},
             {"person": True, "vehicle": True, "animal": True, "night": False})]
    s = score(rows)
    assert s["person"] == {"found": 1, "of": 1, "false": 0, "neg": 0, "none": 0}
    assert s["vehicle"] == {"found": 0, "of": 1, "false": 0, "neg": 0, "none": 0}
    assert s["animal"]["none"] == 1 and s["night"] == {"found": 0, "of": 0, "false": 0, "neg": 1, "none": 0}
