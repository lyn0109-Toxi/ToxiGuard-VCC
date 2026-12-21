"""CTA view regressions. These use synthetic plan wording and generated tables."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from clinical_document import build_clinical_documents
from cta_plan import build_cta
from cta_plan_ui import offline_report, _Plan


def section(name="a", lines=(), title="Protocol synopsis", **kwargs):
    sid=name+"-plan"
    data=[]
    for idx,text in enumerate(lines,1):
        ref={"format":"docx","table":1,"row":idx} if "\t" in text else {"format":"docx","paragraph":idx}
        data.append({"text":text, "location":f"Row {idx}", "source_ref":ref,"complete":True})
    return dict(document_id=name, id=sid, title=title, kind="content", evidence_status="body_located",
                document_name=name+".docx",line_sources=data, **kwargs)


def trial(name="a",family="protocol",limited=False):
    return dict(id=name,name=name+".docx",profile={"family":family},limited=limited)


def summary(docs,sections):
    report={"documents":docs,"sections":sections}
    previous=deepcopy(report)
    result=build_cta(report,build_clinical_documents(report))
    assert previous==report
    assert json.loads(json.dumps(result))==result
    return result["documents"]


class StudyPlanTests(unittest.TestCase):
    def setUp(self):
        self.lines=["Protocol number: SIM-1", "Sample size: 30 participants", "Design: two-period crossover",
                    "Statistical analysis: mixed model with 90% CI", "Sequence\tPlanned N\tPeriod 1\tPeriod 2",
                    "AB\t15\tA\tB","BA\t15\tB\tA"]

    def one(self,lines=None):
        return summary([trial()],[section(lines=lines if lines is not None else self.lines)])[0]

    def test_cross_over_unique_people_and_periods(self):
        doc=self.one()
        a=doc["allocation"]
        self.assertEqual((a["total"],doc["target_n"],a["difference"]),(30,30,0))
        self.assertEqual(a["planned_period_slots"],60)
        self.assertEqual(a["shares_pct"],[50,50])
        self.assertTrue(a["two_way_switch"])
        self.assertEqual(doc["planned_ci_pct"],90)
        self.assertIn("data:image/svg+xml;base64",offline_report(doc))
        self.assertEqual(doc["tables"]["allocation"]["rows"][1]["source"]["ref"]["row"],7)

    def test_parallel_does_not_become_crossover(self):
        doc=self.one(["대상자 수: 총 45명 예정","시험 설계: 평행군","시험군\t계획 인원","A\t30명","B\t15명"])
        self.assertEqual(doc["target_n"],45)
        self.assertEqual(doc["allocation"]["ratio"],[2,1])
        self.assertAlmostEqual(doc["allocation"]["shares_pct"][0],200/3)
        self.assertIsNone(doc["allocation"]["planned_period_slots"])
        self.assertNotIn("data:image/svg+xml;base64",offline_report(doc))

    def test_explicit_mismatch(self):
        doc=self.one(self.lines[:-1]+["BA\t13\tB\tA"])
        self.assertEqual(doc["allocation"]["difference"],-2)
        self.assertIn("계획 인원 불일치",offline_report(doc))
        self.assertIsNone(doc["allocation"]["planned_period_slots"])

    def test_per_arm_denominator_or_ambiguous_target_not_extrapolated(self):
        for val in ["30–35","0","30 per arm","20 enrolled","approximately 60","planned 20, actual 12","12.5"]:
            self.assertIsNone(self.one(["Sample size: "+val])["target_n"])
        self.assertIsNone(self.one(["Sample size: 33"]+self.lines)["target_n"])
        self.assertIsNone(self.one(["Sample size: 60","Arms: 2:1"])["allocation"])

    def test_do_not_assign_actual_counts_or_prior_results(self):
        doc=self.one(["Arm\tActual N","A\t12","B\t12","Statistical analysis: observed 90% CI [0.83, 1.20]"])
        self.assertIsNone(doc["allocation"])
        self.assertIsNone(doc["planned_ci_pct"])
        for title in ["Study results","Prior studies","Table of Contents"]:
            doc=summary([trial()],[section(lines=self.lines,title=title)])[0]
            self.assertFalse(doc["tables"])
            self.assertIsNone(doc["target_n"])

    def test_mixed_study_rows_hold_only_allocation_and_keep_source(self):
        for label in ("Previous study", "Historical control", "이전 시험", "과거 연구", "Prior trial"):
            with self.subTest(label=label):
                d = self.one(self.lines[:2] + ["Arm\tPlanned N", label+"\t20", "Current study\t30"])
                self.assertEqual(d["target_n"], 30)
                self.assertIsNone(d["allocation"])
                self.assertIn("allocation", d["withheld"])
                self.assertNotIn("allocation", d["tables"])
                self.assertEqual(d["mixed_allocation"][0]["source"]["ref"]["row"], 4)
                self.assertIn(label, offline_report(d, "en"))
                self.assertIn("계획 인원", offline_report(d, "ko"))

    def test_excludes_amendment_template_ib_and_ctd(self):
        for fam in ["ctd","ib","amendment","quality_document","template"]:
            self.assertFalse(summary([trial(family=fam)],[section(lines=self.lines)]))

    def test_protocols_and_versions_stay_separate(self):
        a,b=summary([trial(),trial("b")],[section(lines=self.lines),section("b",["Sample size: 800"])])
        self.assertEqual((a["target_n"],b["target_n"]),(30,800))
        self.assertFalse(b["tables"])
        doc=self.one(["Protocol number: OTHER"]+self.lines)
        self.assertTrue(doc["multiple_versions"])
        self.assertFalse(doc["tables"])
        self.assertIsNone(doc["target_n"])

    def test_bad_cells_duplicate_total_and_multiple_tables(self):
        for row in ["AB\t12\tA\tB","BA\t0\tA\tB","BA\t<12\tA\tB","Total\t30\tA\tB",
                    "BA\t\tB\tA","BA\t15\tB"]:
            self.assertIsNone(self.one(self.lines[:-1]+[row])["allocation"])
        self.assertIsNone(self.one(self.lines+self.lines)["allocation"])
        self.assertFalse(summary([trial(limited=True)],[section(lines=self.lines)])[0]["tables"])

    def test_ocr_and_incomplete_rows(self):
        for issue in [{"ocr":True},{"grid_cells":[{"span":2}]},{"row":9}]:
            s=section(lines=self.lines)
            s["line_sources"][-1]["source_ref"].update(issue)
            self.assertIsNone(summary([trial()],[s])[0]["allocation"])
        s=section(lines=self.lines)
        s["line_sources"][1]["source_ref"]["ocr"]=True
        s["line_sources"][-2]["complete"]=False
        doc=summary([trial()],[s])[0]
        self.assertIsNone(doc["target_n"])
        self.assertIsNone(doc["allocation"])
        self.assertIn("수치 요약 보류",offline_report(doc))

    def test_no_cross_table_or_section_inference(self):
        s=section(lines=self.lines)
        for item in s["line_sources"][-2:]:
            item["source_ref"]["table"]=2
        self.assertIsNone(summary([trial()],[s])[0]["allocation"])
        self.assertIsNone(summary([trial()],[section(lines=self.lines[:-2]),section(lines=self.lines[-2:])])[0]["allocation"])

    def test_visits_endpoints_safeguards_and_review_prompts(self):
        doc=self.one(["시험 목적: 비교 예정","통계 분석: 기하평균비와 90% 신뢰구간",
                      "일차 평가변수: AUC","동의서: 설명 후 동의","중단 기준: 동의 철회",
                      "예정 방문\t확인 내용\t연결 기록","선별\t동의\tV1","종료\t확인\tV2",
                      "예정 분석표\t요약 방법\t현재 상태","지표\t중앙값\t관찰 전"])
        self.assertEqual(len(doc["tables"]["visits"]["rows"]),2)
        self.assertEqual(doc["planned_ci_pct"],90)
        self.assertIn("관찰 전",_Plan(doc,"ko").analysis())
        self.assertIn("동의 철회",_Plan(doc,"ko").safety())
        self.assertIn("결측 자료",_Plan(doc,"ko").evidence())
        self.assertNotIn("휴약기",_Plan(doc,"ko").evidence())

    def test_no_invented_or_pooled_confidence_level(self):
        self.assertIsNone(self.one(["Statistical analysis: 80% power, alpha 0.05"])["planned_ci_pct"])
        self.assertIsNone(self.one(["Statistical analysis: planned 90% CI and 95% CI"])["planned_ci_pct"])
        self.assertIsNone(self.one(["Statistical analysis: 90% CI [0.84, 1.1]"])["planned_ci_pct"])

    def test_script_free_korean_and_english_exports(self):
        attack="<script>alert(1)</script>"
        doc=self.one(["Study title: "+attack]+self.lines)
        doc["name"]=attack
        for lang,marker in (("ko","참여자 보호"),("en","Participant protection")):
            html=offline_report(doc,lang)
            self.assertIn(marker,html)
            self.assertNotIn("<script",html)
            self.assertIn("&lt;script&gt;",html)
            self.assertEqual(html.count("<section id="),5)
            self.assertIn("default-src 'none'",html)


if __name__=="__main__":
    unittest.main(verbosity=2)
