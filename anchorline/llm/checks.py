"""Code-level checks on free text from the LLM (thesis, post-mortem). The LLM never decides numbers."""
from __future__ import annotations
import re

_NUM = re.compile(r"\d[\d,]*\.?\d*")


def numbers_in(text: str) -> set[str]:
    return {n.replace(",", "").rstrip(".") for n in _NUM.findall(text)}


def sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]


def numbers_faithful(text: str, facts: dict) -> bool:
    """Every number written must appear in the facts we computed (as formatted strings)."""
    allowed = numbers_in(" ".join(str(v) for v in facts.values()))
    return numbers_in(text) <= allowed
