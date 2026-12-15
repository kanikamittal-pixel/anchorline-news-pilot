"""Extract the first JSON object from model text (tolerates code fences / chatter)."""
from __future__ import annotations
import json


def extract_json(text: str) -> dict:
    i = text.find("{")
    if i < 0:
        raise ValueError("no JSON object")
    obj, _ = json.JSONDecoder().raw_decode(text[i:])
    if not isinstance(obj, dict):
        raise ValueError("not an object")
    return obj
