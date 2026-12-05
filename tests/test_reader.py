import unittest

from edimapdoc import x12

from .helpers import SAMPLES, edi, parse, run_cli

BODY = [["BEG", "00", "SA", "PO-1"], ["PO1", "1", "5", "EA"], ["PO1", "2", "6", "CA"]]


def tags(ic):
    return [s.tag for g in ic.groups for t in g.sets for s in t.segments]


class ReaderTest(unittest.TestCase):
    def test_delimiters_from_isa(self):
        ic = parse(edi(BODY))[0]
        self.assertEqual((ic.element_sep, ic.component_sep, ic.segment_term), ("*", ">", "~"))
        self.assertEqual(ic.sender, "DEMOSENDER")
        self.assertEqual(ic.receiver, "DEMORECEIVER")
        self.assertEqual(tags(ic), ["ST", "BEG", "PO1", "PO1", "SE"])

    def test_other_delimiters(self):
        ic = parse(edi(BODY, sep="|", csep="^", term="!"))[0]
        self.assertEqual((ic.element_sep, ic.component_sep, ic.segment_term), ("|", "^", "!"))
        self.assertEqual(tags(ic), ["ST", "BEG", "PO1", "PO1", "SE"])
        self.assertEqual(ic.groups[0].sets[0].segments[1].elements, ["00", "SA", "PO-1"])

    def test_crlf_after_terminator(self):
        ic = parse(edi(BODY, nl="\r\n"))[0]
        self.assertEqual(tags(ic), ["ST", "BEG", "PO1", "PO1", "SE"])
        self.assertEqual(ic.iea.element(2), "000000101")

    def test_components_split(self):
        ic = parse(edi([["PO1", "1", "A>B>C"]]))[0]
        seg = ic.groups[0].sets[0].segments[1]
        self.assertEqual(seg.components(2, ic.component_sep), ["A", "B", "C"])

    def test_repeated_segments_kept(self):
        ic = parse(edi(BODY))[0]
        po1 = [s for s in ic.groups[0].sets[0].segments if s.tag == "PO1"]
        self.assertEqual([s.element(1) for s in po1], ["1", "2"])

    def test_bom_skipped(self):
        ic = parse(edi(BODY, bom=True))[0]
        self.assertEqual(ic.control, "000000101")

    def test_no_isa_exits_2(self):
        with self.assertRaises(x12.InputError):
            parse("GS*PO*A*B~")
        code, _, err = run_cli("usage", SAMPLES / "bad" / "no_isa.edi")
        self.assertEqual(code, 2)
        self.assertIn("MAP090", err)

    def test_short_isa_exits_2(self):
        with self.assertRaises(x12.InputError):
            parse("ISA*00*          *00*~")
        with self.assertRaises(x12.InputError):
            parse("ISA*00*  *00*" + "X" * 100 + "~")

    def test_bad_tag_exits_2(self):
        text = edi(BODY).replace("BEG*", "bad1*")
        with self.assertRaises(x12.InputError) as ctx:
            parse(text)
        self.assertIn("segment 4", str(ctx.exception))

    def test_two_interchanges_in_one_file(self):
        text = edi(BODY) + edi(BODY, isa13="000000102")
        self.assertEqual([i.control for i in parse(text)], ["000000101", "000000102"])


if __name__ == "__main__":
    unittest.main()
