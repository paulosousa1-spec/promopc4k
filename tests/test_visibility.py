import unittest
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "scripts" / "pesquisar.py").read_text(encoding="utf-8")

class VisibilityRegressionTests(unittest.TestCase):
    def test_backend_publishes_all_detected_desktops(self):
        self.assertIn("results=detected", SOURCE)
        self.assertNotIn('results=[x for x in detected if x.get("adequado_4k")]', SOURCE)

    def test_4k_is_a_label_not_an_exclusion(self):
        self.assertIn('"adequados_4k":sum(1 for x in detected if x.get("adequado_4k"))', SOURCE)
        self.assertIn('"abaixo_do_objetivo_4k":sum(1 for x in detected if not x.get("adequado_4k"))', SOURCE)

    def test_search_covers_more_retailers(self):
        for domain in ("amazon.es", "mediamarkt.es", "worten.pt", "fnac.pt", "chip7.pt"):
            self.assertIn(domain, SOURCE)

    def test_candidate_limit_is_explicit_and_increased(self):
        match = re.search(r"MAX_PRODUCTS\s*=\s*(\d+)", SOURCE)
        self.assertIsNotNone(match)
        self.assertGreaterEqual(int(match.group(1)), 100)

if __name__ == "__main__":
    unittest.main(verbosity=2)
