"""Offline scope and non-invention checks for finished-product coverage."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analytical_intake import Q6A_URL
from analytical_workspace import CATALOG
from dp_method_coverage import build_dp_test_coverage, TABLET_REVIEW_CANDIDATES
from fda_reference_catalog import STARTER_CATALOG
from method_reference_defaults import profile_from_reference, SUPPLEMENTS


def method(*, criterion="", procedure="", **extra):
    return {"fields": {"specification": criterion, "procedure": procedure, **extra},
            "unit": "synthetic unit", "basis": "synthetic basis",
            "provenance": [{"source_url": "https://example.invalid/source", "location": "Synthetic table A"}],
            "status": "source_snapshot", "applicability": "pending"}


def reference(rid="synthetic-dp", *, tests=None, form="Tablet", **extra):
    return {"id": rid, "name": rid, "material_type": "finished_product", "form": form,
            "tests": tests if tests is not None else {"assay": method(criterion="Synthetic criterion")}, **extra}


def rows_by_key(rows):
    return {row["key"]: row for row in rows}


class FinishedProductCoverage(unittest.TestCase):
    def test_real_twynsta_sources_retain_the_complete_documented_union(self):
        catalog = {record.key: record for record in (*STARTER_CATALOG, *SUPPLEMENTS)}
        refs = [profile_from_reference(catalog[key]) for key in ("us-telmisartan-amlodipine-tablets-usp", "eu-twynsta")]
        rows = rows_by_key(build_dp_test_coverage(refs))
        for key in ("identity", "assay", "related_substances", "uniformity", "dissolution"):
            self.assertFalse(rows[key]["planning"])
        self.assertEqual(rows["uniformity"]["source_ids"], ["eu-twynsta"])
        self.assertEqual(rows["uniformity"]["evidence_status"], "method_available")
        self.assertEqual(rows["dissolution"]["evidence_status"], "test_reported")
        self.assertEqual(rows["dissolution"]["source_methods"][0]["method"]["fields"]["procedure"], "")
        self.assertEqual(rows["assay"]["source_ids"], ["us-telmisartan-amlodipine-tablets-usp", "eu-twynsta"])

    def test_assay_only_definition_does_not_hide_other_review_candidates(self):
        rows = build_dp_test_coverage([reference()])
        self.assertEqual([row["key"] for row in rows], list(TABLET_REVIEW_CANDIDATES))
        by_key = rows_by_key(rows)
        self.assertEqual(by_key["assay"]["evidence_status"], "criterion_only")
        self.assertEqual(by_key["dissolution"]["evidence_status"], "planning_only")

    def test_planning_rows_have_no_criterion_procedure_or_source_provenance(self):
        for row in build_dp_test_coverage([reference()]):
            if row["planning"]:
                self.assertEqual(row["source_methods"], [])
                self.assertEqual(row["source_ids"], [])
                self.assertEqual(row["guidance_url"], Q6A_URL)
                for field in ("fields", "criteria", "provenance", "method", "status", "applicability"):
                    self.assertNotIn(field, row)
            else:
                self.assertEqual(row["guidance_url"], "")

    def test_distinct_source_versions_and_methods_are_not_flattened(self):
        first = reference("source-a", tests={"dissolution": method(criterion="Synthetic limit A", procedure="Synthetic method A")})
        second = reference("source-b", tests={"dissolution": method(criterion="Synthetic limit B", procedure="Synthetic method B")})
        row = rows_by_key(build_dp_test_coverage([first, second]))["dissolution"]
        self.assertEqual(row["source_ids"], ["source-a", "source-b"])
        self.assertEqual(row["source_methods"][0]["method"], first["tests"]["dissolution"])
        self.assertEqual(row["source_methods"][1]["method"], second["tests"]["dissolution"])
        self.assertNotIn("fields", row)

    def test_api_criteria_never_become_product_evidence(self):
        api = reference("api", tests={"water": method(criterion="API-only criterion")}, material_type="api")
        rows = rows_by_key(build_dp_test_coverage([api, reference()]))
        self.assertTrue(rows["water"]["planning"])
        self.assertEqual(rows["water"]["source_methods"], [])
        self.assertNotIn("API-only", str(rows))
        self.assertEqual(build_dp_test_coverage([api]), [])

    def test_unsupported_and_unknown_forms_keep_only_documented_tests(self):
        source = reference(tests={"dissolution": method(procedure="Source-specific release method")})
        for form in ("", None, "unknown", "oral_solid", "Extended-release tablet", "sterile", "Oral suspension", "Chewable tablet"):
            with self.subTest(form=form):
                rows = build_dp_test_coverage([source], form=form)
                self.assertEqual([row["key"] for row in rows], ["dissolution"])
                self.assertFalse(rows[0]["planning"])

    def test_explicit_nonconventional_source_form_blocks_implicit_tablet_planning(self):
        rows = build_dp_test_coverage([reference(form="Extended-release tablet")])
        self.assertEqual([row["key"] for row in rows], ["assay"])
        self.assertFalse(rows[0]["planning"])

    def test_supported_tablet_labels_get_the_same_non_numeric_candidates(self):
        for form in ("Tablet", "Tablets", "Film-coated tablet", "Bilayer tablet", "정제", "필름코팅정", "이중정"):
            with self.subTest(form=form):
                self.assertEqual([row["key"] for row in build_dp_test_coverage([reference(form=form)], form=form)], list(TABLET_REVIEW_CANDIDATES))

    def test_no_source_or_scalar_input_cannot_create_a_target(self):
        for value in (None, "Tablet", {}, 12, True, [], [None, "text", 12, {}]):
            with self.subTest(value=value):
                self.assertEqual(build_dp_test_coverage(value), [])

    def test_duplicate_source_id_does_not_merge_or_repeat_criteria(self):
        first = reference(tests={"assay": method(criterion="Original")})
        conflicting = reference(tests={"assay": method(criterion="Later conflicting value")})
        row = rows_by_key(build_dp_test_coverage([first, deepcopy(first), conflicting]))["assay"]
        self.assertEqual(row["source_ids"], [first["id"]])
        self.assertEqual(len(row["source_methods"]), 1)
        self.assertEqual(row["source_methods"][0]["method"]["fields"]["specification"], "Original")

    def test_empty_source_ids_are_not_documentary_evidence(self):
        for rid in ("", " ", None, 15):
            self.assertEqual(build_dp_test_coverage([reference(rid)]), [])

    def test_other_documented_catalog_tests_survive_the_core_tablet_menu(self):
        tests = {"residual_solvents": method(procedure="Source-specific solvent method"), "particle_size": method()}
        rows = rows_by_key(build_dp_test_coverage([reference(tests=tests)]))
        self.assertEqual(rows["residual_solvents"]["evidence_status"], "method_available")
        self.assertEqual(rows["particle_size"]["evidence_status"], "test_reported")
        self.assertFalse(rows["particle_size"]["planning"])

    def test_unknown_keys_do_not_expand_the_bounded_menu(self):
        source = reference(tests={f"unknown-test-{i}": method() for i in range(1000)})
        rows = build_dp_test_coverage([source])
        self.assertLessEqual(len(rows), len(CATALOG))
        self.assertEqual({row["key"] for row in rows}, set(TABLET_REVIEW_CANDIDATES))
        self.assertTrue(all(row["planning"] for row in rows))

    def test_malformed_methods_and_fields_do_not_claim_operational_conditions(self):
        source = reference(tests={"identity": "not a method", "assay": None, "dissolution": {"fields": "bad"}, "uniformity": {"fields": {"procedure": True}}})
        rows = rows_by_key(build_dp_test_coverage([source]))
        self.assertTrue(rows["identity"]["planning"])
        self.assertTrue(rows["assay"]["planning"])
        self.assertEqual(rows["dissolution"]["evidence_status"], "test_reported")
        self.assertEqual(rows["uniformity"]["evidence_status"], "test_reported")

    def test_status_describes_coverage_without_promoting_source_verification(self):
        held = method(procedure="Unverified source procedure")
        held["status"] = "ocr_unverified"
        row = rows_by_key(build_dp_test_coverage([reference(tests={"identity": held})]))["identity"]
        self.assertEqual(row["evidence_status"], "method_available")
        self.assertEqual(row["source_methods"][0]["method"]["status"], "ocr_unverified")
        self.assertEqual(row["source_methods"][0]["method"]["applicability"], "pending")
        self.assertNotIn("status", row)

    def test_sst_or_preparation_coverage_is_distinct_from_a_criterion_only_source(self):
        refs = [reference("criterion", tests={"uniformity": method(criterion="Synthetic rule")}),
                reference("procedure", tests={"uniformity": method(sst="Synthetic control")})]
        row = rows_by_key(build_dp_test_coverage(refs))["uniformity"]
        self.assertEqual(row["evidence_status"], "method_available")
        self.assertEqual(row["source_methods"][0]["method"]["fields"]["procedure"], "")
        self.assertEqual(row["source_ids"], ["criterion", "procedure"])

    def test_build_and_output_edits_leave_the_input_sources_unchanged(self):
        refs = [reference()]
        before = deepcopy(refs)
        rows = build_dp_test_coverage(refs)
        rows_by_key(rows)["assay"]["source_methods"][0]["method"]["fields"]["specification"] = "Output edit"
        self.assertEqual(refs, before)

    def test_language_changes_only_the_display_label(self):
        ko = build_dp_test_coverage([reference()], lang="ko")
        en = build_dp_test_coverage([reference()], lang="en")
        self.assertEqual(ko[0]["label"], "성상")
        self.assertEqual(en[0]["label"], "Appearance")
        self.assertEqual([{**row, "label": ""} for row in ko], [{**row, "label": ""} for row in en])
        with self.assertRaises(ValueError):
            build_dp_test_coverage([reference()], lang="fr")


if __name__ == "__main__":
    unittest.main(verbosity=2)
