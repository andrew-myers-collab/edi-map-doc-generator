"""Read X12 interchanges. The delimiters come from the ISA segment."""
import os
import re
from dataclasses import dataclass, field

EXTENSIONS = {".edi", ".x12", ".txt"}
_TAG = re.compile(r"[A-Z0-9]{2,3}")
_BOM_WS = "﻿ \t\r\n"
_WS = " \t\r\n"
ISA_LENGTH = 105  # ISA through ISA16; the terminator follows


class InputError(Exception):
    """Bad input. The CLI reports it as MAP090 and exits with 2."""


@dataclass
class Finding:
    code: str
    severity: str
    key: str
    message: str

    def line(self):
        return f"{self.code} {self.severity:<7}  {self.key}  {self.message}"

    def to_dict(self):
        return {"code": self.code, "severity": self.severity,
                "key": self.key, "message": self.message}


@dataclass
class Segment:
    tag: str
    elements: list  # data elements only; elements[0] is element 01
    index: int  # 1-based position in the file

    def element(self, n):
        return self.elements[n - 1] if 1 <= n <= len(self.elements) else ""

    def components(self, n, sep):
        return self.element(n).split(sep)


@dataclass
class TransactionSet:
    set_id: str
    control: str
    segments: list  # ST to SE inclusive

    @property
    def se(self):
        if self.segments and self.segments[-1].tag == "SE":
            return self.segments[-1]
        return None


@dataclass
class Group:
    func_id: str
    version: str
    sets: list
    gs: object = None
    ge: object = None


@dataclass
class Interchange:
    sender: str
    receiver: str
    control: str
    version: str
    element_sep: str
    component_sep: str
    segment_term: str
    groups: list = field(default_factory=list)
    isa: object = None
    iea: object = None
    source: str = ""


def _parse_one(text, source, index):
    """Parse one interchange. Return it, the unread text and the segment index."""
    if not text.startswith("ISA"):
        raise InputError("no ISA segment found")
    if len(text) < ISA_LENGTH + 1:
        raise InputError("bad ISA length: the header is too short")
    sep = text[3]
    if sep.isalnum() or sep.isspace():
        raise InputError("bad ISA: the element separator is not a delimiter")
    parts = text[:ISA_LENGTH].split(sep)
    if len(parts) != 17 or len(parts[16]) != 1:
        raise InputError("bad ISA length: ISA needs 16 elements of fixed width")
    csep, term = parts[16], text[ISA_LENGTH]
    if len({sep, csep, term}) < 3:
        raise InputError("bad ISA: the three delimiters must differ")
    index += 1
    ic = Interchange(sender=parts[6].strip(), receiver=parts[8].strip(),
                     control=parts[13], version=parts[12], element_sep=sep,
                     component_sep=csep, segment_term=term,
                     isa=Segment("ISA", parts[1:], index), source=source)
    pos = ISA_LENGTH + 1
    group = tset = None
    while True:
        end = text.find(term, pos)
        if end < 0:
            if text[pos:].strip():
                raise InputError(f"segment {index + 1} has no terminator")
            return ic, "", index
        raw = text[pos:end].lstrip(_WS)
        pos = end + 1
        if not raw:
            continue
        fields = raw.split(sep)
        index += 1
        if not _TAG.fullmatch(fields[0]):
            raise InputError(f"segment {index}: bad segment tag {fields[0]!r}")
        seg = Segment(fields[0], fields[1:], index)
        tag = seg.tag
        if tag == "ISA":
            raise InputError(f"segment {index}: ISA before the IEA of the open interchange")
        if tag == "GS":
            group = Group(seg.element(1), seg.element(8), [], gs=seg)
            ic.groups.append(group)
            tset = None
        elif tag == "ST":
            if group is None:
                group = Group("", "", [])
                ic.groups.append(group)
            tset = TransactionSet(seg.element(1), seg.element(2), [seg])
            group.sets.append(tset)
        elif tag == "SE":
            if tset is not None:
                tset.segments.append(seg)
            tset = None
        elif tag == "GE":
            if group is not None:
                group.ge = seg
            group = tset = None
        elif tag == "IEA":
            ic.iea = seg
            return ic, text[pos:], index
        elif tset is not None:
            tset.segments.append(seg)


