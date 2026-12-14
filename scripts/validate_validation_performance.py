"""Public synthetic fixtures and meaningful performance-model checks."""
from __future__ import annotations

from copy import deepcopy
import math
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from validation_performance import build_performance_review


def cell(value, coordinate, kind=None, number_format="General", cached=None):
    if kind is None:
        kind = "blank" if value is None else "number" if isinstance(value, (float, int)) and not isinstance(value, bool) else "formula" if isinstance(value, str) and value.startswith("=") else "text"
    return {"coordinate": coordinate, "kind": kind, "raw": value, "number_format": number_format,
            "formula": value if kind == "formula" else None, "cached": cached,
            "cache_status": "cache_snapshot_unverified" if kind == "formula" else ""}


def fixture():
    """A public, non-confidential typed workbook with every characteristic."""
    rows = [[cell(None, f'{chr(65+c)}{r+1}') for c in range(9)] for r in range(42)]
    def put(row, col, value, **kwargs):
        rows[row-1][col-1] = cell(value, f'{chr(64+col)}{row}', **kwargs)
    put(1, 2, "농도 단위 (공통표)"); put(1, 3, "µg/mL")
    put(2, 2, "분석대상"); put(2, 3, "Public analyte")
    for col, value in enumerate(["농도 그룹", "독립 조제 ID", "첨가량", "기저량", "측정 총량", "회수율 (%)"], 2): put(4, col, value)
    for row, identifier, measured in [(5,"A1",9.8),(6,"A2",10),(7,"A3",10.2)]:
        for col, value in enumerate(["Low", identifier, 10, 0, measured, "=100*(F5-E5)/D5"], 2): put(row, col, value, cached=999 if col == 7 else None)
    for col, value in enumerate(["반복 조제 ID", "반복 정량값", "사용값", "중간 조제 ID", "중간 정량값", "사용값", "시험자·일자·장비 ID"], 2): put(10, col, value)
    for row, result in [(11,9),(12,10),(13,11)]:
        for col, value in [(2,f'R{row}'),(3,result),(4,"=C11"),(5,f'I{row}'),(6,result+1),(7,"=F11"),(8,"Analyst A" if row < 13 else "Analyst B")]: put(row,col,value,cached=999 if col in {4,7} else None)
    for col, value in enumerate(["변경 조건", "기준 결과", "변경 결과", "절대 차이", "허용 차이", "차이 확인", "단위 / 원자료 ID"],2): put(16,col,value)
    for row, result in [(17,100.4),(18,99.6)]:
        for col, value in [(2,f'Condition {row}'),(3,100),(4,result),(5,"=ABS(D17-C17)"),(6,1),(7,"=TRUE"),(8,f'%p / PUBLIC-{row}')]: put(row,col,value,cached=999 if col in {5,7} else None)
    for row, label, value in [(21,"σ (응답 단위)",3),(22,"σ 근거 / 출처","Public low-level response SD"),(23,"한계 평가 기울기 S",100),(24,"LOD 추정","=3.3*C21/C23"),(25,"LOQ 추정","=10*C21/C23"),(26,"실험 확인 LOD",.11),(27,"실험 확인 LOQ",.35),(28,"보고기준 (농도)",.3)]:
        put(row,2,label); put(row,3,value,cached=777 if row in {24,25} else None)
    put(22,5,"실제 σ와 기울기는 같은 응답·농도 단위와 경로로 산출.")
    put(24,5,"3.3 × σ / S"); put(25,5,"10 × σ / S")
    put(26,4,"PUBLIC-DL"); put(27,4,"PUBLIC-QL")
    for col, value in enumerate(["조제 ID","LOQ 실측 농도","회수율 (%)","검토 근거 / 기록 ID"],2): put(31,col,value)
    for row, value in [(32,.343),(33,.35),(34,.357)]:
        put(row,2,f'Q{row}'); put(row,3,value); put(row,4,"=C32/C27*100",cached=888); put(row,5,f'PUBLIC-{row}')
    return {"filename":"public-validation.xlsx", "sha256":"public-synthetic-sha256", "sheets":[{"name":"Public impurity", "rows":rows}]}


def get(book, kind):
    return build_performance_review(book)["sheets"][0]["panels"][kind]


def setcell(book, row, col, value, **kwargs):
    book["sheets"][0]["rows"][row-1][col-1] = cell(value,f'{chr(64+col)}{row}',**kwargs)


