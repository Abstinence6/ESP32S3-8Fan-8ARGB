import tempfile
import unittest
from pathlib import Path

from web_viewer import stage_viewer


class WebViewerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.site = self.root / "site"
        self.source = self.root / "native"
        self.site.mkdir()
        self.source.mkdir()
        (self.site / "index.html").write_text("<h2>Перевірки / експорт</h2>", encoding="utf-8")
        self.bundle = self.root / "kicanvas.js"
        self.license = self.root / "LICENSE.md"
        self.bundle.write_text("// test bundle")
        self.license.write_text("MIT")
        self.pcb = self.source / "NotOnlyFans.kicad_pcb"

    def stage(self, legacy=False):
        return stage_viewer(self.site, self.source, self.bundle, self.license, legacy)

    def test_archive_board_only(self):
        self.pcb.write_text("(kicad_pcb)")
        self.assertTrue(self.stage(legacy=True))
        viewer = self.site / "viewer"
        self.assertEqual((viewer / "files" / self.pcb.name).read_bytes(), self.pcb.read_bytes())
        self.assertFalse((viewer / "schematic.html").exists())
        page = (viewer / "index.html").read_text()
        self.assertIn('controls="full"', page)
        self.assertIn("Архівна плата", page)
        self.assertIn("viewer/index.html", (self.site / "index.html").read_text())

    def test_native_schematic_hierarchy(self):
        self.pcb.write_text("(kicad_pcb)")
        (self.source / "NotOnlyFans.kicad_sch").write_text("(kicad_sch)")
        (self.source / "sub").mkdir()
        (self.source / "sub" / "Power sheet.kicad_sch").write_text("(kicad_sch)")
        self.assertTrue(self.stage())
        self.assertIn("files/sub/Power%20sheet.kicad_sch",
                      (self.site / "viewer" / "schematic.html").read_text())

    def test_current_preview_warning(self):
        self.pcb.write_text("(kicad_pcb)")
        self.assertTrue(stage_viewer(self.site, self.source, self.bundle, self.license, current_preview=True))
        page = (self.site / "viewer/index.html").read_text(encoding="utf-8")
        self.assertIn("пробний імпорт, не верифіковано", page)
        self.assertNotIn("Архівна плата", page)

    def test_no_board_no_viewer(self):
        self.assertFalse(self.stage())
        self.assertFalse((self.site / "viewer").exists())

    def test_missing_bundle_keeps_fallback(self):
        self.pcb.write_text("(kicad_pcb)")
        self.bundle.unlink()
        self.assertTrue(self.stage())
        page = (self.site / "viewer" / "index.html").read_text()
        self.assertNotIn("<kicanvas-embed", page)
        self.assertIn("https://kicanvas.org/", page)
        self.assertIn("Завантажити PCB", page)


if __name__ == "__main__":
    unittest.main()
