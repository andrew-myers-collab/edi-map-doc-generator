"""Build the report model and write it as Markdown."""
from . import gaps
from .profile import elem_sort

DEFAULT_TITLE = "EDI mapping specification"


def mask_value(value):
    """Replace each letter with X and each digit with 9. Keep the length."""
    return "".join("X" if c.isalpha() else "9" if c.isdigit() else c for c in value)


def _values(ep, mask):
    vals = [mask_value(v) if mask else v for v in ep.values]
    return ", ".join(vals) if vals else "-"


def build_model(interchanges, profile, mapdef, title=None, mask=False):
    """Collect everything both renderers show. Return a plain dict."""
    n = profile.n_files
    model = {"title": title or mapdef.title or DEFAULT_TITLE, "set": mapdef.set_id,
             "files": n, "sources": [], "segments": [], "unmapped": [], "nodata": []}
    for ic in interchanges:
        for g in ic.groups:
            for ts in g.sets:
                gs06 = g.gs.element(6) if g.gs else ""
                model["sources"].append([ic.source, ic.sender, ic.receiver, g.version,
                                         ts.set_id,
                                         f"ISA {ic.control}, GS {gs06}, ST {ts.control}"])
    for skey, sp in profile.segments.items():
        segdef = mapdef.segments.get(skey)
        if segdef is None and mapdef.is_ignored_segment(skey):
            continue
        mapped = segdef.elements if segdef else {}
        keys = [k for k in set(sp.elements) | set(mapped) if not mapdef.is_ignored_element(k)]
        rows = []
        for ekey in sorted(keys, key=lambda e: elem_sort(skey, e)):
            ed = mapped.get(ekey)
            ep = sp.elements.get(ekey)
            covered = gaps.is_covered(mapdef, mapped, ekey)
            rows.append({
                "key": ekey,
                "name": ed.name if ed else ("" if covered else "(not mapped)"),
                "target": ed.target if ed else "",
                "rule": ed.rule if ed else "",
                "used": f"{ep.samples_with if ep else 0} of {n}",
                "max_length": str(ep.max_length) if ep else "-",
                "values": _values(ep, mask) if ep else "-",
                "unmapped": not covered,
            })
        if rows:
            model["segments"].append({"key": skey, "name": segdef.name if segdef else "",
                                      "rows": rows})
    for skey, ekey, _ in gaps.unmapped(profile, mapdef):
        ep = profile.segments[skey].elements[ekey]
        model["unmapped"].append([skey, ekey, f"{ep.samples_with} of {n}", _values(ep, mask)])
    for skey, ekey, reason in gaps.unused(profile, mapdef):
        segdef = mapdef.segments[skey]
        ed = segdef.elements.get(ekey)
        name = ed.name if ed else segdef.name
        model["nodata"].append([skey, ekey or "-", name, ed.target if ed else "-", reason])
    return model


def _esc(text):
    return str(text).replace("\r", " ").replace("\n", " ").replace("|", "\\|")


def _table(headers, rows):
    lines = ["| " + " | ".join(headers) + " |",
             "| " + " | ".join("---" for _ in headers) + " |"]
    lines += ["| " + " | ".join(_esc(c) for c in row) + " |" for row in rows]
    return lines


def render(model):
    """Return the Markdown text."""
    out = [f"# {model['title']}", "",
           f"Transaction set {model['set']}. Sample files: {model['files']}.", "",
           "## Sources", ""]
    out += _table(["File", "Sender", "Receiver", "Version", "Set", "Control numbers"],
                  model["sources"])
    for seg in model["segments"]:
        out += ["", f"## {seg['key']}" + (f" - {seg['name']}" if seg["name"] else ""), ""]
        out += _table(["Element", "Name", "Target", "Rule", "Used in", "Max length",
                       "Sample values"],
                      [[r["key"], r["name"], r["target"], r["rule"], r["used"],
                        r["max_length"], r["values"]] for r in seg["rows"]])
    out += ["", "## Unmapped elements", ""]
    if model["unmapped"]:
        out += _table(["Segment", "Element", "Used in", "Sample values"], model["unmapped"])
    else:
        out.append("None.")
    out += ["", "## Map entries with no sample data", ""]
    if model["nodata"]:
        out += _table(["Segment", "Element", "Name", "Target", "Reason"], model["nodata"])
    else:
        out.append("None.")
    return "\n".join(out) + "\n"