def parse(text, source=""):
    """Return a list of Interchange objects from X12 text."""
    text = text.lstrip(_BOM_WS)
    found, index = [], 0
    while True:
        ic, text, index = _parse_one(text, source, index)
        found.append(ic)
        text = text.lstrip(_BOM_WS)
        if not text:
            return found


def collect_files(paths):
    """Expand files and folders into a list of sample file paths."""
    files = []
    for p in paths:
        if os.path.isdir(p):
            names = sorted(n for n in os.listdir(p)
                           if os.path.splitext(n)[1].lower() in EXTENSIONS
                           and os.path.isfile(os.path.join(p, n)))
            files += [os.path.join(p, n) for n in names]
        elif os.path.isfile(p):
            files.append(p)
        else:
            raise InputError(f"cannot read {p}")
    if not files:
        raise InputError("no sample files found")
    return files


def read_files(paths):
    """Read all sample files. Return a flat list of Interchange objects."""
    result = []
    for path in collect_files(paths):
        name = os.path.basename(path)
        try:
            with open(path, "rb") as fh:
                text = fh.read().decode("utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise InputError(f"{name}: cannot read file ({exc})") from exc
        try:
            result += parse(text, name)
        except InputError as exc:
            raise InputError(f"{name}: {exc}") from exc
    return result


def parse_qualify(spec):
    """Turn {"N1": "N101"} into {"N1": 1}."""
    out = {}
    for tag, ekey in spec.items():
        m = re.fullmatch(re.escape(str(tag)) + r"(\d{2,3})", str(ekey))
        if not m or int(m.group(1)) < 1:
            raise InputError(f"bad qualify entry {tag}:{ekey}")
        out[tag] = int(m.group(1))
    return out


def segment_key(seg, qualify_nums):
    """Return TAG, or TAG[qualifier] when the map names a qualifier element."""
    n = qualify_nums.get(seg.tag)
    if n:
        q = seg.element(n)
        if q:
            return f"{seg.tag}[{q}]"
    return seg.tag


def check_envelope(ic):
    """Return MAP010, MAP011 and MAP012 findings for one interchange."""
    out = []
    src = ic.source or "interchange"

    def add(code, sev, field_name, msg):
        out.append(Finding(code, sev, f"{src}/{field_name}", msg))

    for g in ic.groups:
        for ts in g.sets:
            se = ts.se
            if se is None:
                add("MAP010", "error", "SE01", f"set {ts.control} has no SE segment")
                continue
            real = len(ts.segments)
            if se.element(1) != str(real):
                add("MAP010", "error", "SE01",
                    f"set {ts.control}: SE01 is {se.element(1)!r}, counted {real} segments")
            if se.element(2) != ts.control:
                add("MAP011", "error", "SE02",
                    f"ST02 {ts.control!r} differs from SE02 {se.element(2)!r}")
        gs_ctl = g.gs.element(6) if g.gs else ""
        if g.ge is None:
            add("MAP012", "warning", "GE01", "group has no GE segment")
        else:
            if g.ge.element(2) != gs_ctl:
                add("MAP011", "error", "GE02",
                    f"GS06 {gs_ctl!r} differs from GE02 {g.ge.element(2)!r}")
            if g.ge.element(1) != str(len(g.sets)):
                add("MAP012", "warning", "GE01",
                    f"GE01 is {g.ge.element(1)!r}, counted {len(g.sets)} sets")
    if ic.iea is None:
        add("MAP012", "warning", "IEA01", "interchange has no IEA segment")
    else:
        if ic.iea.element(2) != ic.control:
            add("MAP011", "error", "IEA02",
                f"ISA13 {ic.control!r} differs from IEA02 {ic.iea.element(2)!r}")
        if ic.iea.element(1) != str(len(ic.groups)):
            add("MAP012", "warning", "IEA01",
                f"IEA01 is {ic.iea.element(1)!r}, counted {len(ic.groups)} groups")
    return out
