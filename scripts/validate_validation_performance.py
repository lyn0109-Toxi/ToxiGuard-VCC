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
from validation_excel_import import build_validation_review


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


def vertical_fixture():
    """Synthetic column tables, separate from the user's source workbooks."""
    rows = [[cell(None, f'{chr(65+c)}{r+1}') for c in range(9)] for r in range(72)]
    book = {"filename":"public-column-validation.xlsx", "sha256":"public-column-synthetic", "sheets":[{"name":"Synthetic analyte", "rows":rows, "max_row":72, "max_column":9}]}
    for r,label,value,fmt in [(2,"직선성 R² 하한",.9,"General"),(3,"회수율 하한",.8,"0.0%"),(4,"회수율 상한",1.2,"0.0%"),(5,"정밀성 RSD 상한",.05,"0.0%"),(6,"완건성 상대차 최대",.05,"0.0%")]:
        setcell(book,r,2,label);setcell(book,r,3,value,number_format=fmt)
    for c,v in enumerate(["표준 농도 단계","농도 (ng/mL)","응답 (counts)"],2):setcell(book,11,c,v)
    for r,x in [(12,1),(13,2),(14,3)]:
        setcell(book,r,2,f'L{r-11}');setcell(book,r,3,x);setcell(book,r,4,4*x+1)
    setcell(book,15,2,"R²");setcell(book,15,3,"=RSQ(D12:D14,C12:C14)",cached=.123)
    setcell(book,19,2,"03  Accuracy")
    for c,v in enumerate(["첨가 수준 / 조제","첨가 (ng/mL)","원검액 (ng/mL)","첨가 검액 (ng/mL)","회수율"],2):setcell(book,20,c,v)
    for r,v in [(21,10.8),(22,11.2)]:
        for c,val in enumerate([f'Low / {r}',10,1,v,"=(E21-D21)/C21"],2):setcell(book,r,c,val,cached=.999 if c==6 else None)
    setcell(book,23,2,"정확성 종합")
    setcell(book,24,2,"04  Precision")
    for c,v in enumerate(["독립 조제","일자 1 / 담당 A","일자 2 / 담당 B","단위"],2):setcell(book,25,c,v)
    for r,a,b in [(26,9.9,10.1),(27,10,10),(28,10.1,9.9)]:
        for c,v in enumerate([f'P{r}',a,b,"ng/mL"],2):setcell(book,r,c,v)
    setcell(book,29,2,"반복 RSD (A / B)");setcell(book,29,3,"=0",cached=0)
    setcell(book,34,2,"05  Sensitivity")
    for c,v in enumerate(["독립 조제","LOD에서 S/N","LOQ에서 S/N","LOQ 역산 (ng/mL)","LOQ 회수율"],2):setcell(book,35,c,v)
    for r,l,q,v in [(36,8,17,.495),(37,7.5,16,.5),(38,8.5,18,.505)]:
        for c,value in enumerate([f'Q{r}',l,q,v,"=E36/C40"],2):setcell(book,r,c,value,cached=99 if c==6 else None)
    setcell(book,40,2,"실측 LOQ 시험 농도 (ng/mL)");setcell(book,40,3,.5)
    setcell(book,41,2,"실측 LOD 시험 농도 (ng/mL)");setcell(book,41,3,.1)
    setcell(book,42,2,"LOD 확인 (예시 S/N ≥ 7)")
    setcell(book,43,2,"LOQ 확인 (S/N ≥ 15, 회수율·정밀성)")
    setcell(book,49,2,"06  Robustness")
    for c,v in [(2,"조건"),(3,"정량값 (ng/mL)"),(6,"기준 대비 절대편차")]:setcell(book,50,c,v)
    for r,name,v in [(51,"기준 조건",100),(52,"Changed A",103),(53,"Changed B",98)]:setcell(book,r,2,name);setcell(book,r,3,v)
    setcell(book,55,2,"07  Samples")
    return book


