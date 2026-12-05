from __future__ import annotations

import pytest

from visuforge.evaluate.parse import extract_final, is_correct, jaccard, normalise, parse_response


@pytest.mark.parametrize(
    "text,expected",
    [
        ("reasoning\nFINAL: yes", "yes"),
        ("**FINAL:** no", "no"),
        ("`FINAL: 3`", "3"),
        ("**FINAL: TK-101, TK-202**", "TK-101, TK-202"),
        ("final: none", "none"),
        ("FINAL: yes\nmore thoughts\nFinal Answer: no", "no"),  # last FINAL wins
        ("FINAL: yes\ntrailing text", "yes"),
        ("no final line here", None),
        ("", None),
    ],
)
def test_extract_final(text, expected):
    assert extract_final(text) == expected


@pytest.mark.parametrize(
    "ans,atype,expected",
    [
        ("Yes", "bool", True),
        ("no.", "bool", False),
        ("TRUE", "bool", True),
        ("maybe", "bool", None),
        ("yes and no", "bool", None),
        ("7", "int", 7),
        ("seven", "int", None),
        ("3 valves", "int", 3),  # leading integer accepted (audit finding 7)
        ("-1", "int", None),
        ("xv-123", "label", "XV-123"),
        ("XV-123 or XV-456", "label", None),
        ("P-007", "label", "P-007"),
        ("TK-1234", "label", "TK-1234"),  # malformed label kept so it is scored wrong (audit finding 7)
        ("TK-300, TK-100, TK-300", "label_set", ["TK-100", "TK-300"]),
        ("[TK-300; TK-100]", "label_set", ["TK-100", "TK-300"]),
        ("none", "label_set", []),
        ("None.", "label_set", []),
        ("", "label_set", []),
        ("garbage", "label_set", None),
        ("XV-200, P-100", "label_seq", ["XV-200", "P-100"]),
        ("none", "label_seq", []),
    ],
)
def test_normalise(ans, atype, expected):
    assert normalise(ans, atype) == expected


def test_parse_status():
    assert parse_response("think\nFINAL: yes", "bool") == (True, "ok")
    assert parse_response("FINAL: perhaps", "bool") == (None, "invalid")
    assert parse_response("The answer is yes.", "bool") == (None, "invalid")
    assert parse_response("I'm sorry, but I can't help with that.", "bool") == (None, "refusal")
    # a FINAL line wins over refusal-like wording
    assert parse_response("I cannot answer that with certainty.\nFINAL: no", "bool") == (False, "ok")


def test_is_correct_and_jaccard():
    assert is_correct(["TK-1", "TK-2"], ["TK-2", "TK-1"], "label_set")
    assert not is_correct(["XV-2", "XV-1"], ["XV-1", "XV-2"], "label_seq")
    assert is_correct(["XV-1", "XV-2"], ["XV-1", "XV-2"], "label_seq")
    assert not is_correct(1, True, "bool")
    assert not is_correct(None, True, "bool")
    assert is_correct("XV-9", "XV-1", "label", accepted=["XV-9"])
    assert jaccard([], []) == 1.0
    assert jaccard(["A", "B"], ["B", "C"]) == pytest.approx(1 / 3)