class PerformanceTests(unittest.TestCase):
    def test_accuracy_calculated_from_literals_not_cache(self):
        group=get(fixture(),"accuracy")["groups"][0]
        self.assertEqual(group["metrics"]["n"],3); self.assertAlmostEqual(group["metrics"]["mean"],100)
        self.assertAlmostEqual(group["metrics"]["sd"],2)
        self.assertEqual(group["source_values"][0]["value"],999)
        self.assertEqual(group["source_values"][0]["role"],"formula_cache_unverified")

    def test_negative_recovery_preserved(self):
        book=fixture();setcell(book,5,5,20)
        self.assertAlmostEqual(get(book,"accuracy")["groups"][0]["points"][0]["value"],-102)

    def test_missing_baseline_is_not_zero(self):
        book=fixture();setcell(book,5,5,None)
        self.assertEqual(get(book,"accuracy")["groups"][0]["metrics"]["n"],2)

    def test_formula_measurement_cache_never_used(self):
        book=fixture();setcell(book,5,6,"=10",cached=10)
        self.assertEqual(get(book,"accuracy")["groups"][0]["metrics"]["n"],2)

    def test_infinite_and_boolean_not_observations(self):
        for value in [math.inf, math.nan, True]:
            book=fixture();setcell(book,5,6,value,kind="number")
            self.assertEqual(get(book,"accuracy")["groups"][0]["metrics"]["n"],2)

    def test_positive_addition_required(self):
        for value in [0,-1]:
            book=fixture();setcell(book,5,4,value)
            self.assertEqual(get(book,"accuracy")["groups"][0]["metrics"]["n"],2)

    def test_accuracy_levels_never_pooled(self):
        book=fixture();setcell(book,7,2,"High")
        groups=get(book,"accuracy")["groups"]
        self.assertEqual([g["metrics"]["n"] for g in groups],[2,1])
        self.assertIsNone(groups[1]["metrics"]["sd"])

    def test_duplicate_accuracy_ids_not_independent(self):
        book=fixture();setcell(book,6,3,"A1")
        self.assertEqual(get(book,"accuracy")["groups"][0]["metrics"]["n"],1)

    def test_precision_sample_sd(self):
        groups=get(fixture(),"precision")["groups"]
        self.assertEqual(len(groups),2)
        self.assertEqual(groups[0]["metrics"]["n"],3)
        self.assertAlmostEqual(groups[0]["metrics"]["sd"],1)
        self.assertAlmostEqual(groups[0]["metrics"]["rsd"],10)
        self.assertEqual(groups[1]["points"][2]["condition"],"Analyst B")

    def test_long_table_retains_all_observations_and_separates_next_block(self):
        rows = [[cell(None,f'{chr(65+c)}{r+1}') for c in range(4)] for r in range(107)]
        def put(row,col,value): rows[row-1][col-1]=cell(value,f'{chr(64+col)}{row}')
        put(1,2,"농도 단위");put(1,3,"µg/mL")
        for header in (2,103):
            put(header,2,"반복 조제 ID");put(header,3,"반복 정량값")
        for row in range(3,103):
            put(row,2,f'FIRST-{row}');put(row,3,100+row)
        for row in (104,105):
            put(row,2,f'SECOND-{row}');put(row,3,10+row)
        book={"filename":"long-public.xlsx","sha256":"public-long", "sheets":[{"name":"Long precision","rows":rows}]}
        groups=get(book,"precision")["groups"]
        self.assertEqual([g["metrics"]["n"] for g in groups],[100,2])
        self.assertAlmostEqual(groups[0]["metrics"]["mean"],152.5)
        self.assertEqual(groups[1]["points"][0]["sources"][1]["coordinate"],"C104")
        with patch("validation_performance.MAX_POINTS",101):
            held=build_performance_review(book)
        self.assertEqual(held["status"],"resource_limit_exceeded")
        self.assertEqual(held["sheets"],[])

    def test_duplicate_precision_ids_across_lanes(self):
        book=fixture();setcell(book,11,5,"R11")
        groups=get(book,"precision")["groups"]
        self.assertEqual([g["metrics"]["n"] for g in groups],[2,2])

    def test_zero_negative_mean_no_rsd(self):
        for values in [(0,0,0),(-3,-2,-1)]:
            book=fixture()
            for row,value in zip((11,12,13),values):setcell(book,row,3,value)
            metric=get(book,"precision")["groups"][0]["metrics"]
            self.assertEqual(metric["n"],3);self.assertIsNone(metric["rsd"])

    def test_robustness_absolute_and_signed_deltas(self):
        group=get(fixture(),"robustness")["groups"][0]
        self.assertAlmostEqual(group["metrics"]["max_abs_delta"],.4)
        self.assertLess(group["points"][1]["delta"],0)
        self.assertGreater(group["points"][1]["value"],0)
        self.assertEqual(group["unit"],"%p")
        self.assertIsNone(group["metrics"]["mean"])

    def test_robustness_missing_baseline_unit_held(self):
        for col in [3,8]:
            book=fixture();setcell(book,17,col,None)
            self.assertEqual(sum(g["metrics"]["n"] for g in get(book,"robustness")["groups"]),1)

    def test_instruction_footer_is_not_a_planned_condition(self):
        book=fixture();setcell(book,19,2,"기준과 변경 결과를 같은 단위로 비교합니다.")
        self.assertEqual(sum(len(g["points"]) for g in get(book,"robustness")["groups"]),2)

    def test_explicit_header_units_must_be_compatible(self):
        book=fixture();setcell(book,4,4,"첨가량 (mg/mL)");setcell(book,4,5,"기저량 (µg/mL)");setcell(book,4,6,"측정 총량 (µg/mL)")
        self.assertEqual(get(book,"accuracy")["groups"][0]["metrics"]["n"],0)

    def test_estimates_and_confirmation_are_separate(self):
        panel=get(fixture(),"lod")
        self.assertEqual([g["role"] for g in panel["groups"]],["estimated","confirmed"])
        self.assertAlmostEqual(panel["groups"][0]["metrics"]["value"],.099)
        self.assertEqual(panel["groups"][1]["metrics"]["value"],.11)

    def test_sigma_source_basis_and_derivation_required(self):
        for row,col in [(22,3),(22,5),(24,5),(23,3)]:
            book=fixture();setcell(book,row,col,None)
            self.assertEqual(get(book,"lod")["groups"][0]["metrics"]["n"],0)

    def test_formula_sigma_is_not_used(self):
        book=fixture();setcell(book,21,3,"=3",cached=3)
        self.assertEqual(get(book,"loq")["groups"][0]["metrics"]["n"],0)

    def test_loq_reporting_signal(self):
        group=get(fixture(),"loq")["groups"][1]
        self.assertEqual(group["metrics"]["reporting_level"],.3)
        self.assertEqual(group["signals"][0]["code"],"confirmed_loq_above_reporting")
        self.assertEqual(group["reporting_source"]["coordinate"],"C28")

    def test_minimum_quantitation_reference_keeps_semantics(self):
        book=fixture();setcell(book,28,2,"최저 요구 정량농도")
        group=get(book,"loq")["groups"][1]
        self.assertEqual(group["metrics"]["reference_kind"],"minimum_quantitation_concentration")
        self.assertEqual(group["metrics"]["reference_label"],"최저 요구 정량농도")
        self.assertEqual(group["signals"][0]["code"],"confirmed_loq_above_quantitation_requirement")

    def test_loq_confirmation_replicates(self):
        group=get(fixture(),"loq")["groups"][2]
        self.assertEqual(group["metrics"]["n"],3)
        self.assertAlmostEqual(group["metrics"]["mean"],.35)
        self.assertAlmostEqual(group["metrics"]["recovery_mean"],100)
        self.assertAlmostEqual(group["points"][0]["recovery_pct"],98)

    def test_explicit_not_applicable_and_conflicting_data(self):
        book=fixture();setcell(book,40,2,"LOD/LOQ 비대상")
        self.assertEqual(get(book,"lod")["status"],"held")
        for row in (24,25,26,27):setcell(book,row,3,None)
        self.assertEqual(get(book,"lod")["status"],"not_applicable")

    def test_no_measurements_from_blank_template(self):
        book=fixture()
        for row in book["sheets"][0]["rows"]:
            for c in row:
                if c["kind"]=="number":c.update(raw=None,kind="blank")
                if c["kind"]=="formula":c["cached"]=None
        review=build_performance_review(book)
        self.assertFalse(any(p["usable"] for s in review["sheets"] for panel in s["panels"].values() for g in panel["groups"] for p in g["points"]))

    def test_unit_conflict_holds_not_last_wins(self):
        book=fixture();setcell(book,40,2,"농도 단위");setcell(book,40,3,"mg/mL")
        self.assertEqual(get(book,"accuracy")["status"],"held")
        self.assertEqual(get(book,"lod")["status"],"held")

    def test_analyte_conflict_holds(self):
        book=fixture();setcell(book,40,2,"분석대상");setcell(book,40,3,"Other analyte")
        self.assertEqual(get(book,"precision")["status"],"held")

    def test_duplicate_exact_header_not_silently_bound(self):
        book=fixture();setcell(book,4,8,"첨가량")
        self.assertEqual(get(book,"accuracy")["groups"],[])

    def test_duplicate_limit_blocks_not_pooled(self):
        book=fixture();setcell(book,40,2,"실험 확인 LOQ");setcell(book,40,3,99)
        self.assertEqual(get(book,"loq")["status"],"held")
        self.assertEqual(get(book,"loq")["groups"],[])

    def test_source_provenance_and_immutability(self):
        book=fixture();original=deepcopy(book)
        review=build_performance_review(book)
        self.assertEqual(book,original)
        source=review["sheets"][0]["panels"]["accuracy"]["groups"][0]["points"][0]["sources"][0]
        self.assertEqual(source["source_sha256"],book["sha256"])
        self.assertEqual(source["sheet"],"Public impurity")
        source["raw"]="changed"
        self.assertEqual(book,original)

    def test_resource_guard_discards_partial_results(self):
        book=fixture();book["sheets"]*=21
        review=build_performance_review(book)
        self.assertEqual(review["status"],"resource_limit_exceeded");self.assertEqual(review["sheets"],[])

    def test_point_and_block_guards_discard_partial_results(self):
        for name in ("MAX_POINTS","MAX_BLOCKS"):
            with patch("validation_performance."+name,1):
                review=build_performance_review(fixture())
            self.assertEqual(review["status"],"resource_limit_exceeded");self.assertEqual(review["sheets"],[])

    def test_unlabelled_sheet_not_recognized(self):
        book=fixture();book["sheets"]=[{"name":"Notes","rows":[[cell(1,"A1"),cell(2,"B1")]]}]
        self.assertEqual(build_performance_review(book)["sheets"],[])


if __name__ == "__main__":
    unittest.main(verbosity=2)