class PerformanceTests(unittest.TestCase):
    def test_vertical_tables_are_source_linked_and_analytes_separate(self):
        book=vertical_fixture();other=deepcopy(book["sheets"][0]);other["name"]="Another synthetic analyte";book["sheets"].append(other)
        review=build_validation_review(book)
        self.assertEqual(review["series_count"],2)
        for sheet in review["sheets"]:
            self.assertAlmostEqual(sheet["series"][0]["regression"]["slope"],4)
            self.assertEqual(sheet["series"][0]["checks"][0]["status"],"within")
            self.assertFalse(sheet["series"][0]["source_metrics"][0]["independent_calculation_matches_snapshot"])
            self.assertTrue(all(g["analyte"]==sheet["name"] for panel in sheet["panels"].values() for g in panel["groups"]))
            self.assertEqual([g["metrics"]["n"] for g in sheet["panels"]["precision"]["groups"]],[3,3,6])

    def test_vertical_percentage_limits_are_display_values_not_raw_fractions(self):
        group=get(vertical_fixture(),"accuracy")["groups"][0]
        checks=[c for c in group["checks"] if c["metric"]=="recovery"]
        self.assertEqual((checks[0]["lower"],checks[0]["upper"],checks[0]["unit"]),(80,120,"%"))
        self.assertEqual([c["status"] for c in checks],["within","within"])
        self.assertEqual(group["source_values"][0]["value"],.999)

    def test_explicit_sn_thresholds_are_read_from_source_labels(self):
        book=vertical_fixture()
        lod=get(book,"lod")["groups"][0]
        self.assertEqual(lod["metrics"]["min_signal_to_noise"],7.5)
        self.assertEqual(lod["checks"][0]["lower"],7)
        setcell(book,37,3,6.9)
        self.assertEqual(get(book,"lod")["groups"][0]["checks"][0]["status"],"outside")
        self.assertEqual(get(book,"loq")["groups"][0]["checks"][0]["lower"],15)

    def test_vertical_interior_missing_values_do_not_truncate_later_preparations(self):
        book=vertical_fixture();setcell(book,27,2,None)
        group=get(book,"precision")["groups"][0]
        self.assertEqual(len(group["points"]),3);self.assertEqual(group["metrics"]["n"],2)
        self.assertEqual(group["checks"][0]["status"],"held")
        self.assertEqual(group["points"][-1]["sources"][1]["coordinate"],"C28")
        for c in (3,4,5):setcell(book,37,c,None)
        self.assertEqual(len(get(book,"loq")["groups"][1]["points"]),3)
        self.assertEqual(get(book,"loq")["groups"][0]["checks"][0]["status"],"held")

    def test_vertical_regression_missing_level_or_response_is_held(self):
        for col in (2,3,4):
            book=vertical_fixture();setcell(book,13,col,None)
            series=build_validation_review(book)["sheets"][0]["series"][0]
            self.assertEqual(len(series["points"]),3)
            self.assertEqual(series["checks"][0]["status"],"held")

    def test_source_formula_limit_does_not_become_acceptance(self):
        book=vertical_fixture();setcell(book,3,3,"=.8",cached=.8,number_format="0.0%")
        self.assertEqual(get(book,"accuracy")["groups"][0]["checks"][0]["status"],"held")

    def test_relative_robustness_retains_percent_basis(self):
        group=get(vertical_fixture(),"robustness")["groups"][0]
        self.assertAlmostEqual(group["metrics"]["max_abs_delta"],3)
        self.assertEqual(group["unit"],"%")
        self.assertEqual(group["checks"][0]["upper"],5)
        self.assertEqual(group["checks"][0]["status"],"within")

    def test_planned_empty_slots_separate_from_partial_inputs_and_n_check(self):
        book=fixture();setcell(book,8,2,"Low");setcell(book,8,7,"=0")
        setcell(book,39,2,"농도별 독립 조제 수");setcell(book,39,3,4)
        group=get(book,"accuracy")["groups"][0]
        self.assertTrue(group["points"][-1]["planned_unused"])
        self.assertEqual(group["holds"],[])
        self.assertEqual(group["checks"][0]["status"],"outside")
        setcell(book,8,3,"PARTIAL")
        group=get(book,"accuracy")["groups"][0]
        self.assertTrue(group["holds"])

    def test_scope_includes_unrecognized_sources_and_unreviewed_sections(self):
        book=vertical_fixture();setcell(book,65,2,"08  가상 완제 시료: 노출 비교")
        book["sheets"].append({"name":"Notes", "rows":[[cell("Source notes","A1")]],"max_row":1,"max_column":1})
        review=build_validation_review(book)
        self.assertEqual([s["recognized"] for s in review["source_sheets"]],[True,False])
        self.assertEqual(len(review["sheets"][0]["unreviewed_sections"]),1)

    def test_loq_specific_limits_are_not_accuracy_limits(self):
        book=fixture()
        for row,label,value in [(36,"LOQ 회수 하한 (%)",99),(37,"LOQ 회수 상한 (%)",101),(38,"LOQ 최대 RSD (%)",1),(39,"LOQ 최소 조제 수",4)]:
            setcell(book,row,2,label);setcell(book,row,3,value)
        group=get(book,"loq")["groups"][2]
        checks=group["checks"]
        self.assertEqual([check["status"] for check in checks if check["metric"]=="recovery"],["outside","within","outside"])
        self.assertEqual(next(check for check in checks if check["metric"]=="n")["status"],"outside")
        self.assertEqual(next(check for check in checks if check["metric"]=="rsd")["status"],"outside")

    def test_source_loq_requirement_adds_numeric_comparison(self):
        group=get(fixture(),"loq")["groups"][1]
        self.assertEqual(group["checks"][0]["metric"],"loq")
        self.assertEqual(group["checks"][0]["status"],"outside")
        self.assertEqual(group["checks"][0]["upper"],.3)

    def test_extreme_new_calculations_remain_json_finite(self):
        import json
        book=vertical_fixture();setcell(book,3,3,1e308,number_format="0.0%")
        setcell(book,40,3,1e-300);setcell(book,36,5,1e308)
        setcell(book,51,3,1e-300);setcell(book,52,3,1e308)
        review=build_validation_review(book)
        json.dumps(review,allow_nan=False)
        self.assertEqual(review["sheets"][0]["panels"]["accuracy"]["groups"][0]["checks"][0]["status"],"held")

    def test_saved_formula_mismatch_is_separate_from_observation(self):
        group=get(fixture(),"accuracy")["groups"][0]
        self.assertFalse(group["source_values"][0]["independent_calculation_matches_snapshot"])
        self.assertEqual(group["source_values"][0]["value"],999)
        self.assertAlmostEqual(group["source_values"][0]["independent_value"],98)

    def test_vertical_regression_resource_guards_discard_partial_results(self):
        book=vertical_fixture();other=deepcopy(book["sheets"][0]);other["name"]="Other";book["sheets"].append(other)
        for key,limit in [("MAX_REVIEW_SERIES",1),("MAX_REVIEW_POINT_SLOTS",4)]:
            with patch("validation_excel_import."+key,limit):
                review=build_validation_review(book)
            self.assertEqual(review["sheets"],[])
            self.assertEqual(review["coverage_status"],"resource_limit_exceeded")

    def test_quoted_percent_literal_is_not_fraction_format(self):
        book=vertical_fixture();setcell(book,3,3,80,number_format='0.0"%"')
        check=get(book,"accuracy")["groups"][0]["checks"][0]
        self.assertEqual(check["lower"],80)
        self.assertEqual(check["status"],"within")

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
