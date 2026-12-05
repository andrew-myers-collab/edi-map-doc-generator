import unittest

from edimapdoc import x12

from .helpers import edi, parse

BODY = [["BEG", "00", "SA", "PO-1"]]


def codes(text):
    return [f.code for ic in parse(text) for f in x12.check_envelope(ic)]


class EnvelopeTest(unittest.TestCase):
    def test_good_file_is_quiet(self):
        self.assertEqual(codes(edi(BODY)), [])

    def test_map010_segment_count(self):
        self.assertEqual(codes(edi(BODY, se01="9")), ["MAP010"])

    def test_map011_control_numbers(self):
        self.assertEqual(codes(edi(BODY, se02="0002")), ["MAP011"])
        self.assertEqual(codes(edi(BODY, ge02="999")), ["MAP011"])
        self.assertEqual(codes(edi(BODY, iea02="000000999")), ["MAP011"])

    def test_map012_counts(self):
        self.assertEqual(codes(edi(BODY, ge01="2")), ["MAP012"])
        self.assertEqual(codes(edi(BODY, iea01="3")), ["MAP012"])

    def test_severity(self):
        ic = parse(edi(BODY, se01="9", ge01="2"))[0]
        sev = {f.code: f.severity for f in x12.check_envelope(ic)}
        self.assertEqual(sev, {"MAP010": "error", "MAP012": "warning"})


if __name__ == "__main__":
    unittest.main()
