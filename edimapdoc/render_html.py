"""Write the report model as one HTML page. No script, inline CSS only."""
from html import escape

CSS = (
    "body{font-family:sans-serif;margin:2em;color:#222}"
    "table{border-collapse:collapse;margin-bottom:1.5em}"
    "th,td{border:1px solid #bbb;padding:4px 8px;text-align:left;vertical-align:top}"
    "th{background:#eee}"
    "tr.unmapped td{background:#fff3cd}"
)


def _e(text):
    return escape(str(text), quote=True)


def _table(headers, rows, unmapped_flags=None):
    out = ["<table>", "<tr>" + "".join(f"<th>{_e(h)}</th>" for h in headers) + "</tr>"]
    for i, row in enumerate(rows):
        cls = ' class="unmapped"' if unmapped_flags and unmapped_flags[i] else ""
        out.append(f"<tr{cls}>" + "".join(f"<td>{_e(c)}</td>" for c in row) + "</tr>")
    out.append("</table>")
    return out


def render(model):
    """Return the HTML text."""
    out = ["<!DOCTYPE html>", '<html lang="en">', "<head>", '<meta charset="utf-8">',
           f"<title>{_e(model['title'])}</title>", f"<style>{CSS}</style>", "</head>",
           "<body>", f"<h1>{_e(model['title'])}</h1>",
           f"<p>Transaction set {_e(model['set'])}. Sample files: {model['files']}.</p>",
           "<h2>Sources</h2>"]
    out += _table(["File", "Sender", "Receiver", "Version", "Set", "Control numbers"],
                  model["sources"])
    for seg in model["segments"]:
        out.append(f"<h2>{_e(seg['key'])}" + (f" - {_e(seg['name'])}" if seg["name"] else "")
                   + "</h2>")
        out += _table(["Element", "Name", "Target", "Rule", "Used in", "Max length",
                       "Sample values"],
                      [[r["key"], r["name"], r["target"], r["rule"], r["used"],
                        r["max_length"], r["values"]] for r in seg["rows"]],
                      [r["unmapped"] for r in seg["rows"]])
    out.append("<h2>Unmapped elements</h2>")
    if model["unmapped"]:
        out += _table(["Segment", "Element", "Used in", "Sample values"], model["unmapped"],
                      [True] * len(model["unmapped"]))
    else:
        out.append("<p>None.</p>")
    out.append("<h2>Map entries with no sample data</h2>")
    if model["nodata"]:
        out += _table(["Segment", "Element", "Name", "Target", "Reason"], model["nodata"])
    else:
        out.append("<p>None.</p>")
    out += ["</body>", "</html>"]
    return "\n".join(out) + "\n"
