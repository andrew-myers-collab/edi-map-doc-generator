"""Compare a profile with a map. Produce MAP001 to MAP007 findings."""
from .profile import elem_sort
from .x12 import Finding


def is_covered(mapdef, mapped, ekey):
    """True when the map maps or ignores the element, or its parent element."""
    if ekey in mapped or mapdef.is_ignored_element(ekey):
        return True
    if "-" in ekey:
        parent = ekey.split("-")[0]
        return parent in mapped or mapdef.is_ignored_element(parent)
    return False


def unmapped(profile, mapdef):
    """Return (segment key, element key, segment_in_map) for each unmapped element."""
    out = []
    for skey, sp in profile.segments.items():
        segdef = mapdef.segments.get(skey)
        if segdef is None and mapdef.is_ignored_segment(skey):
            continue
        mapped = segdef.elements if segdef else {}
        for ekey in sorted(sp.elements, key=lambda e: elem_sort(skey, e)):
            if not is_covered(mapdef, mapped, ekey):
                out.append((skey, ekey, segdef is not None))
    return out


def unused(profile, mapdef):
    """Return (segment key, element key or "", reason) for map entries without data."""
    out = []
    for skey, segdef in mapdef.segments.items():
        sp = profile.segments.get(skey)
        if sp is None:
            if profile.n_sets:
                out.append((skey, "", "segment not in samples"))
            continue
        for ekey in segdef.elements:
            if ekey not in sp.elements:
                out.append((skey, ekey, "no value in any sample"))
    return out


def analyze(profile, mapdef):
    """Return the map findings for a profile of the map's transaction set."""
    n = profile.n_files
    found = []
    for skey, ekey, known in unmapped(profile, mapdef):
        if known:
            ep = profile.segments[skey].elements[ekey]
            found.append(Finding("MAP001", "warning", f"{skey}/{ekey}",
                                 f"present in {ep.samples_with} of {n} samples, not mapped"))
    missing = unused(profile, mapdef)
    for skey, ekey, _ in missing:
        if ekey:
            found.append(Finding("MAP002", "warning", f"{skey}/{ekey}",
                                 f"mapped, no value in any of {n} samples"))
    for skey, sp in profile.segments.items():
        if skey not in mapdef.segments and not mapdef.is_ignored_segment(skey):
            found.append(Finding("MAP003", "warning", skey,
                                 f"segment in {sp.samples_with} of {n} samples, not in map"))
    for skey, ekey, _ in missing:
        if not ekey:
            found.append(Finding("MAP004", "info", skey,
                                 f"map segment not in any of {n} samples"))
    if profile.n_sets == 0:
        found.append(Finding("MAP005", "error", mapdef.set_id,
                             "no transaction set in the samples matches the map set"))
    targets = {}
    for skey, segdef in mapdef.segments.items():
        for ekey, ed in segdef.elements.items():
            if ed.target:
                targets.setdefault(ed.target, []).append((f"{skey}/{ekey}", ed.shared))
    for target, users in targets.items():
        if len(users) > 1 and not all(shared for _, shared in users):
            found.append(Finding("MAP006", "error", target,
                                 "target used by " + ", ".join(u for u, _ in users)))
    for skey, segdef in mapdef.segments.items():
        sp = profile.segments.get(skey)
        for ekey, ed in segdef.elements.items():
            ep = sp.elements.get(ekey) if sp else None
            if ep and len(ep.values) > 1 and "constant" in ed.rule.lower():
                found.append(Finding("MAP007", "info", f"{skey}/{ekey}",
                                     f"{len(ep.values)} distinct values, rule says constant"))
    return found
