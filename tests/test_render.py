import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

from edimapdoc import profile, render_html, render_md

from .helpers import edi, make_map, parse, run_cli, seg, SAMPLES

SEGS = {"BEG": seg("Order header", BEG03=("PO number", "order.po", "copy"),
                   BEG05=("PO date", "order.date", "CCYYMMDD to ISO date"))}


def model(values, mask=False, segs=SEGS):
    body = [["BEG", "00", "SA", v, "", "20260301"] for v in values]
    ics = parse(edi(body))
    mapdef = make_map(segs)
    prof = profile.build(ics, "850")
    return render_md.build_model(ics, prof, mapdef, mask=mask)


class Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.classes = [], []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.classes += [v for k, v in attrs if k == "class"]


class RenderTest(unittest.TestCase):
    def test_markdown_row_per_mapped_element(self):
        md = render_md.render(model(["PO-1"]))
        self.assertIn("| BEG03 | PO number | order.po | copy | 1 of 1 | 4 | PO-1 |", md)
        self.assertIn("| BEG05 | PO date | order.date | CCYYMMDD to ISO date | 1 of 1 | 8 | 20260301 |", md)
        self.assertIn("## BEG - Order header", md)
        self.assertIn("## Unmapped elements", md)
        self.assertIn("## Map entries with no sample data", md)

    def test_pipe_escaped(self):
        md = render_md.render(model(["A|B"]))
        self.assertIn("A\\|B", md)
        self.assertNotIn("| A|B |", md)

    def test_html_parses_and_has_no_script(self):
        html = render_html.render(model(["PO-1"]))
        p = Tags()
        p.feed(html)
        self.assertIn("table", p.tags)
        self.assertNotIn("script", p.tags)
        self.assertIn("unmapped", p.classes)  # BEG01 and BEG02 are not mapped
        self.assertTrue(html.startswith("<!DOCTYPE html>"))

    def test_html_escapes_text(self):
        html = render_html.render(model(["<b>&x"]))
        self.assertIn("&lt;b&gt;&amp;x", html)
        self.assertNotIn("<b>", html)
        segs = {"BEG": seg("<i>Head</i>", BEG03=("<u>PO</u>", "t"))}
        self.assertNotIn("<u>", render_html.render(model(["x"], segs=segs)))

    def test_mask_keeps_length(self):
        self.assertEqual(render_md.mask_value("Ab-12 x"), "XX-99 X")
        m = model(["PO-1001"], mask=True)
        row = [r for r in [s for s in m["segments"] if s["key"] == "BEG"][0]["rows"] if r["key"] == "BEG03"][0]
        self.assertEqual(row["values"], "XX-9999")
        self.assertNotIn("PO-1001", render_md.render(m))
        self.assertEqual(row["max_length"], "7")

    def test_two_runs_identical_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("a", "b"):
                code, _, _ = run_cli("doc", SAMPLES / "850", "--map", SAMPLES / "map_850.json",
                                     "--out", Path(tmp) / name)
                self.assertEqual(code, 0)
            for f in ("mapping.md", "mapping.html"):
                a = (Path(tmp) / "a" / f).read_bytes()
                self.assertEqual(a, (Path(tmp) / "b" / f).read_bytes())
                self.assertNotIn(b"\r", a)


if __name__ == "__main__":
    unittest.main()
