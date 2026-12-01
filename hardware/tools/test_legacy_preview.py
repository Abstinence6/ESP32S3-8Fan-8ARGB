import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import eda
import legacy_preview


class LegacyPreviewTests(unittest.TestCase):
    def test_partial_board_never_passes_full_project_gate(self):
        self.check_partial(False)

    def test_current_board_is_not_archive_or_approved(self):
        self.check_partial(True)

    def test_current_unrouted_before_exports(self):
        self.check_partial(True, unroute=True)

    def check_partial(self, current, unroute=False):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "old"
            source.mkdir()
            (source / "A.PrjPcb").write_text(
                "[Document1]\nDocumentPath=A.SchDoc\n[Document2]\nDocumentPath=A.PcbDoc\n")
            for name in ("A.SchDoc", "A.PcbDoc"):
                (source / name).write_bytes(eda.CFB + bytes(64))
            config = root / "selection.json"
            eda.json_write(config, {"project": "A.PrjPcb",
                           "root_schematic": "A.SchDoc", "board": "A.PcbDoc"})
            before = eda.fingerprint(source)
            calls = []
            def fake_run(args, log, **kwargs):
                calls.append(args)
                log.write_text("mock output")
                if args[1:3] == ["pcb", "import"]:
                    Path(args[args.index("-o") + 1]).write_text("(kicad_pcb (version 20250121) (footprint \"X\") (segment (net \"A\")) (via (net \"A\")))")
                elif unroute:
                    board = Path(args[-1])
                    if board.suffix == ".kicad_pcb":
                        self.assertNotIn("(segment ", board.read_text())
                        self.assertNotIn("(via ", board.read_text())
                return 0
            with patch.object(eda, "migrate", side_effect=eda.DesignError("No CLI full import")):
                with patch.object(eda, "run", side_effect=fake_run):
                    rc = legacy_preview.preview(source, config, root / "site", root / "native", current=current, unroute=unroute)
            self.assertEqual(rc, 1)
            self.assertEqual(eda.fingerprint(source), before)
            status = json.loads((root / "site/status.json").read_text())
            self.assertEqual(status["status"], "CURRENT_PREVIEW_PCB_ONLY" if current else "ARCHIVAL_PCB_ONLY")
            self.assertEqual(status["revision"], "CURRENT_ALTIUM_PREVIEW_ONLY" if current else "ARCHIVAL_DEMO_ONLY")
            self.assertFalse(status["rules_pass"])
            self.assertTrue((root / "native/NotOnlyFans.kicad_pcb").is_file())
            self.assertFalse((root / "native/NotOnlyFans.kicad_sch").exists())
            self.assertTrue((root / ("site/current-preview-kicad.zip" if current else "site/legacy-kicad.zip")).is_file())
            self.assertTrue((root / ("native/current-preview-provenance.json" if current else "native/legacy-provenance.json")).is_file())
            self.assertIn("АКТУАЛЬНІ ВИХІДНИКИ" if current else "АРХІВНА РЕВІЗІЯ", (root / "site/index.html").read_text())
            if unroute:
                self.assertEqual(status["routing_removed"]["segments"], 1)
                self.assertEqual(status["routing_removed"]["vias"], 1)
                self.assertIn("БЕЗ ТРАСУВАННЯ", (root / "site/index.html").read_text())
            self.assertFalse(any("gerbers" in cmd or "drill" in cmd for cmd in calls))


if __name__ == "__main__":
    unittest.main()
