import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAN = ROOT / "docs" / "product" / "bookos-1.0-plan.md"


class ProductPlanTest(unittest.TestCase):
    def setUp(self):
        self.text = PLAN.read_text(encoding="utf-8")

    def test_required_areas_present(self):
        for area in ("Design system and brand", "First run", "Settings", "Performance budgets",
                     "Customization", "Manageability", "Security", "Reliability",
                     "Accessibility", "i18n", "Hardware support matrix", "Roadmap", "risks"):
            self.assertIn(area, self.text, area)

    def test_cited_repo_files_exist(self):
        # Stale citations are the main way a plan like this rots.
        paths = set(re.findall(r"`((?:docs|device|scripts|tests)/[\w./-]+\.(?:md|sh|py|c))`", self.text))
        self.assertTrue(paths)
        for rel in paths:
            self.assertTrue((ROOT / rel).exists(), rel)

    def test_priorities_used(self):
        for p in ("P0", "P1", "P2"):
            self.assertIn(p, self.text)


if __name__ == "__main__":
    unittest.main()
