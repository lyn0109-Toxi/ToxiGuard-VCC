"""Synthetic product-result checks, independent of private workbook contents."""
from copy import deepcopy
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from validation_coa_samples import build_sample_coa


def letter(col):
    out=""
    while col:
        col,r=divmod(col-1,26); out=chr(65+r)+out
    return out


def sheet(name="Public test"):
    return {"name":name,"rows":[[{"coordinate":letter(c+1)+str(r+1),"kind":"blank","raw":None,"number_format":"General","formula":None,"cached":None} for c in range(16)] for r in range(80)]}


def put(s,r,c,value,*,fmt="General",cached=None):
    kind="blank" if value is None else "formula" if isinstance(value,str) and value.startswith("=") else "number" if isinstance(value,(int,float)) and not isinstance(value,bool) else "text"
    s["rows"][r-1][c-1]={"coordinate":letter(c)+str(r),"kind":kind,"raw":value,"number_format":fmt,"formula":value if kind=="formula" else None,"cached":cached}


def pair(s,r,label,value,**kwargs):
    put(s,r,2,label);put(s,r,3,value,**kwargs)


def book(s):
    return {"filename":"public-product-results.xlsx","sha256":"public-sha","sheets":[s]}


def assay():
    s=sheet("Public assay")
    pair(s,1,"제품 / 함량 / 배치","Public product / no inferred batch")
    pair(s,2,"회수율 하한 (%)",97);pair(s,3,"회수율 상한 (%)",103)
    for r,label,value in [(5,"표준품 ID / CoA","PUBLIC-COA"),(6,"CoA 기준","as-is"),(7,"실측 표준품 칭량 (mg)",40),(8,"CoA 역가 (%)",98),(9,"수분 (%)",None),(10,"1차 정용 (mL)",50),(11,"누적 희석 배수 (≥1)",5),(12,"최종 유효 표준농도 (µg/mL)","=not-executed")]:
        pair(s,r,label,value,cached=999 if r==12 else None)
    for c,label in [(2,"검액 ID"),(3,"표준 응답"),(4,"검액 응답"),(5,"표시량 검액농도 (µg/mL)"),(6,"검액농도 (µg/mL)"),(7,"표시량 대비 (%)"),(8,"조제·희석 근거")]:put(s,14,c,label)
    for r,sid,response in [(15,"PUBLIC-A",2100),(16,"PUBLIC-B",2000)]:
        for c,value in [(2,sid),(3,2000),(4,response),(5,160),(6,"=untrusted"),(7,"=untrusted"),(8,"PUBLIC-PREP")]:put(s,r,c,value,cached=777 if c in {6,7} else None)
    return book(s)


def impurity():
    s=sheet("Public impurity")
    for r,label,value in [(1,"제품 / 함량 / 배치","Public context"),(2,"농도 단위 (공통표)","µg/mL"),(5,"농도 산출 경로","주성분 환산"),(6,"계수 표기 방식","RRF(유연/주성분)"),(7,"승인 계수",.5),(8,"계수 근거 ID","PUBLIC-FACTOR"),(9,"최종 주성분 농도",2000),(10,"보고기준 (%), 선택",.05),(11,"개별 제품 규격 (%), 선택",.12),(14,"실험 확인 LOD",.05),(15,"실험 확인 LOQ",.1),(16,"보고기준 (농도)",1),(17,"LOQ 회수 하한 (%)",95),(18,"LOQ 회수 상한 (%)",105),(19,"LOQ 최대 RSD (%)",5),(20,"LOQ 최소 조제 수",3),(21,"검증 하한",.1),(22,"검증 상한",5)]:pair(s,r,label,value)
    put(s,14,4,"PUBLIC-DL");put(s,15,4,"PUBLIC-QL")
    for c,label in [(2,"조제 ID"),(3,"LOQ 실측 농도"),(4,"회수율 (%)"),(5,"검토 근거 / 기록 ID")]:put(s,25,c,label)
    for r,value in [(26,.099),(27,.1),(28,.101)]:
        put(s,r,2,"PUBLIC-QL-"+str(r));put(s,r,3,value);put(s,r,4,"=not-executed",cached=500);put(s,r,5,"PUBLIC-EVIDENCE-"+str(r))
    for c,label in [(2,"시료 ID"),(3,"검량 환산 농도"),(4,"유연 농도"),(5,"주성분 대비 (%)"),(6,"정량 구분"),(7,"규격 대조"),(8,"원자료 ID")]:put(s,34,c,label)
    for r,sid,value in [(35,"PUBLIC-I1",.8),(36,"PUBLIC-I2",.04),(37,"PUBLIC-I3",2.2)]:
        put(s,r,2,sid);put(s,r,3,value);put(s,r,8,"PUBLIC-RAW-"+str(r))
        for c in (4,5,6,7):put(s,r,c,"=not-executed",cached=0)
    return book(s)


