import unittest

from edimapdoc import profile

from .helpers import edi, parse


def two_files():
    a = parse(edi([["PO1", "1", "5", "EA"], ["PO1", "2", "6", "EA"]]), "a.edi")
    b = parse(edi([["PO1", "1", "", "EA"]]), "b.edi")
    return a + b


class ProfileTest(unittest.TestCase):
    def test_samples_with_vs_occurrences(self):
        prof = profile.build(two_files())
        qty = prof.segments["PO1"].elements["PO102"]
        self.assertEqual((qty.samples_with, qty.occurrences), (1, 2))
        unit = prof.segments["PO1"].elements["PO103"]
        self.assertEqual((unit.samples_with, unit.occurrences), (2, 3))
        self.assertEqual(prof.segments["PO1"].occurrences, 3)
        self.assertEqual(prof.n_files, 2)

    def test_max_length(self):
        text = edi([["PO1", "1", "5"], ["PO1", "2", "12345"]])
        prof = profile.build(parse(text))
        self.assertEqual(prof.segments["PO1"].elements["PO102"].max_length, 5)

    def test_three_distinct_values_in_order(self):
        body = [["PO1", "1", v] for v in ["B", "A", "B", "C", "D"]]
        prof = profile.build(parse(edi(body)))
        ep = prof.segments["PO1"].elements["PO102"]
        self.assertEqual(ep.values, ["B", "A", "C"])
        self.assertEqual(ep.occurrences, 5)

    def test_qualifier_keys(self):
        body = [["N1", "ST", "Acme"], ["N1", "BT", "Bolt"], ["N1", "", "None"], ["REF", "DP", "1"]]
        prof = profile.build(parse(edi(body)), qualify={"N1": "N101"})
        self.assertEqual([k for k in prof.segments if k.startswith("N1")],
                         ["N1[ST]", "N1[BT]", "N1"])
        self.assertIn("REF", prof.segments)
        self.assertEqual(prof.segments["N1[ST]"].elements["N102"].values, ["Acme"])
        prof2 = profile.build(parse(edi(body)), qualify={"REF": "REF01"})
        self.assertIn("REF[DP]", prof2.segments)

    def test_set_filter(self):
        text = edi([["BEG", "00"]], set_id="850") + edi([["BIG", "20260301"]], set_id="810",
                                                      isa13="000000102")
        ics = parse(text)
        self.assertIn("BIG", profile.build(ics).segments)
        only = profile.build(ics, set_id="850")
        self.assertIn("BEG", only.segments)
        self.assertNotIn("BIG", only.segments)
        self.assertEqual(only.n_sets, 1)

    def test_component_keys(self):
        prof = profile.build(parse(edi([["PO1", "1", "A>B"]])))
        self.assertEqual(sorted(prof.segments["PO1"].elements),
                         ["PO101", "PO102", "PO102-1", "PO102-2"])


if __name__ == "__main__":
    unittest.main()
