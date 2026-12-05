import json
import shutil
import tempfile
import unittest
from pathlib import Path

from edimapdoc import x12
from tools import gen_samples

from .helpers import SAMPLES, edi, run_cli

MAP = SAMPLES / "map_850.json"


def segments(path):
    return [[s.tag, s.elements] for ic in x12.read_files([path]) for g in ic.groups
            for t in g.sets for s in t.segments]


class CliTest(unittest.TestCase):
    def test_demo_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, _ = run_cli("doc", SAMPLES / "850", "--map", MAP, "--out", tmp)
        lines = out.splitlines()
        self.assertEqual(code, 0)
        self.assertEqual(lines[0], "read 3 files, 3 transaction sets (850), 14 segment keys")
        self.assertEqual(lines[1], "MAP001 warning  PO1/PO106  present in 3 of 3 samples, not mapped")
        self.assertTrue(lines[-2].startswith("wrote "))
        self.assertEqual(lines[-1], "findings: 0 error, 4 warning, 1 info")
        self.assertEqual([l[:6] for l in lines[1:-2]],
                         ["MAP001", "MAP001", "MAP002", "MAP003", "MAP004"])

    def test_doc_exit_1_on_error_finding(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, _ = run_cli("doc", SAMPLES / "bad" / "se_count.edi", "--map", MAP,
                                   "--out", tmp)
            self.assertTrue((Path(tmp) / "mapping.md").exists())
        self.assertEqual(code, 1)
        self.assertIn("MAP010", out)

    def test_doc_title_and_exit_2_on_bad_map(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _, _ = run_cli("doc", SAMPLES / "850", "--map", MAP, "--out", tmp,
                                 "--title", "Partner X")
            self.assertEqual(code, 0)
            self.assertTrue((Path(tmp) / "mapping.md").read_text(encoding="utf-8")
                            .startswith("# Partner X\n"))
            code, _, err = run_cli("doc", SAMPLES / "850", "--map", Path(tmp) / "none.json",
                                   "--out", tmp)
        self.assertEqual(code, 2)
        self.assertIn("MAP090", err)

    def test_doc_mask(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_cli("doc", SAMPLES / "850", "--map", MAP, "--out", tmp, "--mask")
            text = (Path(tmp) / "mapping.md").read_text(encoding="utf-8")
        self.assertNotIn("Acme", text)
        self.assertNotIn("PO-1001", text)
        self.assertIn("XX-9999", text)

    def test_gaps_text_and_json(self):
        code, out, _ = run_cli("gaps", SAMPLES / "850", "--map", MAP)
        self.assertEqual(code, 0)
        self.assertEqual(len(out.splitlines()), 5)
        code, out, _ = run_cli("gaps", SAMPLES / "850", "--map", MAP, "--format", "json")
        data = json.loads(out)
        self.assertEqual([d["code"] for d in data],
                         ["MAP001", "MAP001", "MAP002", "MAP003", "MAP004"])
        code, out, _ = run_cli("gaps", SAMPLES / "bad" / "se_count.edi", "--map", MAP)
        self.assertEqual(code, 1)

    def test_gaps_map005_is_error(self):
        code, out, _ = run_cli("gaps", SAMPLES / "850", "--map", self._map("810"))
        self.assertEqual(code, 1)
        self.assertIn("MAP005 error", out)

    def _map(self, set_id):
        tmp = tempfile.mkdtemp()
        path = Path(tmp) / "m.json"
        path.write_text(json.dumps({"schema": "edimapdoc-map/1", "set": set_id}),
                        encoding="utf-8")
        self.addCleanup(shutil.rmtree, tmp, True)
        return path

    def test_usage_text_json_and_set(self):
        code, out, _ = run_cli("usage", SAMPLES / "850")
        self.assertEqual(code, 0)
        self.assertIn("PO1: in 3 of 3 files, 6 occurrences", out)
        code, out, _ = run_cli("usage", SAMPLES / "850", "--set", "850", "--format", "json",
                               "--qualify", "N1:N101,REF:REF01")
        data = json.loads(out)
        self.assertIn("N1[ST]", data["segments"])
        self.assertIn("REF[DP]", data["segments"])
        self.assertEqual(data["segments"]["PO1"]["elements"]["PO102"]["max_length"], 2)
        code, out, _ = run_cli("usage", SAMPLES / "850", "--set", "810", "--format", "json")
        self.assertEqual(json.loads(out)["segments"], {})

    def test_usage_bad_inputs_exit_2(self):
        self.assertEqual(run_cli("usage", SAMPLES / "bad" / "no_isa.edi")[0], 2)
        self.assertEqual(run_cli("usage", SAMPLES / "missing_dir")[0], 2)
        self.assertEqual(run_cli("usage", SAMPLES / "850", "--qualify", "N1:ZZ")[0], 2)

    def test_folder_files_sorted_and_filtered(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("b.edi", "a.x12", "c.txt", "d.csv"):
                (Path(tmp) / name).write_text(edi([["BEG", "00"]]), encoding="utf-8")
            names = [Path(p).name for p in x12.collect_files([tmp])]
        self.assertEqual(names, ["a.x12", "b.edi", "c.txt"])


class SampleTest(unittest.TestCase):
    def test_separator_variant_reads_same_segments(self):
        # write the order of po_1003 again with the usual delimiters, then compare
        order = dict(gen_samples.ORDERS[2], sep="*", csep=">", nl="")
        with tempfile.TemporaryDirectory() as tmp:
            plain = Path(tmp) / "plain.edi"
            plain.write_text(gen_samples.build_edi(order), encoding="utf-8")
            self.assertEqual(segments(plain), segments(SAMPLES / "850" / "po_1003.edi"))
            self.assertGreater(len(segments(plain)), 10)
        ic = x12.read_files([SAMPLES / "850" / "po_1003.edi"])[0]
        self.assertEqual((ic.element_sep, ic.component_sep), ("|", "^"))
        self.assertIn("\n", (SAMPLES / "850" / "po_1003.edi").read_text(encoding="utf-8"))

    def test_generated_samples_match_committed_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            for path in gen_samples.main(tmp):
                rel = path.relative_to(tmp)
                committed = (SAMPLES.parent / rel).read_text(encoding="utf-8")
                self.assertEqual(path.read_text(encoding="utf-8"), committed, str(rel))

    def test_bad_samples(self):
        self.assertEqual(run_cli("gaps", SAMPLES / "bad" / "no_isa.edi", "--map", MAP)[0], 2)
        code, out, _ = run_cli("gaps", SAMPLES / "bad" / "se_count.edi", "--map", MAP)
        self.assertEqual((code, out.splitlines()[0][:6]), (1, "MAP010"))

    def test_samples_use_only_demo_values(self):
        text = "".join(p.read_text(encoding="utf-8") for p in (SAMPLES / "850").iterdir())
        for word in ("DEMOSENDER", "DEMORECEIVER", "DEMO-ITEM-1", "Acme Distribution"):
            self.assertIn(word, text)


if __name__ == "__main__":
    unittest.main()
