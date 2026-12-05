import json
import tempfile
import unittest
from pathlib import Path

from edimapdoc import gaps, mapfile, profile, x12

from .helpers import SAMPLES, edi, make_map, parse, seg

BODY = [["BEG", "00", "SA", "PO-1"], ["PO1", "1", "5", "EA"], ["PER", "BD", "Demo"]]
FULL = {"BEG": seg("Header", BEG03=("PO number", "order.po")),
        "PO1": seg("Line", PO101=("Line", "line.no"), PO102=("Qty", "line.qty"))}


def run(body, segments, ignore=None, set_id="850", qualify=None):
    mapdef = make_map(segments, ["ST*", "SE*"] + (ignore or []), qualify, set_id)
    prof = profile.build(parse(edi(body)), set_id, mapdef.qualify)
    return gaps.analyze(prof, mapdef)


def only(found, code):
    return [f for f in found if f.code == code]


class MapTest(unittest.TestCase):
    def test_schema_check(self):
        for bad in [{"schema": "other/1", "set": "850"}, {"set": "850"}, [],
                    {"schema": "edimapdoc-map/1"}, {"schema": "edimapdoc-map/1", "set": "850",
                                                    "segments": []}]:
            with self.assertRaises(x12.InputError):
                mapfile.from_dict(bad)
        self.assertEqual(mapfile.load(SAMPLES / "map_850.json").set_id, "850")

    def test_bad_json_and_missing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "m.json"
            path.write_text("{not json", encoding="utf-8")
            with self.assertRaises(x12.InputError):
                mapfile.load(path)
            with self.assertRaises(x12.InputError):
                mapfile.load(Path(tmp) / "missing.json")

    def test_ignore_exact_and_prefix(self):
        m = make_map(ignore=["CTT02", "ST*"])
        self.assertTrue(m.is_ignored_element("CTT02"))
        self.assertFalse(m.is_ignored_element("CTT01"))
        self.assertTrue(m.is_ignored_element("ST01"))
        self.assertTrue(m.is_ignored_segment("ST"))
        self.assertFalse(m.is_ignored_segment("CTT"))

    def test_map001_unmapped_element(self):
        found = only(run(BODY + [["PO1", "2", "6", "EA", "9"]], dict(FULL, PER=seg("P"))),
                     "MAP001")
        self.assertEqual(sorted(f.key for f in found),
                         ["BEG/BEG01", "BEG/BEG02", "PER/PER01", "PER/PER02", "PO1/PO103",
                          "PO1/PO104"])
        self.assertTrue(all(f.severity == "warning" for f in found))

    def test_map001_message(self):
        found = only(run(BODY, FULL), "MAP001")
        f = [x for x in found if x.key == "PO1/PO103"][0]
        self.assertEqual(f.line(), "MAP001 warning  PO1/PO103  present in 1 of 1 samples, not mapped")

    def test_map002_mapped_without_value(self):
        segs = dict(FULL, BEG=seg("H", BEG03=("PO", "a"), BEG04=("Never", "b")))
        found = only(run(BODY, segs), "MAP002")
        self.assertEqual([f.key for f in found], ["BEG/BEG04"])

    def test_map003_unmapped_segment_once(self):
        found = only(run(BODY, FULL), "MAP003")
        self.assertEqual([f.key for f in found], ["PER"])
        self.assertEqual(only(run(BODY, FULL, ignore=["PER*"]), "MAP003"), [])
        # elements of an unmapped segment give no MAP001
        self.assertFalse([f for f in only(run(BODY, FULL), "MAP001") if f.key.startswith("PER")])

    def test_map004_map_segment_not_seen(self):
        found = only(run(BODY, dict(FULL, DTM=seg("Date", DTM01=("T", "x")))), "MAP004")
        self.assertEqual([(f.key, f.severity) for f in found], [("DTM", "info")])
        self.assertEqual(only(run(BODY, dict(FULL, DTM=seg("Date", DTM01=("T", "x")))),
                              "MAP002"), [])

    def test_map005_no_matching_set(self):
        found = only(run(BODY, FULL, set_id="810"), "MAP005")
        self.assertEqual([(f.key, f.severity) for f in found], [("810", "error")])
        self.assertEqual(only(run(BODY, FULL), "MAP005"), [])

    def test_map006_shared_target(self):
        segs = {"BEG": seg("H", BEG03=("a", "t.same"), BEG02=("b", "t.same"))}
        self.assertEqual([f.key for f in only(run(BODY, segs), "MAP006")], ["t.same"])
        shared = {"BEG": seg("H", BEG03=("a", "t.same", "", True), BEG02=("b", "t.same", "", True))}
        self.assertEqual(only(run(BODY, shared), "MAP006"), [])
        half = {"BEG": seg("H", BEG03=("a", "t.same", "", True), BEG02=("b", "t.same"))}
        self.assertEqual(len(only(run(BODY, half), "MAP006")), 1)

    def test_map007_constant_rule_with_many_values(self):
        body = [["PO1", "1", "5"], ["PO1", "2", "6"]]
        segs = {"PO1": seg("L", PO102=("Qty", "q", "constant 5"), PO101=("N", "n", "copy"))}
        found = only(run(body, segs), "MAP007")
        self.assertEqual([(f.key, f.severity) for f in found], [("PO1/PO102", "info")])
        quiet = {"PO1": seg("L", PO102=("Qty", "q", "copy"))}
        self.assertEqual(only(run(body, quiet), "MAP007"), [])

    def test_component_covered_by_parent(self):
        body = [["PO1", "1", "A>B"]]
        segs = {"PO1": seg("L", PO101=("n", "a"), PO102=("m", "b"))}
        self.assertEqual(only(run(body, segs), "MAP001"), [])

    def test_sample_map_findings(self):
        mapdef = mapfile.load(SAMPLES / "map_850.json")
        prof = profile.build(x12.read_files([SAMPLES / "850"]), "850", mapdef.qualify)
        found = [(f.code, f.key) for f in gaps.analyze(prof, mapdef)]
        self.assertEqual(found, [("MAP001", "PO1/PO106"), ("MAP001", "PO1/PO107"),
                                 ("MAP002", "DTM/DTM02"), ("MAP003", "PER"),
                                 ("MAP004", "N1[BT]")])
        json.dumps([f.to_dict() for f in gaps.analyze(prof, mapdef)])


if __name__ == "__main__":
    unittest.main()
