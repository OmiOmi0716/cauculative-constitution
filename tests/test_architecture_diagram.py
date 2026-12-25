import copy, json, sys, unittest, xml.etree.ElementTree as ET
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import architecture_diagram as ad

class TestArchitectureDiagram(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((ROOT / "docs/architecture.json").read_text(encoding="utf-8"))

    def test_real_architecture_valid(self):
        self.assertEqual(ad.validate(self.data), [])
        ids = {n["id"] for n in self.data["nodes"]}
        self.assertTrue({"humans","ais","chamber","judge","memory","uncertainty","manipulation","ci"} <= ids)

    def test_svg_animated_and_wellformed(self):
        svg = ad.render_svg(self.data)
        ET.fromstring(svg)
        self.assertIn("animateMotion", svg)
        self.assertIn("LIVE", svg)
        for n in self.data["nodes"]:
            self.assertIn(n["title"], svg)

    def test_html_interactive(self):
        html = ad.render_html(self.data, ad.render_svg(self.data))
        for token in ("點一個節點", "深淺切換", "匯出 SVG", "live-panel-skill", "archify", "provenance"):
            self.assertIn(token, html)

    def test_validation_catches_overlap_overflow_bad_edge(self):
        bad = copy.deepcopy(self.data)
        bad["nodes"][1]["x"] = bad["nodes"][0]["x"]; bad["nodes"][1]["y"] = bad["nodes"][0]["y"]
        bad["nodes"][2]["title"] = "超" * 60
        bad["edges"].append({"from": "humans", "to": "nope", "label": "x"})
        errs = " ".join(ad.validate(bad))
        self.assertIn("overlap", errs); self.assertIn("overflow", errs); self.assertIn("edge endpoint", errs)

    def test_validation_catches_bad_provenance(self):
        bad = copy.deepcopy(self.data)
        bad["nodes"][0]["provenance"] = "no/such/file.py:99999"
        self.assertTrue(any("provenance" in e for e in ad.validate(bad)))

    def test_homepage_placement(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertLess(readme.index("architecture-live.svg"), readme.index("兩個核心"))
        self.assertIn("ythx-101/live-panel-skill", readme)
        self.assertIn("tt-a1i/archify", readme)
        platform = (ROOT / "platform/index.html").read_text(encoding="utf-8")
        self.assertIn("architecture-live.svg", platform)
        self.assertIn("architecture.html", platform)

if __name__ == "__main__":
    unittest.main()
