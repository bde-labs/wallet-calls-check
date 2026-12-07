import json
from typing import Any, List, Optional, Tuple

from . import rules


class Obj(dict):
    """A JSON object that remembers keys that appeared more than once."""

    def __init__(self) -> None:
        super().__init__()
        self.dups: List[str] = []


def hook(pairs: List[Tuple[str, Any]]) -> Obj:
    out = Obj()
    for key, value in pairs:
        if key in out:
            out.dups.append(key)
        out[key] = value
    return out


def show(text: str, limit: int = 40) -> str:
    out = "".join(c if " " <= c <= "~" else "?" for c in text)
    if out == "":
        return "(empty)"
    return out if len(out) <= limit else out[:limit] + "..."


def parse_message(blob: bytes) -> Tuple[Optional[Obj], Optional[str]]:
    if len(blob) > rules.MAX_BYTES:
        return None, "input is too large (limit is %d bytes)" % rules.MAX_BYTES
    try:
        doc = json.loads(blob.decode("utf-8"), object_pairs_hook=hook)
    except (ValueError, RecursionError):
        return None, "not JSON"
    if not isinstance(doc, Obj):
        return None, "the top level must be a JSON object"
    method = doc.get("method")
    if not isinstance(method, str) or method not in rules.METHODS:
        return None, "unknown method %s" % (show(method) if isinstance(method, str) else "(none)")
    return doc, None
