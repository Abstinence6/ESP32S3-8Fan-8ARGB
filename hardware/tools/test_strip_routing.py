import tempfile
import unittest
from pathlib import Path

from strip_routing import board_items, strip_routing


class StripRoutingTests(unittest.TestCase):
    def check(self, content, error=False):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "board.kicad_pcb"
            path.write_bytes(content)
            if error:
                with self.assertRaises(ValueError):
                    strip_routing(path)
                self.assertEqual(path.read_bytes(), content)
                return
            summary = strip_routing(path)
            return summary, path.read_bytes()

    def test_only_top_level_routing_removed(self):
        fp = b'(footprint "part (x)" (at 1 2) (pad "1" thru_hole circle (net "GND")) (fp_arc (start 1 2)))'
        outline = b'(gr_line (layer "Edge.Cuts"))'
        keepout = b'(zone (layer "F.Cu") (keepout (tracks not_allowed)))'
        content = b'(kicad_pcb\n\t' + fp + b'\n\t(segment (net "GND"))\n\t(arc (net "GND"))\n\t(via (net "GND"))\n\t' + outline + b'\n\t' + keepout + b'\n)\n'
        summary, result = self.check(content)
        self.assertEqual(summary, {"segments": 1, "arcs": 1, "vias": 1, "footprints_preserved": 1})
        self.assertEqual(result, b'(kicad_pcb\n\t' + fp + b'\n\t' + outline + b'\n\t' + keepout + b'\n)\n')
        self.assertEqual([n for n, a, b in board_items(result)], [b"footprint", b"gr_line", b"zone"])

    def test_compact_and_escaped_text(self):
        content = b'(kicad_pcb (gr_text "a \\" (via) b") (via (at 1 2))(segment (net "X")))'
        summary, result = self.check(content)
        self.assertEqual(summary["vias"], 1)
        self.assertEqual(summary["segments"], 1)
        self.assertIn(b'(gr_text "a \\" (via) b")', result)

    def test_refuse_ambiguous_copper(self):
        for item in (b'(zone (filled_polygon (pts)))', b'(gr_line (layer "F.Cu"))', b'(group "" (members "uuid"))'):
            with self.subTest(item=item):
                self.check(b'(kicad_pcb ' + item + b' (via))', error=True)

    def test_refuse_broken_structure(self):
        self.check(b'(kicad_pcb (segment)', error=True)

    def test_idempotent(self):
        data = b'(kicad_pcb (footprint "X"))'
        summary, result = self.check(data)
        self.assertEqual(summary["segments"] + summary["vias"] + summary["arcs"], 0)
        self.assertEqual(result, data)


if __name__ == "__main__":
    unittest.main()
