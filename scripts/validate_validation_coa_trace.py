"""Synthetic trace-sample COA comparisons and reporting boundaries."""
from copy import deepcopy
import math
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from validation_coa_trace import build_trace_coa


def cell(value, coordinate, *, kind=None, cached=None, fmt="General"):
    if kind is None:
        kind = "blank" if value is None else "number" if isinstance(value, (int, float)) and not isinstance(value, bool) else "formula" if isinstance(value, str) and value.startswith("=") else "text"
    return {"coordinate":coordinate, "kind":kind, "raw":value, "formula":value if kind == "formula" else None,
            "cached":cached, "number_format":fmt, "cache_status":"cache_snapshot_unverified" if kind == "formula" else ""}


def put(book, row, col, value, **kwargs):
    book["sheets"][0]["rows"][row-1][col-1] = cell(value, f'{chr(64+col)}{row}', **kwargs)


def fixture(daily_unit="µg/day"):
    book = {"filename":"public-trace-samples.xlsx", "sha256":"public-synthetic-trace", "sheets":[{
        "name":"금속불순물 Public element" if daily_unit == "µg/day" else "니트로사민 Public analyte",
        "rows":[[cell(None, f'{chr(65+c)}{r+1}') for c in range(9)] for r in range(42)]}]}
    entries = [(1,"경구 PDE (µg/day)" if daily_unit == "µg/day" else "AI (ng/day)",3 if daily_unit == "µg/day" else 30),
               (2,"정제 총질량 (g/정)",.5),(3,"최대 투여량 (정/day)",2),(4,"검체 칭량량 (g)",.25),
               (5,"최종 조제부피 (mL)",40 if daily_unit == "µg/day" else 4),
               (6,"추가 희석배수 (배)",3 if daily_unit == "µg/day" else 1),
               (14,"실측 LOQ 시험 농도 (ng/mL)",.4),(15,"실측 LOD 시험 농도 (ng/mL)",.1),
               (17,"정당 API 표시량 (mg)",75)]
    for row, label, value in entries:
        put(book,row,2,label);put(book,row,3,value)
    for col,label in ((2,"표준 농도 단계"),(3,"농도 (ng/mL)"),(4,"응답")):
        put(book,20,col,label)
    for row,value in enumerate((.4,2,5,12.5),21):
        put(book,row,2,f'L{row-20}');put(book,row,3,value);put(book,row,4,value*100+7)
    for col,label in enumerate(("시료","검액 (ng/mL)","완제 (ng/g)","함량 (ng/정)",f"노출 ({daily_unit})","허용량 대비","판정"),2):
        put(book,30,col,label)
    boundary = 6.25 if daily_unit == "µg/day" else 1.875
    values = (2 if daily_unit == "µg/day" else 2.5,.05,.25,14,None,boundary)
    for row,value in enumerate(values,31):
        put(book,row,2,f'S{row-30} public case');put(book,row,3,value)
        for col in range(4,9):
            put(book,row,col,"=UNSUPPORTED_SOURCE_FORMULA()",cached=99999)
    put(book,38,2,"Source note, not another sample row")
    return book


def items(book=None):
    return build_trace_coa(book or fixture())["items"]


