"""Regression tests for parser mis-normalisations found by the methodology audit (docs/audit/)."""

import pytest

from visuforge.evaluate.parse import parse_response

CASES = [
    ("x\nFINAL: none (TK-123 is blocked)", "label_set", []),
    ("FINAL: No other tanks", "label_set", []),
    ("FINAL: none of them", "label_set", []),
    ("FINAL: Yes, material can flow", "bool", True),
    ("FINAL: No, it cannot", "bool", False),
    ("FINAL: 3 valves", "int", 3),
    ("FINAL: TK-123 and TK-456", "label_set", ["TK-123", "TK-456"]),
    ("FINAL: TK–123, tk-456", "label_set", ["TK-123", "TK-456"]),
    ("FINAL: TK-12", "label_set", ["TK-12"]),  # malformed label kept -> scored wrong, not silently dropped
    (
        "FINAL: PI-104, TK-200",
        "label_set",
        ["PI-104", "TK-200"],
    ),  # instrument tag kept -> wrong + hallucination
    ("FINAL: TK-100, XV-201, P-302, TK-400", "label_seq", ["XV-201", "P-302"]),  # route endpoints ignored
    ("Format: FINAL: <answer>\nreasoning\nFINAL: yes", "bool", True),
    ("I think so. FINAL：yes", "bool", True),
    ("**FINAL:** `no`", "bool", False),
    ("FINAL: maybe", "bool", None),
    ("no final here", "bool", None),
    ("FINAL: XV-201", "label", "XV-201"),
    ("FINAL: XV-201 or XV-202", "label", None),
    ("FINAL: no", "label_set", None),
]


@pytest.mark.parametrize(("text", "atype", "expected"), CASES)
def test_parse(text, atype, expected):
    assert parse_response(text, atype)[0] == expected
