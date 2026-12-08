"""Focused checks of LOD/LOQ guidance without importing the Streamlit app."""
import ast
from pathlib import Path
import unittest


SOURCE = Path(__file__).resolve().parents[1] / "app.py"
tree = ast.parse(SOURCE.read_text(encoding="utf-8"), filename=str(SOURCE))
functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)
             and node.name in {"evaluate_lod_linearity", "localize_note"}]
assert len(functions) == 2
namespace = {}
exec(compile(ast.Module(body=functions, type_ignores=[]), str(SOURCE), "exec"), namespace)
evaluate = namespace["evaluate_lod_linearity"]
localize = namespace["localize_note"]

ZERO = "LOD or LOQ is zero. Check the values, units, and evidence that both apply to the same method; zero may indicate missing input or rounding."
EQUAL = "LOD and LOQ are equal. Check the values, units, and evidence that both apply to the same method; rounding may affect the displayed values."
INVERTED = "LOD is greater than LOQ. Check the values, units, and evidence that both apply to the same method."
ACCEPTABLE = "LOD/LOQ and intercept risk are acceptable for the current reference concentration."


def result(**changes):
    args = dict(reference_conc=100, lod=1, loq=2, r2=.999, intercept=0,
                response_100=1000, response_loq=100, lowest_level_pct=10)
    args.update(changes)
    return evaluate(**args)


class LodGuardTests(unittest.TestCase):
    def test_normal_keeps_existing_result(self):
        self.assertEqual(result(), {"lod_pct": 1.0, "loq_pct": 2.0,
                                   "intercept_100_pct": 0.0, "intercept_loq_pct": 0.0,
                                   "notes": [ACCEPTABLE]})

    def test_inverted_and_equal_suppress_acceptable(self):
        for lod, loq, warning in ((2, 1, INVERTED), (1, 1, EQUAL)):
            with self.subTest(lod=lod, loq=loq):
                notes = result(lod=lod, loq=loq)["notes"]
                self.assertIn(warning, notes)
                self.assertNotIn(ACCEPTABLE, notes)

    def test_zero_values_and_inverted_zero(self):
        for lod, loq in ((0, 0), (0, 1), (1, 0)):
            with self.subTest(lod=lod, loq=loq):
                notes = result(lod=lod, loq=loq)["notes"]
                self.assertIn(ZERO, notes)
                self.assertNotIn(ACCEPTABLE, notes)
                if lod > loq:
                    self.assertIn(INVERTED, notes)

    def test_other_warnings_are_retained(self):
        notes = result(lod=2, loq=1, r2=.985, intercept=100,
                       lowest_level_pct=.5)["notes"]
        self.assertIn(INVERTED, notes)
        self.assertTrue(any("R2 is below" in note for note in notes))
        self.assertTrue(any("2% of the 100%" in note for note in notes))
        self.assertTrue(any("5% of the LOQ" in note for note in notes))
        self.assertTrue(any("lowest linearity level" in note for note in notes))
        self.assertNotIn(ACCEPTABLE, notes)

    def test_bilingual_warning_text(self):
        for warning in (ZERO, EQUAL, INVERTED):
            with self.subTest(warning=warning):
                self.assertNotIn("acceptable", warning)
                self.assertEqual(localize(warning, "en"), warning)
                korean = localize(warning, "ko")
                self.assertNotEqual(korean, warning)
                self.assertIn("단위", korean)
                self.assertIn("시험법", korean)


if __name__ == "__main__":
    unittest.main()
