"""Offline tests: python -m unittest"""
import tempfile, unittest
from pathlib import Path
import voicebench as vb

class Tests(unittest.TestCase):
    def test_tags_and_commas_are_ignored(self):
        self.assertEqual(vb.norm("<happy>Pay 1,200 now! [LAUGH]"), "pay 1200 now")

    def test_break_cases_repeat_exactly(self):
        self.assertEqual(vb.break_cases(10), vb.break_cases(10))

    def test_bad_llm_cases_are_dropped(self):
        raw = 'ok [{"text":"Hello","lang":"en-IN"},{"text":"x","lang":"fr-FR"}]'
        self.assertEqual([c[0] for c in vb.parse_cases(raw)], ["Hello"])

    def test_mock_run_passes(self):
        with tempfile.TemporaryDirectory() as d:
            rows = vb.run(vb.Mock(), vb.CASES[:2], Path(d))
        self.assertEqual([r["status"] for r in rows], ["pass", "pass"])

if __name__ == "__main__":
    unittest.main()