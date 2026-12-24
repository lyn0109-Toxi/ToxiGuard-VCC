import ast
import copy
from pathlib import Path
import unittest


class FakeStreamlit:
    def __init__(self): self.frames, self.captions = [], []
    def dataframe(self, rows, **kwargs): self.frames.append(rows)
    def caption(self, value): self.captions.append(value)


def extract(st):
    tree = ast.parse(Path(__file__).with_name("evidence_workbench_ui.py").read_text())
    names = {"_bi", "_label", "_recorded_value", "_runs"}
    nodes = [node for node in tree.body if isinstance(node, ast.ImportFrom) and node.module == "__future__"]
    nodes += [node for node in tree.body if isinstance(node, ast.Assign)
              and any(isinstance(x, ast.Name) and x.id == "_STATUS" for x in node.targets)]
    nodes += [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    scope = {"st": st}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "<ui>", "exec"), scope)
    return scope["_runs"]


class RunObservationDisplay(unittest.TestCase):
    def test_separate_original_and_recorded_fields(self):
        injected = '<img src=x onerror="alert(1)">'
        state = {"methods": {}, "runs": {
            "r1": {"observation": {"reported_text": injected, "qualifier": "below_loq", "value": None,
                                   "unit": "%", "lod": 0.01, "loq": 0.05, "estimated_value": None}},
            "r2": {"observation": {"reported_text": "", "qualifier": "exact", "value": 0,
                                   "unit": "mg", "lod": None, "loq": None}},
            "r3": {"observation": {"reported_text": "ND", "qualifier": "not_detected", "value": None}},
        }}
        original = copy.deepcopy(state)
        for language in ("ko", "en"):
            st = FakeStreamlit()
            extract(st)(state, language)
            first, zero, nd = st.frames[0]
            qualifier = "기록된 결과 구분" if language == "ko" else "Recorded result qualifier"
            numeric = "기록된 숫자·한계값" if language == "ko" else "Recorded numeric value / limit"
            raw = "원문 결과 표기" if language == "ko" else "Original reported result"
            self.assertEqual(first[raw], injected)
            self.assertEqual(first[qualifier], "정량한계 미만" if language == "ko" else "Below LOQ")
            self.assertEqual(first[numeric], "—")
            self.assertEqual((first["LOD"], first["LOQ"]), ("0.01", "0.05"))
            self.assertEqual(zero[numeric], "0")
            self.assertEqual(zero[raw], "—")
            self.assertEqual(nd[numeric], "—")
            self.assertEqual(nd[raw], "ND")
            self.assertTrue(any("기록된 구조화 입력" in c if language == "ko" else "recorded structured entries" in c for c in st.captions))
        self.assertEqual(state, original)



if __name__ == "__main__":
    unittest.main()
