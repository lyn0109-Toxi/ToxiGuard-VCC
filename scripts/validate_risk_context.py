"""End-to-end checks for bilingual alerts and quoted evidence."""
import csv
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.evaluate_document_triage import assess, CHALLENGE, screen, record
from document_risk_ui import alert_memo


class ContextTest(unittest.TestCase):
    def test_previous_misses(self):
        for counts in assess(CHALLENGE).values():
            self.assertEqual(counts['exact'], counts['examples'])

    def test_extra_regressions(self):
        # Known development examples. Not independent validation.
        path = Path(__file__).with_name("triage_context.tsv")
        with path.open(encoding="utf8") as f:
            cases = [(r["language"], None if r["category"] == "neutral" else r["category"], r["text"])
                     for r in csv.DictReader(f, delimiter="\t")]
        self.assertEqual(len(cases), 64)
        for counts in assess(cases).values():
            self.assertEqual(counts["fp"], 0)
            self.assertGreaterEqual(counts["tp"], 12)

    def test_follow_up_language_probes(self):
        # Regressions discovered during review, not an independent performance estimate.
        path = Path(__file__).with_name("triage_language_probes.tsv")
        with path.open(encoding="utf8") as f:
            cases = [(r["language"], None if r["category"] == "neutral" else r["category"], r["text"])
                     for r in csv.DictReader(f, delimiter="\t")]
        self.assertEqual(len(cases), 32)
        for counts in assess(cases).values():
            self.assertEqual(counts["exact"], counts["examples"])

    def test_indirect_indicators_and_denial(self):
        for text, category in (
            ("신청 시 제출해야 하는 독성시험 보고서를 아직 받지 못했다.", "evidence"),
            ("품질팀은 편차 원인을 아직 찾지 못했습니다.", "investigation"),
            ("신규 분석법은 확인 시험 이외의 검증이 남아 있다.", "validation"),
            ("The manufacturer has yet to send the chromatograms requested for this filing.", "evidence"),
            ("Impurity B levels increased throughout the stability study.", "stability"),
            ("The new method validation is neither incomplete nor pending.", None),
        ):
            with self.subTest(text=text):
                result = screen(record(text))
                self.assertEqual(result["counts"], {category: 1} if category else {})
                for hit in result["signals"]:
                    self.assertEqual(hit["method"], "ml")
                    self.assertTrue(hit["cue"])
                    self.assertIn(hit["cue"], text)
                    self.assertEqual(hit["sources"][0]["excerpt"], text)

    def test_resolved_conditional_or_unrelated_objects(self):
        for text in (
            "A report has yet to be read by the team.",
            "The validation result is neither pending nor incomplete.",
            "The data were neither missing nor unavailable.",
            "The site has yet to send the invitations to dinner.",
            "시험 보고서를 받지 못하면 관리자에게 연락한다.",
            "원인 조사를 하지 못한 경우에만 적용한다.",
            "이 시험법에 대한 미완료 검증 항목은 없습니다.",
            "시험법 검증 자료가 기록으로 남아 있다.",
            "불순물 기준의 상한을 높였다.",
            "Impurity A did not increase during the stability study.",
            "If the certificate has not been received, contact the issuer.",
        ):
            with self.subTest(text=text):
                self.assertFalse(screen(record(text))["signals"])
        separate = "미완료 검증 항목은 없지만 일탈 조사는 진행 중이다."
        self.assertEqual(screen(record(separate))["counts"], {"investigation": 1})
        combined = ("Validation is neither incomplete nor pending, "
                    "but the deviation investigation is open.")
        self.assertEqual(screen(record(combined))["counts"], {"investigation": 1})

    def test_counterexamples_and_scope(self):
        for text in (
            "No release certificates were omitted from the filing.",
            "The report is missing a comma.",
            "필수 품질 보고서는 제출본에서 제외되지 않았다.",
            "보관 중 관련 물질이 상승하지 않았다.",
            "Documents will not be deferred.",
            "시험법 검증은 미완료 상태가 아니다.",
            "The certificate was not left out.",
            "The raw data were not deferred.",
            "The audit asks whether the deviation investigation remains open.",
            "No OOS investigation is open.",
            "The impurity level did not rise during storage.",
            "The deviation investigation is not ongoing.",
            "일탈 조사가 진행 중이라면 별도로 확인한다.",
            "성적서가 누락된 경우에만 요청한다.",
            "보관 중 불순물이 높아지지 않았다.",
            "배치 성적서 첨부를 연기했으나 오늘 제출을 완료했다.",
            "The supporting data were missing but have now been submitted.",
            "The report is available. If supporting data are missing, notify the sponsor.",
        ):
            with self.subTest(text=text):
                self.assertFalse(screen(record("3.2.P.8.1 Stability summary\n" + text))["signals"])

    def test_independent_second_subject_and_provenance(self):
        for text, kind, cue in (
            ("조사는 종결되었지만 성적서 제출을 연기했다.", "evidence", "연기"),
            ("배치 성적서 첨부를 미뤘으나 다른 시험법 검증을 완료했다.", "evidence", "미뤘"),
            ("An investigation is closed, but the signed batch certificate was omitted.", "evidence", "omitted"),
            ("Validation of the revised method is still incomplete.", "validation", "incomplete"),
            ("The deviation investigation is still in progress.", "investigation", "in progress"),
        ):
            with self.subTest(text=text):
                out = screen(record(text))
                match, = [x for x in out["signals"] if x["method"] == "ml"]
                self.assertEqual(match["category"], kind)
                self.assertIn(cue, match["cue"])
                src, = match["sources"]
                self.assertEqual(src["excerpt"], text[src["offset"]:src["offset"]+len(src["excerpt"])])
                self.assertIn(match["cue"], src["excerpt"])
                self.assertIn("route", match)
                self.assertIn(src["excerpt"], alert_memo(out,"en"))


if __name__ == "__main__":
    unittest.main()
