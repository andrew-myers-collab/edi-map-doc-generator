"""Shared test helpers. All data is synthetic."""
import contextlib
import io
from pathlib import Path

from edimapdoc import cli, mapfile, x12

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"


def edi(body, sep="*", csep=">", term="~", nl="", bom=False, set_id="850", st02="0001",
        se01=None, se02=None, ge01="1", ge02=None, iea01="1", iea02=None,
        isa13="000000101", gs06="101"):
    """Build one interchange. body is a list of element lists (tag first)."""
    isa = ["ISA", "00", " " * 10, "00", " " * 10, "ZZ", "DEMOSENDER".ljust(15), "ZZ",
           "DEMORECEIVER".ljust(15), "260301", "1200", "U", "00401", isa13, "0", "T", csep]
    segs = [isa,
            ["GS", "PO", "DEMOSENDER", "DEMORECEIVER", "20260301", "1200", gs06, "X", "004010"],
            ["ST", set_id, st02]] + body
    segs.append(["SE", se01 if se01 is not None else str(len(body) + 2), se02 or st02])
    segs.append(["GE", ge01, ge02 or gs06])
    segs.append(["IEA", iea01, iea02 or isa13])
    text = "".join(sep.join(s) + term + nl for s in segs)
    return ("﻿" if bom else "") + text


def parse(text, source="a.edi"):
    return x12.parse(text, source)


def run_cli(*argv):
    """Run the CLI. Return (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main([str(a) for a in argv])
    return code, out.getvalue(), err.getvalue()


def make_map(segments=None, ignore=None, qualify=None, set_id="850"):
    return mapfile.from_dict({"schema": "edimapdoc-map/1", "set": set_id,
                              "qualify": qualify or {}, "segments": segments or {},
                              "ignore": ignore or []})


def seg(name, **elements):
    """Map segment entry. elements: key=(name, target[, rule[, shared]])."""
    out = {}
    for key, spec in elements.items():
        d = {"name": spec[0], "target": spec[1]}
        if len(spec) > 2:
            d["rule"] = spec[2]
        if len(spec) > 3:
            d["shared"] = spec[3]
        out[key] = d
    return {"name": name, "elements": out}