class TraceCOATests(unittest.TestCase):
    def test_product_and_daily_exposure_recalculate_from_literals(self):
        result=items()[0]
        self.assertEqual(result["result"],960)
        self.assertEqual(result["unit"],"ng/g")
        self.assertEqual(result["calculation"]["daily_exposure"],.96)
        self.assertEqual(result["calculation"]["daily_unit"],"µg/day")
        self.assertEqual(result["criterion"]["upper"],3000)
        self.assertEqual(result["criterion"]["origin"],"derived_exposure_limit")
        self.assertEqual(result["status"],"within")
        self.assertEqual(result["release_status"],"unconfirmed")
        self.assertEqual(result["coa_status"],"draft")

    def test_nanogram_daily_limit_is_kept_separate(self):
        record=items(fixture("ng/day"))[0]
        self.assertEqual(record["category"],"nitrosamines")
        self.assertEqual(record["result"],40)
        self.assertEqual(record["calculation"]["daily_exposure"],40)
        self.assertEqual(record["calculation"]["daily_unit"],"ng/day")
        self.assertEqual(record["criterion"]["upper"],30)
        self.assertEqual(record["status"],"outside")

    def test_six_cases_and_exact_limit_boundary(self):
        records=items()
        self.assertEqual(len(records),6)
        self.assertEqual([r["qualifier"] for r in records],["quantified","below_lod","below_loq","above_range","missing","quantified"])
        self.assertEqual([r["status"] for r in records],["within","held","held","held","held","within"])
        self.assertEqual(records[-1]["result"],records[-1]["criterion"]["upper"])
        for record in records[1:5]:
            self.assertIsNone(record["result"])
            self.assertIsNone(record["calculation"]["daily_exposure"])

    def test_cache_is_not_an_input_and_source_is_unchanged(self):
        book=fixture();original=deepcopy(book)
        records=items(book)
        self.assertEqual(book,original)
        self.assertEqual(records[0]["result"],960)
        self.assertTrue(all(s["independent_calculation_matches_snapshot"] is False for s in records[0]["source_snapshots"] if s["metric"] != "verdict"))
        self.assertTrue(all(s["role"] == "formula_cache_unverified" for s in records[0]["source_snapshots"]))

    def test_formula_measurement_snapshot_cannot_be_quantified(self):
        book=fixture();put(book,31,3,"=2",cached=2)
        record=items(book)[0]
        self.assertIsNone(record["result"])
        self.assertEqual(record["status"],"held")
        self.assertIn("formula_not_measurement",record["reasons"])

    def test_missing_text_bool_nonfinite_and_negative_are_not_zero(self):
        for value,kind in ((None,None),("2",None),(True,"number"),(math.inf,"number"),(math.nan,"number"),(-1,None)):
            with self.subTest(value=value):
                book=fixture();put(book,31,3,value,kind=kind)
                record=items(book)[0]
                self.assertIsNone(record["result"])
                self.assertEqual(record["status"],"held")

    def test_literal_zero_is_below_lod_and_stays_unquantified(self):
        book=fixture();put(book,31,3,0)
        record=items(book)[0]
        self.assertEqual(record["calculation"]["solution_concentration"],0)
        self.assertEqual(record["qualifier"],"below_lod")
        self.assertIsNone(record["result"])

    def test_percent_formatted_quantity_is_not_assumed_to_be_ng_ml(self):
        book=fixture();put(book,31,3,.5,fmt="0.0%")
        record=items(book)[0]
        self.assertIn("unexpected_percent_quantity",record["reasons"])
        self.assertIsNone(record["result"])

    def test_missing_or_invalid_preparation_inputs_hold_conversion(self):
        for row,value in ((4,0),(4,-1),(5,None),(5,0),(6,.5),(6,-1)):
            with self.subTest(row=row,value=value):
                book=fixture();put(book,row,3,value)
                record=items(book)[0]
                self.assertIsNone(record["result"])
                self.assertEqual(record["status"],"held")

    def test_missing_limit_does_not_erase_independent_concentration(self):
        book=fixture();put(book,1,3,None)
        record=items(book)[0]
        self.assertEqual(record["result"],960)
        self.assertIsNone(record["criterion"]["upper"])
        self.assertEqual(record["status"],"held")
        self.assertIsNone(record["calculation"]["ratio"])

    def test_missing_dose_holds_exposure_without_erasing_concentration(self):
        book=fixture();put(book,3,3,None)
        record=items(book)[0]
        self.assertEqual(record["result"],960)
        self.assertIsNone(record["calculation"]["daily_exposure"])
        self.assertEqual(record["status"],"held")

    def test_partial_calibration_cannot_shrink_to_a_plausible_range(self):
        book=fixture();put(book,22,3,None)
        record=items(book)[0]
        self.assertEqual(record["status"],"held")
        self.assertIsNone(record["result"])
        self.assertIn("missing_or_nonliteral_input",record["reasons"])

    def test_duplicate_or_unordered_standards_hold(self):
        for value in (.4,.3):
            book=fixture();put(book,22,3,value)
            record=items(book)[0]
            self.assertIn("unordered_or_duplicate_standard_concentration",record["reasons"])
            self.assertEqual(record["status"],"held")

    def test_lod_loq_order_and_quantifiable_calibration_basis(self):
        for row,value in ((14,.05),(14,20),(14,.2),(15,1)):
            book=fixture();put(book,row,3,value)
            self.assertEqual(items(book)[0]["status"],"held")
            self.assertIsNone(items(book)[0]["result"])

    def test_duplicated_parameters_are_held(self):
        book=fixture()
        put(book,18,2,"검체 칭량량 (g)");put(book,18,3,.5)
        record=items(book)[0]
        self.assertIn("ambiguous_sample_mass",record["reasons"])
        self.assertIsNone(record["result"])

    def test_sample_identifier_is_required_even_when_numeric_input_exists(self):
        book=fixture();put(book,31,2,None)
        record=items(book)[0]
        self.assertIsNone(record["sample_id"])
        self.assertIn("missing_sample_identifier",record["reasons"])
        self.assertEqual(record["status"],"held")

    def test_duplicate_sample_identifiers_do_not_silently_receive_a_final_status(self):
        book=fixture();put(book,32,2,"S1 public case")
        records=items(book)
        self.assertTrue(all(record["status"] == "held" for record in records[:2]))
        self.assertTrue(all("duplicate_sample_identifier" in record["reasons"] for record in records[:2]))
        self.assertNotEqual(records[0]["id"],records[1]["id"])

    def test_batch_is_never_inferred_from_sample_identifier(self):
        self.assertIsNone(items()[0]["batch"])
        self.assertIn("batch_not_identified",items()[0]["limitations"])
        book=fixture();put(book,11,2,"Batch No.");put(book,11,3,"PUBLIC-007")
        self.assertEqual(items(book)[0]["batch"],"PUBLIC-007")
        put(book,12,2,"배치");put(book,12,3,"PUBLIC-008")
        self.assertIsNone(items(book)[0]["batch"])
        self.assertEqual(items(book)[0]["status"],"held")

    def test_same_sample_names_in_separate_files_and_analytes_are_not_merged(self):
        book=fixture();other=fixture("ng/day")["sheets"][0];book["sheets"].append(other)
        records=items(book)
        self.assertEqual(len(records),12)
        self.assertEqual(len({r["id"] for r in records}),12)
        self.assertNotEqual(records[0]["category"],records[6]["category"])
        self.assertNotEqual(records[0]["calculation"]["daily_unit"],records[6]["calculation"]["daily_unit"])
        changed=deepcopy(book);changed["sha256"]="different-public-workbook"
        self.assertTrue(set(r["id"] for r in records).isdisjoint(r["id"] for r in items(changed)))

    def test_header_units_must_match_supported_conversion(self):
        book=fixture();put(book,30,3,"검액 (ug/mL)")
        self.assertEqual(build_trace_coa(book)["items"],[])

    def test_api_label_amount_does_not_replace_total_tablet_mass(self):
        book=fixture();put(book,17,3,999999)
        self.assertEqual(items(book)[0]["result"],960)
        self.assertEqual(items(book)[0]["calculation"]["daily_exposure"],.96)

    def test_saved_verdict_changes_do_not_approve_sample_or_method(self):
        book=fixture("ng/day");put(book,31,8,"=TRUE",cached="APPROVED")
        record=items(book)[0]
        self.assertEqual(record["status"],"outside")
        self.assertEqual(record["release_status"],"unconfirmed")

    def test_value_just_materially_above_limit_is_outside(self):
        book=fixture();put(book,36,3,6.2500001)
        self.assertEqual(items(book)[-1]["status"],"outside")

    def test_display_rounding_does_not_widen_a_source_comparison_limit(self):
        book=fixture();put(book,36,3,6.250000000001)
        self.assertEqual(items(book)[-1]["status"],"outside")

    def test_provenance_covers_observation_preparation_and_original_limit(self):
        record=items()[0]
        coords={s["coordinate"] for s in record["sources"]}
        self.assertTrue({"B1","C1","B2","C2","B3","C3","B4","C4","B5","C5","B6","C6","B31","C31"}.issubset(coords))
        self.assertTrue(all(s["source_sha256"] == "public-synthetic-trace" for s in record["sources"]))
        self.assertEqual(record["criterion"]["original_limit"]["value"],3)

    def test_resource_limit_discards_partial_results(self):
        with patch("validation_coa_trace.MAX_ITEMS",4):
            review=build_trace_coa(fixture())
        self.assertEqual(review["status"],"resource_limit_exceeded")
        self.assertEqual(review["items"],[])
        self.assertTrue(review["partial_results_discarded"])

    def test_next_numbered_section_is_not_another_sample(self):
        book=fixture();put(book,38,1,"x");put(book,38,2,"09  Another section")
        put(book,39,2,"Unrelated quantity");put(book,39,3,123)
        self.assertEqual(len(items(book)),6)

    def test_numeric_underflow_is_not_a_successful_zero_result(self):
        book=fixture();put(book,31,3,1e-200);put(book,14,3,1e-210);put(book,15,3,1e-220)
        for row,value in enumerate((1e-210,1e-205,1e-200,1e-190),21): put(book,row,3,value)
        put(book,5,3,1e-200)
        record=items(book)[0]
        self.assertIsNone(record["result"])
        self.assertEqual(record["status"],"held")
        self.assertIn("numeric_range_unavailable",record["reasons"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
