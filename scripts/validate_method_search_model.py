"""Offline source/scope regressions for ingredient and product discovery."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analytical_workspace import new_workspace
from fda_reference_catalog import (
    ACETAMINOPHEN, AMLODIPINE, AMLODIPINE_BESYLATE, INDAPAMIDE, TELMISARTAN, Localized, MethodReference, STARTER_CATALOG,
)
from method_reference_defaults import SUPPLEMENTS, seed_defaults
from method_search_model import build_method_lookup, merged_method_catalog, MAX_PRODUCT_INSPECTIONS, MAX_IDENTITY_CANDIDATES
import method_search_model as lookup_model

CATALOG = {record.key: record for record in STARTER_CATALOG}
API = "us-acetaminophen-api-usp"
TABLETS = "us-acetaminophen-tablets-usp"
BRAND = "kr-tylenol-500-202106092"
SINGLE = "us-telmisartan-tablets-usp"
COMBINATION = "us-telmisartan-amlodipine-tablets-usp"
WHO_MONOGRAPH = "who-paracetamol-tablets-phint12"
WHO_GENERAL = "who-paracetamol-tablets-general-phint13"
USP_TELMISARTAN_2017 = "usp-telmisartan-tablets-2017-reference"
FDA_COMBINATION = "fda-amlodipine-besylate-telmisartan-dissolution-2010-reference"
ACETAMINOPHEN_REFERENCES = [API, TABLETS, WHO_MONOGRAPH, WHO_GENERAL]
TELMISARTAN_REFERENCES = ["kr-telmisartan-api", "us-telmisartan-api-usp", SINGLE, USP_TELMISARTAN_2017]
AMLODIPINE_API = "us-amlodipine-besylate-api-usp"
AMLODIPINE_TABLETS = "us-amlodipine-besylate-tablets-usp"
COMBINATION_REFERENCES = ["kr-telmisartan-api", "us-telmisartan-api-usp", AMLODIPINE_API, COMBINATION, FDA_COMBINATION]


def ids(result):
    return [record.key for record in result["linked_references"]]


def finished(result):
    return [reference for reference in result["profile"]["references"] if reference["material_type"] == "finished_product"]


def product(*, key="synthetic-imported-identity", name="Synthetic product", ingredients=(ACETAMINOPHEN,), form="Film-coated tablet", methods=()):
    return replace(CATALOG[BRAND], key=key, name=Localized(name, name), aliases=(name,), ingredients=ingredients,
                   dosage_form=Localized(form, form), methods=methods)


class MethodSearchModelChecks(unittest.TestCase):
    def test_tylenol_names_connect_both_scopes_without_claiming_brand_approval(self):
        for query in ("타이레놀", "Tylenol", "타이레놀정 500mg", "타이레놀정500밀리그람", "타이레놀정 500밀리그램"):
            with self.subTest(query=query):
                result = build_method_lookup(query, STARTER_CATALOG)
                self.assertEqual(ids(result), ACETAMINOPHEN_REFERENCES)
                self.assertTrue(result["identity_candidates"])
                self.assertFalse(result["profile"]["seed_allowed"])
                self.assertEqual(result["profile"]["tests"], {})
                refs = {r["id"]: r for r in result["profile"]["references"]}
                self.assertEqual(refs[API]["tests"]["assay"]["basis"], "dried_basis")
                self.assertEqual(refs[TABLETS]["tests"]["assay"]["basis"], "label_claim")
                self.assertNotIn(BRAND, refs)

    def test_ingredient_and_brand_search_reach_the_same_cited_sources(self):
        brand = build_method_lookup("Tylenol", STARTER_CATALOG)
        ingredient = build_method_lookup("Acetaminophen", STARTER_CATALOG)
        self.assertEqual(ids(ingredient), ids(brand))
        self.assertEqual(ingredient["identity_candidates"], [])
        self.assertEqual(ingredient["relationship"]["query_type"], "ingredient")
        self.assertEqual(ingredient["profile"]["references"], brand["profile"]["references"])

    def test_single_api_and_single_brand_do_not_borrow_combination_criteria(self):
        for query in ("텔미사르탄", "Telmisartan", "Micardis", "Micardis 40mg"):
            result = build_method_lookup(query, STARTER_CATALOG)
            self.assertEqual(ids(result), TELMISARTAN_REFERENCES)
            self.assertIn(SINGLE, ids(result))
            self.assertNotIn(COMBINATION, ids(result))
            self.assertNotIn(FDA_COMBINATION, ids(result))
            self.assertNotIn("eu-twynsta", ids(result))
            for reference in finished(result):
                self.assertNotIn("amlodipine", str(reference["tests"]).casefold())

    def test_combination_brand_keeps_exact_active_set(self):
        for query in ("트윈스타", "트윈스타 40/5", "Twynsta"):
            result = build_method_lookup(query, STARTER_CATALOG)
            expected = COMBINATION_REFERENCES if query == "트윈스타 40/5" else [*COMBINATION_REFERENCES, "eu-twynsta"]
            self.assertEqual(ids(result), expected)
            self.assertIn(COMBINATION, ids(result))
            self.assertNotIn(SINGLE, ids(result))
            self.assertNotIn(USP_TELMISARTAN_2017, ids(result))
            criterion = next(ref for ref in finished(result) if ref["id"] == COMBINATION)["tests"]["assay"]
            self.assertEqual({row["analyte"] for row in criterion["criteria"]}, {"telmisartan", "amlodipine"})

    def test_mixture_of_two_known_actives_cannot_borrow_either_single_tablet(self):
        imported = product(ingredients=(ACETAMINOPHEN, TELMISARTAN))
        result = build_method_lookup("Synthetic product", (*STARTER_CATALOG, imported))
        self.assertIn(API, ids(result))
        self.assertIn("kr-telmisartan-api", ids(result))
        self.assertEqual(finished(result), [])
        self.assertIn("no_compatible_finished_product_method_reference", result["profile"]["scope_issues"])

    def test_nonconventional_forms_cannot_inherit_a_conventional_tablet(self):
        for form in ("Extended-release tablet", "Delayed-release tablet", "Oral suspension", "Powder", "Chewable tablet", "Orally disintegrating tablet"):
            with self.subTest(form=form):
                imported = product(form=form)
                result = build_method_lookup("Synthetic product", (*STARTER_CATALOG, imported))
                self.assertEqual(result["identity_candidates"], [imported])
                self.assertIn(API, ids(result), "Drug-substance evidence stays separately discoverable")
                self.assertNotIn(TABLETS, ids(result))
                self.assertEqual(finished(result), [])

    def test_modified_release_brand_spelling_is_not_reduced_to_plain_brand(self):
        for query in ("Tylenol ER", "타이레놀 8시간 이알 서방정", "어린이 타이레놀"):
            result = build_method_lookup(query, STARTER_CATALOG)
            self.assertEqual(result["matched"], [])
            self.assertEqual(ids(result), [])

    def test_salt_name_is_not_discarded_to_force_an_active_match(self):
        imported = product(ingredients=(Localized("아세트아미노펜 나트륨", "Acetaminophen sodium"),))
        result = build_method_lookup("Synthetic product", (*STARTER_CATALOG, imported))
        self.assertEqual(ids(result), [])
        self.assertEqual(result["relationship"]["ingredients"][0]["en"], "Acetaminophen sodium")

    def test_live_identity_stays_in_candidates_and_links_existing_audited_references(self):
        imported = product()
        result = build_method_lookup("Synthetic product", (*STARTER_CATALOG, imported))
        self.assertEqual(result["identity_candidates"], [imported])
        self.assertEqual(ids(result), ACETAMINOPHEN_REFERENCES)
        self.assertFalse(result["profile"]["seed_allowed"])
        self.assertEqual(result["relationship"]["products"][0]["key"], imported.key)

    def test_mfds_shaped_korean_identity_links_api_but_does_not_guess_dosage_form(self):
        imported = product(ingredients=(Localized("아세트아미노펜", "아세트아미노펜"),), form="")
        result = build_method_lookup("Synthetic product", (*STARTER_CATALOG, imported))
        self.assertEqual(ids(result), [API])
        self.assertEqual(finished(result), [])
        self.assertEqual(result["identity_candidates"], [imported])

    def test_amlodipine_queries_offer_named_besylate_sources_without_borrowing_combination(self):
        for query in ("Amlodipine", "Amlodipine Besylate", "Amlodipine Besilate", "암로디핀", "암로디핀베실산염",
                      "Norvasc", "Norvasc 5mg", "노바스크정5mg"):
            with self.subTest(query=query):
                result = build_method_lookup(query, STARTER_CATALOG)
                self.assertEqual(ids(result), [AMLODIPINE_API, AMLODIPINE_TABLETS])
                self.assertFalse(result["profile"]["seed_allowed"])
                self.assertEqual(result["profile"]["tests"], {})
                refs = {ref["id"]: ref for ref in result["profile"]["references"]}
                api = refs[AMLODIPINE_API]["tests"]["assay"]
                self.assertEqual(api["basis"], "anhydrous_basis")
                self.assertEqual((api["criteria"][0]["lower"], api["criteria"][0]["upper"]), (97.0, 102.0))
                self.assertEqual(refs[AMLODIPINE_TABLETS]["tests"]["assay"]["basis"], "amlodipine_free_base_label_claim")
                for ref in refs.values():
                    self.assertEqual(set(ref["tests"]), {"assay"})
                    self.assertEqual(ref["tests"]["assay"]["fields"]["procedure"], "")
                    self.assertEqual(ref["tests"]["assay"]["applicability"], "pending")

    def test_explicit_twynsta_identity_selection_keeps_two_apis_and_separate_dp_sources(self):
        result = build_method_lookup("Twynsta 40/5 mg", STARTER_CATALOG)
        for key in ("kr-twynsta-40-5", "us-twynsta-022401"):
            selected = build_method_lookup("Twynsta 40/5 mg", STARTER_CATALOG, selected_product=key)
            self.assertEqual(ids(selected), COMBINATION_REFERENCES)
            self.assertNotIn(AMLODIPINE_TABLETS, ids(selected))
            criteria = next(ref for ref in finished(selected) if ref["id"] == COMBINATION)["tests"]["assay"]["criteria"]
            self.assertEqual(next(row for row in criteria if row["analyte"] == "amlodipine")["basis"], "amlodipine_free_base_label_claim")
        self.assertEqual({row.key for row in result["identity_candidates"]}, {"kr-twynsta-40-5", "us-twynsta-022401"})

    def test_three_actives_stereoisomer_and_other_salt_cannot_inherit_dual_or_besylate(self):
        for ingredients in ((TELMISARTAN, AMLODIPINE, INDAPAMIDE),
                            (TELMISARTAN, AMLODIPINE_BESYLATE, INDAPAMIDE),
                            (Localized("에스암로디핀", "S-Amlodipine"),),
                            (Localized("암로디핀말레산염", "Amlodipine maleate"),)):
            imported = product(ingredients=ingredients)
            result = build_method_lookup("Synthetic product", (*STARTER_CATALOG, imported))
            self.assertEqual(finished(result), [])
            self.assertNotIn(COMBINATION, ids(result))
            self.assertNotIn(FDA_COMBINATION, ids(result))
            if len(ingredients) == 1:
                self.assertNotIn(AMLODIPINE_API, ids(result))
        for query in ("S-Amlodipine", "S-Amlodipine Besylate", "에스암로디핀", "암로디핀말레산염"):
            self.assertEqual(ids(build_method_lookup(query, STARTER_CATALOG)), [])

    def test_forged_twynsta_key_does_not_enable_the_cited_salt_relationship(self):
        forged = replace(CATALOG["kr-twynsta-40-5"], ingredients=(Localized("에스암로디핀", "S-Amlodipine"),),
                         name=Localized("합성식별변경", "Synthetic altered identity"), aliases=("Synthetic altered identity",))
        catalog = tuple(forged if record.key == forged.key else record for record in STARTER_CATALOG)
        self.assertEqual(ids(build_method_lookup("Synthetic altered identity", catalog)), [])

    def test_arbitrary_imported_method_is_not_promoted_to_verified_criteria(self):
        invented = MethodReference(Localized("함량", "Assay"), Localized("임의 방법", "Invented procedure"),
                                   Localized("0.01–99999%", "0.01–99999%"), Localized("합성 근거", "Synthetic scope"), CATALOG[BRAND].identity_source)
        imported = product(methods=(invented,))
        result = build_method_lookup("Synthetic product", (*STARTER_CATALOG, imported))
        self.assertEqual(ids(result), ACETAMINOPHEN_REFERENCES)
        self.assertNotIn("99999", str(result["profile"]))

    def test_missing_or_changed_source_cannot_borrow_static_catalog_trust(self):
        original = CATALOG[API]
        missing = replace(original, identity_source=replace(original.identity_source, url=""),
                          methods=(replace(original.methods[0], source=replace(original.methods[0].source, url="")),))
        result = build_method_lookup("Acetaminophen", tuple(missing if r.key == API else r for r in STARTER_CATALOG))
        self.assertNotIn(API, ids(result))
        self.assertIn(TABLETS, ids(result))

    def test_product_selection_removes_references_from_other_identity_candidates(self):
        modified = product(key="synthetic-er", name="Synthetic product ER", form="Extended-release tablet")
        immediate = product()
        catalog = (*STARTER_CATALOG, immediate, modified)
        result = build_method_lookup("Synthetic product", catalog)
        self.assertIn(TABLETS, ids(result))
        selected = build_method_lookup("Synthetic product", catalog, selected_product=modified.key)
        self.assertEqual(selected["selected_product"], modified.key)
        self.assertNotIn(TABLETS, ids(selected))
        self.assertEqual(finished(selected), [])

    def test_stale_product_selection_never_falls_back_to_a_different_product(self):
        result = build_method_lookup("Tylenol", STARTER_CATALOG, selected_product="us-micardis")
        self.assertEqual(ids(result), [])
        self.assertIsNone(result["selected_product"])
        self.assertIn("invalid_product_selection", result["profile"]["scope_issues"])

    def test_unknown_or_empty_query_has_no_default_examples(self):
        for query in (None, "", "   ", "Unknown synthetic product XYZ"):
            result = build_method_lookup(query, STARTER_CATALOG)
            self.assertEqual(result["matched"], [])
            self.assertEqual(result["identity_candidates"], [])
            self.assertEqual(result["linked_references"], [])
            self.assertEqual(result["profile"]["references"], [])

    def test_duplicate_catalog_records_and_supplements_do_not_duplicate_sources(self):
        merged = merged_method_catalog((*STARTER_CATALOG, *STARTER_CATALOG, *SUPPLEMENTS))
        self.assertEqual(len(merged), len({record.key for record in merged}))
        result = build_method_lookup("Telmisartan", (*STARTER_CATALOG, *STARTER_CATALOG, *SUPPLEMENTS))
        self.assertEqual(len(ids(result)), len(set(ids(result))))
        self.assertEqual(ids(result).count(SINGLE), 1)

    def test_large_product_search_bounds_candidate_work_and_preserves_cited_sources(self):
        imported = tuple(product(key=f"synthetic-{index}", name=f"Synthetic product {index}") for index in range(1000))
        with patch.object(lookup_model, "_identity_match", wraps=lookup_model._identity_match) as inspected:
            result = build_method_lookup("Synthetic product", (*STARTER_CATALOG, *imported))
        self.assertLessEqual(inspected.call_count, MAX_PRODUCT_INSPECTIONS)
        self.assertEqual(len(result["identity_candidates"]), MAX_IDENTITY_CANDIDATES)
        self.assertEqual(len(result["relationship"]["products"]), MAX_IDENTITY_CANDIDATES)
        self.assertEqual(result["matched_product_count"], 1000, "This is the raw matched-product count, not a claimed identified total")
        self.assertEqual(result["inspected_count"], inspected.call_count)
        self.assertEqual(result["discovery_status"], "partial_candidates")
        self.assertEqual(ids(result), ACETAMINOPHEN_REFERENCES)
        self.assertFalse(result["profile"]["seed_allowed"])
        self.assertTrue(all(record.methods == () for record in result["identity_candidates"]))
        outside = build_method_lookup("Synthetic product", (*STARTER_CATALOG, *imported), selected_product=imported[-1].key)
        self.assertIsNone(outside["selected_product"])
        self.assertEqual(outside["profile"]["references"], [])

    def test_inspection_cap_is_explicit_when_products_match_only_ingredient_fields(self):
        imported = tuple(product(key=f"synthetic-{index}", name=f"Synthetic unrelated brand {index}") for index in range(1000))
        with patch.object(lookup_model, "_identity_match", wraps=lookup_model._identity_match) as inspected:
            result = build_method_lookup("Acetaminophen", (*STARTER_CATALOG, *imported))
        self.assertEqual(inspected.call_count, MAX_PRODUCT_INSPECTIONS)
        self.assertEqual(result["identity_candidates"], [])
        self.assertEqual(result["discovery_status"], "partial_candidates")
        self.assertEqual(ids(result), ACETAMINOPHEN_REFERENCES)

    def test_new_finished_product_evidence_keeps_source_specific_test_coverage(self):
        acetaminophen = {ref["id"]: ref for ref in finished(build_method_lookup("Tylenol", STARTER_CATALOG))}
        self.assertEqual(set(acetaminophen), {TABLETS, WHO_MONOGRAPH, WHO_GENERAL})
        self.assertEqual(set(acetaminophen[TABLETS]["tests"]), {"assay"})
        self.assertEqual(set(acetaminophen[WHO_MONOGRAPH]["tests"]), {"identity", "related_substances", "assay"})
        self.assertEqual(set(acetaminophen[WHO_GENERAL]["tests"]), {"appearance", "uniformity", "disintegration"})
        self.assertNotIn("dissolution", acetaminophen[WHO_MONOGRAPH]["tests"])
        telmisartan = {ref["id"]: ref for ref in finished(build_method_lookup("Telmisartan", STARTER_CATALOG))}
        self.assertEqual(set(telmisartan), {SINGLE, USP_TELMISARTAN_2017})
        self.assertEqual(set(telmisartan[USP_TELMISARTAN_2017]["tests"]), {"identity", "assay", "dissolution", "uniformity", "related_substances"})
        combination = {ref["id"]: ref for ref in finished(build_method_lookup("Twynsta", STARTER_CATALOG))}
        self.assertEqual(set(combination[FDA_COMBINATION]["tests"]), {"dissolution"})
        self.assertEqual(combination[FDA_COMBINATION]["tests"]["dissolution"]["criteria"], [])

    def test_method_bearing_product_identity_is_inspected_before_many_plain_identities(self):
        imported = tuple(product(key=f"synthetic-{index}", name=f"Synthetic unrelated brand {index}", ingredients=(TELMISARTAN,)) for index in range(1000))
        result = build_method_lookup("Tablet", (*imported, *STARTER_CATALOG))
        candidate_keys = [record.key for record in result["identity_candidates"]]
        self.assertIn("eu-twynsta", candidate_keys)
        self.assertEqual(candidate_keys[0], "eu-twynsta")
        self.assertEqual(result["discovery_status"], "partial_candidates")

    def test_comparison_never_seeds_a_workspace_or_mutates_sources(self):
        before = deepcopy(STARTER_CATALOG)
        result = build_method_lookup("Tylenol", STARTER_CATALOG)
        workspace = new_workspace()
        after = seed_defaults(workspace, "assay", result["profile"])
        self.assertEqual(after["tests"]["assay"]["specification"], "")
        self.assertEqual(after["tests"]["assay"]["procedure"], "")
        result["profile"]["references"][0]["tests"]["assay"]["fields"]["specification"] = "Synthetic edited preview"
        self.assertEqual(STARTER_CATALOG, before)
        repeated = build_method_lookup("Tylenol", STARTER_CATALOG)
        self.assertNotIn("Synthetic edited preview", str(repeated["profile"]))

    def test_language_changes_labels_without_changing_evidence_or_basis(self):
        ko = build_method_lookup("Tylenol", STARTER_CATALOG, "ko")
        en = build_method_lookup("Tylenol", STARTER_CATALOG, "en")
        self.assertEqual(ids(ko), ids(en))
        self.assertNotEqual(ko["profile"]["references"][0]["name"], en["profile"]["references"][0]["name"])
        self.assertEqual(ko["profile"]["references"][0]["tests"]["assay"]["criteria"], en["profile"]["references"][0]["tests"]["assay"]["criteria"])
        with self.assertRaises(ValueError):
            build_method_lookup("Tylenol", STARTER_CATALOG, "fr")


if __name__ == "__main__":
    unittest.main(verbosity=2)
