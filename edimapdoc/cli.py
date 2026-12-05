"""Command line entry: doc, gaps and usage."""
import argparse
import json
import os
import sys

from . import gaps, mapfile, profile, render_html, render_md, x12


def _qualify_arg(text):
    out = {}
    for item in (text or "").split(","):
        if item.strip():
            tag, _, ekey = item.strip().partition(":")
            out[tag] = ekey
    return out


def _summary(interchanges, prof):
    sets = [ts.set_id for ic in interchanges for g in ic.groups for ts in g.sets]
    ids = ", ".join(sorted(set(sets)))
    files = len({ic.source for ic in interchanges})
    return (f"read {files} files, {len(sets)} transaction sets ({ids}), "
            f"{len(prof.segments)} segment keys")


def _findings(interchanges, prof, mapdef):
    found = []
    for ic in interchanges:
        found += x12.check_envelope(ic)
    return found + gaps.analyze(prof, mapdef)


def _count(found, severity):
    return sum(1 for f in found if f.severity == severity)


def _write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def cmd_doc(args):
    mapdef = mapfile.load(args.map)
    ics = x12.read_files(args.samples)
    prof = profile.build(ics, mapdef.set_id, mapdef.qualify)
    found = _findings(ics, prof, mapdef)
    model = render_md.build_model(ics, prof, mapdef, args.title, args.mask)
    try:
        os.makedirs(args.out, exist_ok=True)
        _write(os.path.join(args.out, "mapping.md"), render_md.render(model))
        _write(os.path.join(args.out, "mapping.html"), render_html.render(model))
    except OSError as exc:
        raise x12.InputError(f"cannot write to {args.out} ({exc})") from exc
    print(_summary(ics, prof))
    for f in found:
        print(f.line())
    out = args.out.rstrip("/\\") or args.out
    print(f"wrote {out}/mapping.md, {out}/mapping.html")
    print(f"findings: {_count(found, 'error')} error, {_count(found, 'warning')} warning, "
          f"{_count(found, 'info')} info")
    return 1 if _count(found, "error") else 0


def cmd_gaps(args):
    mapdef = mapfile.load(args.map)
    ics = x12.read_files(args.samples)
    prof = profile.build(ics, mapdef.set_id, mapdef.qualify)
    found = _findings(ics, prof, mapdef)
    if args.format == "json":
        print(json.dumps([f.to_dict() for f in found], indent=2))
    else:
        for f in found:
            print(f.line())
    return 1 if _count(found, "error") else 0


def cmd_usage(args):
    ics = x12.read_files(args.samples)
    prof = profile.build(ics, args.set, _qualify_arg(args.qualify))
    if args.format == "json":
        print(json.dumps(prof.to_dict(), indent=2))
        return 0
    print(_summary(ics, prof))
    for key, sp in prof.segments.items():
        print(f"{key}: in {sp.samples_with} of {prof.n_files} files, "
              f"{sp.occurrences} occurrences")
        for ekey in sorted(sp.elements, key=lambda e: profile.elem_sort(key, e)):
            ep = sp.elements[ekey]
            print(f"  {ekey}  files {ep.samples_with}  occurrences {ep.occurrences}  "
                  f"max length {ep.max_length}  values {', '.join(ep.values)}")
    return 0


def build_parser():
    parser = argparse.ArgumentParser(prog="edimapdoc",
                                     description="Document an EDI map from X12 samples.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("doc", help="write mapping.md and mapping.html")
    p.add_argument("samples", nargs="+")
    p.add_argument("--map", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--title")
    p.add_argument("--mask", action="store_true")
    p.set_defaults(func=cmd_doc)
    p = sub.add_parser("gaps", help="print findings only")
    p.add_argument("samples", nargs="+")
    p.add_argument("--map", required=True)
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_gaps)
    p = sub.add_parser("usage", help="profile samples with no map")
    p.add_argument("samples", nargs="+")
    p.add_argument("--set")
    p.add_argument("--qualify", help="for example N1:N101,REF:REF01")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_usage)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except x12.InputError as exc:
        print(f"MAP090 error  {exc}", file=sys.stderr)
        return 2
