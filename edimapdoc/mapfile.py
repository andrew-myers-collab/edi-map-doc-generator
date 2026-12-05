"""Load and check the JSON map file."""
import json
from dataclasses import dataclass, field

from .x12 import InputError, parse_qualify

SCHEMA = "edimapdoc-map/1"


@dataclass
class ElementDef:
    name: str = ""
    target: str = ""
    rule: str = ""
    shared: bool = False


@dataclass
class SegmentDef:
    name: str = ""
    elements: dict = field(default_factory=dict)


@dataclass
class MapDef:
    set_id: str
    title: str = ""
    qualify: dict = field(default_factory=dict)
    segments: dict = field(default_factory=dict)
    ignore: list = field(default_factory=list)

    def is_ignored_element(self, key):
        return any(key == p or (p.endswith("*") and key.startswith(p[:-1]))
                   for p in self.ignore)

    def is_ignored_segment(self, key):
        return any(key == p or (p.endswith("*") and key.startswith(p[:-1]))
                   for p in self.ignore)


def _text(value, what):
    if not isinstance(value, str):
        raise InputError(f"map: {what} must be a string")
    return value


def from_dict(data):
    """Build a MapDef from parsed JSON. Raise InputError when the map is bad."""
    if not isinstance(data, dict):
        raise InputError("map: top level must be an object")
    if data.get("schema") != SCHEMA:
        raise InputError(f"map: schema must be {SCHEMA!r}")
    set_id = data.get("set")
    if not isinstance(set_id, str) or not set_id:
        raise InputError("map: 'set' must be a non-empty string")
    qualify = data.get("qualify", {})
    if not isinstance(qualify, dict):
        raise InputError("map: 'qualify' must be an object")
    parse_qualify(qualify)  # checks the entries
    segments = {}
    raw_segments = data.get("segments", {})
    if not isinstance(raw_segments, dict):
        raise InputError("map: 'segments' must be an object")
    for skey, sval in raw_segments.items():
        if not isinstance(sval, dict):
            raise InputError(f"map: segment {skey} must be an object")
        raw_elems = sval.get("elements", {})
        if not isinstance(raw_elems, dict):
            raise InputError(f"map: elements of {skey} must be an object")
        elems = {}
        for ekey, eval_ in raw_elems.items():
            if not isinstance(eval_, dict):
                raise InputError(f"map: element {skey}/{ekey} must be an object")
            shared = eval_.get("shared", False)
            if not isinstance(shared, bool):
                raise InputError(f"map: 'shared' of {skey}/{ekey} must be true or false")
            elems[ekey] = ElementDef(_text(eval_.get("name", ""), f"name of {ekey}"),
                                     _text(eval_.get("target", ""), f"target of {ekey}"),
                                     _text(eval_.get("rule", ""), f"rule of {ekey}"),
                                     shared)
        segments[skey] = SegmentDef(_text(sval.get("name", ""), f"name of {skey}"), elems)
    ignore = data.get("ignore", [])
    if not isinstance(ignore, list) or not all(isinstance(i, str) for i in ignore):
        raise InputError("map: 'ignore' must be a list of strings")
    return MapDef(set_id, _text(data.get("title", ""), "title"), dict(qualify),
                  segments, list(ignore))


def load(path):
    """Read a map file."""
    try:
        with open(path, "rb") as fh:
            data = json.loads(fh.read().decode("utf-8-sig"))
    except (OSError, UnicodeDecodeError) as exc:
        raise InputError(f"cannot read map file {path} ({exc})") from exc
    except json.JSONDecodeError as exc:
        raise InputError(f"map file {path} is not valid JSON ({exc})") from exc
    return from_dict(data)
