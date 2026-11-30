"""Host-only tests: source selection, isolation and fail-closed behavior."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import eda


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.src = self.root / "altium-current"
        self.src.mkdir()
        self.out = self.root / "out"

    def inputs(self):
        (self.src / "Project.PrjPcb").write_text(
            "[Document1]\nDocumentPath=Root.SchDoc\n"
            "[Document2]\nDocumentPath=Channel.SchDoc\n"
            "[Document3]\nDocumentPath=Board.PcbDoc\n"
            "[Document4]\nDocumentPath=Libraries\\Parts.PcbLib\n",
            encoding="utf-8")
        for name in ("Root.SchDoc", "Channel.SchDoc", "Board.PcbDoc"):
            (self.src / name).write_bytes(eda.CFB + bytes(512))
        cfg = {"project": "Project.PrjPcb",
               "root_schematic": "Root.SchDoc", "board": "Board.PcbDoc"}
        eda.json_write(self.src / "import.json", cfg)
        return cfg

    @staticmethod
    def native(target, child=True):
        target.mkdir(parents=True, exist_ok=True)
        (target / "NotOnlyFans.kicad_pro").write_text("{}")
        (target / "NotOnlyFans.kicad_sch").write_text("(kicad_sch (version 20250114))")
        (target / "NotOnlyFans.kicad_pcb").write_text("(kicad_pcb (version 20250121))")
        if child:
            (target / "Channel.kicad_sch").write_text("(kicad_sch (version 20250114))")

    def test_empty_input_no_legacy_fallback(self):
        with self.assertRaises(eda.DesignError):
            eda.select_sources(self.src)
        self.assertEqual(eda.review(self.src, self.out), 0)
        self.assertEqual(json.loads((self.out / "status.json").read_text())["status"],
                         "WAITING_FOR_CURRENT_PROJECT")

    def test_select_and_missing_library(self):
        self.inputs()
        project, sch, board, sheets, missing = eda.select_sources(self.src)
        self.assertEqual((project.name, sch.name, board.name),
                         ("Project.PrjPcb", "Root.SchDoc", "Board.PcbDoc"))
        self.assertEqual(len(sheets), 2)
        self.assertEqual(missing, ["Libraries/Parts.PcbLib"])
        (self.src / "Channel.SchDoc").unlink()
        with self.assertRaises(eda.DesignError):
            eda.select_sources(self.src)

    def test_path_traversal_and_pointer_rejected(self):
        cfg = self.inputs()
        bad = dict(cfg, root_schematic="../Root.SchDoc")
        eda.json_write(self.src / "import.json", bad)
        with self.assertRaises(eda.DesignError):
            eda.select_sources(self.src)
        eda.json_write(self.src / "import.json", cfg)
        (self.src / "Board.PcbDoc").write_text("version https://git-lfs.github.com/spec/v1\n")
        with self.assertRaises(eda.DesignError):
            eda.select_sources(self.src)

    def test_unavailable_full_import_is_not_success(self):
        self.inputs()
        with patch.object(eda, "run", side_effect=[0, 2]):
            # Simulate version output separately, since migrate reads it.
            def cli(args, log, **kwargs):
                log.write_text("mock KiCad")
                return 0 if args[1] == "version" else 2
            with patch.object(eda, "run", side_effect=cli):
                with self.assertRaises(eda.DesignError):
                    eda.migrate(self.src, self.out)
        self.assertNotEqual(json.loads((self.out / "import-report.json").read_text())["status"],
                            "IMPORTED_NOT_VALIDATED")

    def test_import_and_publish_preserve_original(self):
        self.inputs()
        old = eda.fingerprint(self.src)
        def cli(args, log, **kwargs):
            log.write_text("mock KiCad")
            if args[1] == "import" and "--output" in args:
                self.native(Path(args[args.index("--output")+1]).parent)
            return 0
        with patch.object(eda, "run", side_effect=cli):
            eda.migrate(self.src, self.out)
        self.assertEqual(eda.fingerprint(self.src), old)
        dest = self.root / "native"
        eda.publish_candidate(self.out, dest)
        self.assertTrue((dest / "Channel.kicad_sch").is_file())
        self.assertTrue((dest / "import-provenance.json").is_file())
        with self.assertRaises(eda.DesignError):
            eda.publish_candidate(self.out, dest)

    def test_import_blocks_missing_sheet(self):
        self.inputs()
        def cli(args, log, **kwargs):
            log.write_text("mock KiCad")
            if args[1] == "import" and "--output" in args:
                self.native(Path(args[args.index("--output")+1]).parent, child=False)
            return 0
        with patch.object(eda, "run", side_effect=cli):
            with self.assertRaises(eda.DesignError):
                eda.migrate(self.src, self.out)
        with self.assertRaises(eda.DesignError):
            eda.publish_candidate(self.out, self.root / "native")

    def test_rule_failures_block_manufacturing(self):
        src = self.root / "native"
        self.native(src)
        calls = []
        def cli(args, log, **kwargs):
            calls.append(args)
            log.write_text("mock output")
            if "erc" in args or "drc" in args:
                Path(args[args.index("-o")+1]).write_text("{}")
                return 5
            return 0
        with patch.object(eda, "run", side_effect=cli):
            self.assertEqual(eda.review(src, self.out, manufacture=True), 1)
        status = json.loads((self.out / "status.json").read_text())
        self.assertFalse(status["rules_pass"])
        self.assertEqual(status["results"]["manufacturing"], "BLOCKED by ERC/DRC")
        self.assertFalse(any("gerbers" in cmd or "drill" in cmd for cmd in calls))
        self.assertTrue((self.out / "index.html").is_file())


if __name__ == "__main__":
    unittest.main()