def dissolution(mode="용출률(%) 직접"):
    s=sheet("Public medium")
    for r,label,value in [(1,"제품 / 함량 / 배치","Public product"),(2,"프로파일 입력 방식",mode),(3,"채취 조건","미보충" if mode!="용출률(%) 직접" else None),(4,"초기 매질 (mL)",100),(5,"고정 채취량 (mL)",10),(6,"표시량 (mg/단위)",10),(7,"계획 용기 수 (2–12)",3),(8,"매질 / 시험조건 기록 ID","PUBLIC-MEDIUM")]:pair(s,r,label,value)
    put(s,10,2,"시간 (분)")
    for c in range(3,15):put(s,10,c,"용기 "+str(c-2))
    put(s,10,15,"RSD 한도 (%)");put(s,10,16,"입력 검사")
    for r,t,values in [(11,5,[10,20,30]),(12,10,[20,30,40])]:
        put(s,r,2,t);put(s,r,15,60);put(s,r,16,"=not-executed",cached="Approved")
        for c,v in enumerate(values,3):put(s,r,c,v/10 if mode!="용출률(%) 직접" else v)
    return book(s)


def items(b):
    return build_sample_coa(b)["items"]


class ProductResultTests(unittest.TestCase):
    def test_assay_uses_source_potency_and_response_not_formula_cache(self):
        row=items(assay())[0]
        self.assertAlmostEqual(row["calculation"]["standard_concentration"],156.8)
        self.assertAlmostEqual(row["result"],102.9)
        self.assertEqual(row["status"],"held")
        self.assertEqual(row["source_snapshots"][0]["independent_calculation_matches_snapshot"],False)

    def test_recovery_limits_never_become_assay_product_limits(self):
        row=items(assay())[0]
        self.assertEqual(row["criterion"],{})
        self.assertIn("product_assay_specification_missing",row["limitations"])

    def test_explicit_assay_product_limit_is_numerically_compared(self):
        b=assay();s=b["sheets"][0]
        pair(s,18,"제품 함량 하한 (%)",95);pair(s,19,"제품 함량 상한 (%)",102)
        row=items(b)[0]
        self.assertEqual(row["status"],"outside")
        self.assertEqual(row["release_status"],"unconfirmed")

    def test_assay_potency_percent_format_preserves_fraction_meaning(self):
        b=assay();put(b["sheets"][0],8,3,.98,fmt="0.00%")
        self.assertAlmostEqual(items(b)[0]["result"],102.9)

    def test_dry_basis_water_correction_is_explicit(self):
        b=assay();s=b["sheets"][0]
        put(s,6,3,"건조/무수 기준-미건조");put(s,9,3,10)
        self.assertAlmostEqual(items(b)[0]["result"],102.9*.9)
        put(s,9,3,None)
        self.assertIsNone(items(b)[0]["result"])

    def test_as_is_does_not_silently_apply_supplied_water(self):
        b=assay();put(b["sheets"][0],9,3,5)
        self.assertIsNone(items(b)[0]["result"])

    def test_missing_sample_identity_does_not_truncate_later_samples(self):
        b=assay();put(b["sheets"][0],15,2,None)
        rows=items(b)
        self.assertEqual(len(rows),2)
        self.assertIsNone(rows[0]["result"])
        self.assertIsNotNone(rows[1]["result"])

    def test_duplicate_sample_ids_hold_both_records(self):
        b=assay();put(b["sheets"][0],16,2,"PUBLIC-A")
        self.assertTrue(all(row["result"] is None for row in items(b)))

    def test_assay_formula_input_never_uses_cache(self):
        b=assay();put(b["sheets"][0],15,4,"=2000",cached=2000)
        self.assertIsNone(items(b)[0]["result"])

    def test_ambiguous_standard_basis_is_held(self):
        b=assay();put(b["sheets"][0],6,3,"Unknown basis")
        self.assertIsNone(items(b)[0]["result"])

    def test_rrf_and_cf_inverse_conventions_produce_same_reportable_result(self):
        b=impurity();a=items(b)
        put(b["sheets"][0],6,3,"CF(주성분/유연)");put(b["sheets"][0],7,3,2)
        c=items(b)
        self.assertAlmostEqual(a[0]["result"],.08)
        self.assertEqual([i["result"] for i in a],[i["result"] for i in c])
        self.assertEqual(a[2]["status"],"outside")

    def test_below_loq_remains_censored_instead_of_zero(self):
        row=items(impurity())[1]
        self.assertIsNone(row["result"])
        self.assertEqual(row["result_text"],"<LOQ")
        self.assertEqual(row["status"],"held")

    def test_reporting_range_blocks_a_numerical_product_comparison(self):
        b=impurity();put(b["sheets"][0],22,3,4)
        row=items(b)[2]
        self.assertIsNone(row["result"])
        self.assertAlmostEqual(row["calculation"]["candidate_value"],.22)
        self.assertIn("outside_reporting_range",row["limitations"])

    def test_individual_standard_path_ignores_unneeded_rrf_fields(self):
        b=impurity();s=b["sheets"][0]
        put(s,5,3,"개별표준 검량");put(s,6,3,None);put(s,7,3,None);put(s,8,3,None)
        self.assertAlmostEqual(items(b)[0]["result"],.04)

    def test_loq_above_reporting_level_holds_every_candidate(self):
        b=impurity();s=b["sheets"][0]
        put(s,16,3,.05);put(s,10,3,.0025)
        rows=items(b)
        self.assertTrue(all(row["result"] is None for row in rows))
        self.assertIn("confirmed_loq_above_reporting_concentration",rows[0]["limitations"])

    def test_loq_recovery_and_precision_are_recomputed_from_observations(self):
        b=impurity();put(b["sheets"][0],26,3,.2)
        row=items(b)[0]
        self.assertIsNone(row["result"])
        self.assertIn("loq_confirmation_recovery_outside_limits",row["limitations"])

    def test_unconfirmed_limit_identifier_blocks_reportable_results(self):
        b=impurity();put(b["sheets"][0],15,4,None)
        row=items(b)[0]
        self.assertIsNone(row["result"])
        self.assertIn("confirmed_limit_evidence_identifier_missing",row["limitations"])

    def test_reporting_threshold_is_not_product_specification(self):
        b=impurity();put(b["sheets"][0],11,3,None)
        row=items(b)[0]
        self.assertIsNone(row["result"])
        self.assertEqual(row["criterion"],{})

    def test_nonfinite_inverse_factor_does_not_create_reportable_zero(self):
        b=impurity();s=b["sheets"][0]
        put(s,6,3,"CF(주성분/유연)");put(s,7,3,5e-324)
        row=items(b)[0]
        self.assertIsNone(row["result"])
        self.assertIsNone(row["calculation"]["applied_rrf"])

    def test_dissolution_rsd_is_diagnostic_not_release_acceptance(self):
        row=items(dissolution())[0]
        self.assertEqual(row["result"],20)
        self.assertAlmostEqual(row["calculation"]["rsd"],50)
        self.assertEqual(row["diagnostics"][0]["status"],"within")
        self.assertEqual(row["status"],"held")
        self.assertEqual(row["criterion"],{})

    def test_dissolution_variability_exceedance_is_preserved(self):
        b=dissolution();put(b["sheets"][0],11,15,40)
        row=items(b)[0]
        self.assertEqual(row["diagnostics"][0]["status"],"outside")
        self.assertEqual(row["status"],"held")

    def test_direct_percent_recovers_after_a_missing_vessel_timepoint(self):
        b=dissolution();put(b["sheets"][0],11,5,None)
        rows=items(b)
        self.assertIsNone(rows[0]["result"])
        self.assertEqual(rows[1]["result"],30)

    def test_fixed_sampling_correction_distinguishes_replaced_and_unreplaced(self):
        b=dissolution("농도(µg/mL)");rows=items(b)
        self.assertAlmostEqual(rows[0]["result"],2)
        self.assertAlmostEqual(rows[1]["result"],2.9)
        put(b["sheets"][0],3,3,"보충")
        self.assertAlmostEqual(items(b)[1]["result"],3.2)

    def test_concentration_accumulation_is_held_after_prior_missing_vessel(self):
        b=dissolution("농도(µg/mL)");put(b["sheets"][0],11,5,None)
        rows=items(b)
        self.assertIsNone(rows[0]["result"])
        self.assertIsNone(rows[1]["result"])
        self.assertIn("previous_concentration_timepoint_incomplete",rows[1]["limitations"])

    def test_previous_concentration_inputs_remain_in_later_source_evidence(self):
        row=items(dissolution("농도(µg/mL)"))[1]
        coords={source["coordinate"] for source in row["sources"]}
        self.assertTrue({"C11","D11","E11","C12","D12","E12"}.issubset(coords))

    def test_extra_vessel_and_out_of_order_timepoint_are_held(self):
        b=dissolution();put(b["sheets"][0],11,6,45);put(b["sheets"][0],12,2,4)
        self.assertTrue(all(row["result"] is None for row in items(b)))

    def test_unknown_batch_is_never_inferred_from_mixed_product_text(self):
        row=items(assay())[0]
        self.assertIsNone(row["batch"])
        self.assertEqual(row["product_context"],"Public product / no inferred batch")
        self.assertIn("C1",{source["coordinate"] for source in row["sources"]})

    def test_explicit_batch_metadata_remains_source_linked(self):
        b=assay();pair(b["sheets"][0],20,"배치 ID","PUBLIC-BATCH")
        row=items(b)[0]
        self.assertEqual(row["batch"],"PUBLIC-BATCH")
        self.assertIn("C20",{source["coordinate"] for source in row["sources"]})

    def test_review_never_mutates_original_cells_or_promotes_release(self):
        for b in (assay(),impurity(),dissolution()):
            before=deepcopy(b);result=build_sample_coa(b)
            self.assertEqual(b,before)
            self.assertTrue(all(row["release_status"]=="unconfirmed" for row in result["items"]))

    def test_unrelated_validation_table_produces_no_product_coa_measurement(self):
        s=sheet("Accuracy only")
        pair(s,1,"回帰 R²",.99999)
        self.assertEqual(items(book(s)),[])


if __name__=="__main__":
    unittest.main(verbosity=2)
