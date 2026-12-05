"""Usage profile: which elements the samples carry and how often."""
from dataclasses import dataclass, field

from .x12 import parse_qualify, segment_key

MAX_VALUES = 3


def elem_sort(segkey, ekey):
    """Sort key that orders PO102 before PO106 and PO103 before PO103-1."""
    tag = segkey.split("[")[0]
    num, _, comp = ekey[len(tag):].partition("-")
    return (int(num) if num.isdigit() else 0, int(comp) if comp.isdigit() else 0)


@dataclass
class ElementProfile:
    files: set = field(default_factory=set)
    occurrences: int = 0
    max_length: int = 0
    values: list = field(default_factory=list)

    @property
    def samples_with(self):
        return len(self.files)

    def add(self, source, value):
        self.files.add(source)
        self.occurrences += 1
        self.max_length = max(self.max_length, len(value))
        if value not in self.values and len(self.values) < MAX_VALUES:
            self.values.append(value)

    def to_dict(self):
        return {"samples_with": self.samples_with, "occurrences": self.occurrences,
                "max_length": self.max_length, "values": list(self.values)}


@dataclass
class SegmentProfile:
    key: str
    files: set = field(default_factory=set)
    occurrences: int = 0
    elements: dict = field(default_factory=dict)

    @property
    def samples_with(self):
        return len(self.files)

    def element(self, ekey):
        return self.elements.setdefault(ekey, ElementProfile())

    def to_dict(self):
        keys = sorted(self.elements, key=lambda e: elem_sort(self.key, e))
        return {"samples_with": self.samples_with, "occurrences": self.occurrences,
                "elements": {k: self.elements[k].to_dict() for k in keys}}


@dataclass
class Profile:
    files: list = field(default_factory=list)  # files that hold a counted set
    n_sets: int = 0
    segments: dict = field(default_factory=dict)  # first-seen order

    @property
    def n_files(self):
        return len(self.files)

    def to_dict(self):
        return {"files": self.n_files, "sets": self.n_sets,
                "segments": {k: s.to_dict() for k, s in self.segments.items()}}


def build(interchanges, set_id=None, qualify=None):
    """Profile the sets whose ST01 equals set_id (all sets when None)."""
    nums = parse_qualify(qualify or {})
    prof = Profile()
    for ic in interchanges:
        for group in ic.groups:
            for ts in group.sets:
                if set_id and ts.set_id != set_id:
                    continue
                prof.n_sets += 1
                if ic.source not in prof.files:
                    prof.files.append(ic.source)
                for seg in ts.segments:
                    key = segment_key(seg, nums)
                    sp = prof.segments.setdefault(key, SegmentProfile(key))
                    sp.files.add(ic.source)
                    sp.occurrences += 1
                    for i, val in enumerate(seg.elements, 1):
                        if val == "":
                            continue
                        ekey = f"{seg.tag}{i:02d}"
                        sp.element(ekey).add(ic.source, val)
                        if ic.component_sep in val:
                            for j, comp in enumerate(val.split(ic.component_sep), 1):
                                if comp:
                                    sp.element(f"{ekey}-{j}").add(ic.source, comp)
    return prof
