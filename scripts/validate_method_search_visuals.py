"""Synthetic checks for method-search graphics and documentary scope guards."""
from base64 import b64decode
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path
import re
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from method_search_visuals import criteria_matrix_html, method_settings_html, connection_html, lookup_path_html


def method(**extra):
    value = {"fields": {"specification": "95.0–105.0%", "procedure": "LC, C18; UV 230 nm; 40 °C; 1.0 mL/min; injection 2 µL", "preparation": "Synthetic preparation", "sst": "Synthetic suitability", "version": "Synthetic edition", "location": "Table A"},
             "unit": "%", "basis": "dried_basis", "provenance": [{"source": "Synthetic method source", "source_url": "https://example.org/synthetic-method", "identifier": "SYNTH-A", "location": "Table A", "preview_only": False}]}
    for key, item in extra.items():
        if key == "fields":
            value[key].update(item)
        else:
            value[key] = item
    return value


def reference(entity="api", identity="synthetic-api", **extra):
    return {"id": identity, "name": "Synthetic substance" if entity == "api" else "Synthetic tablets", "material_type": entity,
            "market": "SYNTH", "strength": "", "tests": {"assay": method()}, **extra}


class Parsed(HTMLParser):
    def __init__(self, html):
        super().__init__(); self.nodes=[]; self.assets=[]; self.text=[]; self.feed(html)
    def handle_starttag(self, tag, attrs):
        attrs=dict(attrs); self.nodes.append((tag,attrs))
        if tag=="img" and attrs.get("src","").startswith("data:image/svg+xml;base64,"):
            svg=b64decode(attrs["src"].split(",",1)[1]).decode()
            root=ET.fromstring(svg)
            if root.tag!="{http://www.w3.org/2000/svg}svg":
                raise AssertionError("SVG namespace required")
            self.assets.append(svg)
            self.nodes.extend((node.tag.rsplit("}",1)[-1],dict(node.attrib)) for node in root.iter())
    def handle_data(self, text):
        self.text.append(text)
    def css(self,name):
        return [(tag,attrs) for tag,attrs in self.nodes if name in attrs.get("class","").split()]


class MethodSearchGraphics(unittest.TestCase):
    def test_matrix_pairs_literal_criteria_with_their_distinct_bases(self):
        api=reference(); dp=reference("finished_product","synthetic-dp",tests={"assay":method(basis="label_claim",fields={"specification":"90.0–110.0%"})})
        html=criteria_matrix_html([api,dp])
        for text in ("원료 · API","완제 · DP","95.0–105.0%","90.0–110.0%","건조물 기준","표시량 기준"):
            self.assertIn(text,html)
        parsed=Parsed(html)
        self.assertEqual(len([a for _,a in parsed.css("msv-row") if a.get("data-test")]),1)

    def test_all_retained_test_keys_are_present_without_empty_catalog_padding(self):
        ref=reference(tests={"identity":method(fields={"specification":"Matches synthetic reference"},unit="",basis="unknown"),"assay":method(),"water":method(fields={"specification":"Not more than 1.5%"},basis="loss_on_drying_mass_fraction")})
        parsed=Parsed(criteria_matrix_html([ref]))
        self.assertEqual([a["data-test"] for _,a in parsed.css("msv-row") if "data-test" in a],["identity","assay","water"])
        self.assertIn("Not more than 1.5%","".join(parsed.text))
        self.assertNotIn('data-test="sterility"',criteria_matrix_html([ref]))

    def test_numeric_criteria_without_explicit_unit_or_basis_stay_behind_detail(self):
        for unit,basis in (("","dried_basis"),("%","unknown"),("%","unspecified"),("%","미확인"),("%","unconfirmed"),("%","")):
            with self.subTest(unit=unit,basis=basis):
                ref=reference(tests={"assay":method(unit=unit,basis=basis)})
                for html in (criteria_matrix_html([ref]),method_settings_html(ref,"assay")):
                    self.assertNotIn("95.0–105.0%",html)
                    self.assertIn("환산기준",html)

    def test_qualitative_short_literal_needs_no_numeric_reporting_basis(self):
        ref=reference(tests={"identity":method(unit="",basis="unknown",fields={"specification":"Matches synthetic reference"})})
        self.assertIn("Matches synthetic reference",criteria_matrix_html([ref]))
        self.assertIn("Matches synthetic reference",method_settings_html(ref,"identity"))

    def test_multiple_source_variants_are_separate_records(self):
        a=reference(); b=reference(identity="synthetic-api-B",name="Synthetic alternate edition",tests={"assay":method(fields={"specification":"97.0–103.0%"})})
        html=criteria_matrix_html([a,b]);parsed=Parsed(html)
        self.assertIn('data-reference="synthetic-api"',html)
        self.assertIn('data-reference="synthetic-api-B"',html)
        self.assertIn("95.0–105.0%",html);self.assertIn("97.0–103.0%",html)
        self.assertEqual(len(parsed.css("msv-record")),1)
        self.assertNotIn("95.0–103.0",html)

    def test_long_criteria_are_not_clipped_or_changed_into_a_range(self):
        raw="Confirm every distinct synthetic analyte, reporting basis and individual chromatographic acceptance condition in the original method version."
        ref=reference(tests={"assay":method(fields={"specification":raw})})
        for html in (criteria_matrix_html([ref]),method_settings_html(ref,"assay")):
            self.assertNotIn(raw[:30],html)
            self.assertNotIn("…",html)
        self.assertEqual(ref["tests"]["assay"]["fields"]["specification"],raw)

    def test_preview_only_criterion_still_connects_its_source_without_fake_conditions(self):
        entry=method(fields={"procedure":"","preparation":"","sst":""})
        entry["provenance"][0]["preview_only"]=True
        ref=reference(tests={"assay":entry})
        html=method_settings_html(ref,"assay");parsed=Parsed(html)
        self.assertIn("공개 정의",html)
        nodes=[attrs["data-known"] for _,attrs in parsed.css("msv-node")]
        self.assertEqual(nodes,["true","true","false","false","true"])
        self.assertEqual([a["data-connected"] for _,a in parsed.css("route")],["true","false","false","false"])
        self.assertEqual([a["data-field-index"] for _,a in parsed.css("source-branch")],["1"])
        self.assertEqual(len(parsed.css("source-packet")),1)
        self.assertNotIn("230 nm",html)

    def test_source_url_without_locator_cannot_animate_a_documentary_connection(self):
        ref=reference(tests={"assay":method(provenance=[{"source_url":"https://example.org/synthetic"}])})
        html=method_settings_html(ref,"assay");parsed=Parsed(html)
        self.assertFalse(parsed.css("source-branch"));self.assertFalse(parsed.css("source-packet"))
        self.assertEqual(parsed.css("msv-node")[-1][1]["data-known"],"false")

    def test_procedure_tokens_are_literal_and_never_copied_from_criterion(self):
        ref=reference()
        html=method_settings_html(ref,"assay")
        for token in ("C18","230 nm","40 °C","1.0 mL/min","2 µL"):
            self.assertIn(token,html)
        ref["tests"]["assay"]["fields"].update({"procedure":"Synthetic identification only","specification":"Sample setting 999 nm is criterion text"})
        parsed=Parsed(method_settings_html(ref,"assay"))
        self.assertFalse(parsed.css("msv-facts"))

    def test_public_definition_does_not_create_preparation_or_suitability(self):
        ref=reference(tests={"assay":method(fields={"procedure":"","preparation":"","sst":""})})
        before=deepcopy(ref);html=method_settings_html(ref,"assay")
        self.assertIn("상세 분석조건은 별도 원문 확인",html)
        self.assertEqual(ref,before)
        self.assertNotIn("승인 완료",html)

    def test_source_and_field_scope_are_selected_by_reference_and_test(self):
        a=reference(tests={"assay":method(),"water":method(fields={"procedure":"Synthetic drying at 105 °C","specification":"NMT 1.5%"},basis="loss_on_drying_mass_fraction")})
        html=method_settings_html(a,"water")
        self.assertIn("105 °C",html);self.assertNotIn("230 nm",html)
        missing=method_settings_html(a,"dissolution")
        self.assertNotIn("95.0–105.0%",missing);self.assertNotIn("230 nm",missing)
        self.assertFalse(Parsed(missing).css("source-branch"))

    def test_svg_images_have_namespace_finite_geometry_and_internal_motion_policy(self):
        html=method_settings_html(reference(),"assay");parsed=Parsed(html)
        self.assertEqual(len(parsed.assets),1);self.assertNotIn("<svg",html)
        svg=parsed.assets[0]
        for text in ('viewBox="0 0 700 106"','preserveAspectRatio="none"','data-animate="true"',"prefers-reduced-motion:reduce","1.1s ease-out 1 both"):
            self.assertIn(text,svg)
        self.assertNotIn("infinite",svg);self.assertNotRegex(svg,r"(?i)(?:nan|infinity)")
        for _,a in parsed.css("route")+parsed.css("source-branch"):
            self.assertTrue(re.fullmatch(r"[MQH\d .]+",a["d"]))
        off=Parsed(method_settings_html(reference(),"assay",animate=False))
        self.assertIn('data-animate="false"',off.assets[0])

    def test_hostile_labels_are_text_without_scripts_or_external_assets(self):
        attack='<img src="https://example.org/bad" onerror="evil()"><script>evil()</script>'
        ref=reference(identity=attack,name=attack,tests={"assay":method(fields={"specification":attack,"location":attack})})
        html=criteria_matrix_html([ref])+method_settings_html(ref,"assay")+connection_html(attack,[attack])
        parsed=Parsed(html)
        self.assertFalse([a for t,a in parsed.nodes if t=="script"])
        self.assertTrue(all(a.get("src","").startswith("data:image/svg+xml;base64,") for t,a in parsed.nodes if t=="img"))
        self.assertNotIn('<img src="https://example.org/bad"',html)
        self.assertNotIn('onerror="evil()"',html)

    def test_connections_do_not_change_a_brand_into_a_confirmed_product(self):
        html=connection_html("Synthetic brand",["Synthetic active","Synthetic active"])
        self.assertEqual(html,lookup_path_html("Synthetic brand",["Synthetic active","Synthetic active"]))
        parsed=Parsed(html)
        self.assertEqual("".join(parsed.text).count("Synthetic active"),1)
        self.assertIn("원료·완제 참고 각조",html)
        self.assertNotIn("500 mg",html)

    def test_connection_caption_only_claims_the_scopes_that_are_linked(self):
        api=connection_html("Synthetic ER product",["Synthetic active"],scopes={"api"})
        self.assertIn("원료 참고 각조",api);self.assertNotIn("원료·완제 참고 각조",api)
        product=connection_html("Synthetic tablets",["Synthetic active"],scopes={"finished_product"})
        self.assertIn("완제 참고 각조",product);self.assertNotIn("원료·완제 참고 각조",product)
        empty=connection_html("Synthetic unknown",[],scopes=set())
        self.assertIn("시험 근거 확인",empty)
        self.assertIn('data-connected="false"',empty);self.assertIn('data-animate="false"',empty)
        self.assertNotIn("→",empty);self.assertIn("···",empty)

    def test_empty_references_have_no_invented_tests_or_numeric_data(self):
        html=criteria_matrix_html([]);parsed=Parsed(html)
        self.assertFalse([a for _,a in parsed.css("msv-row") if "data-test" in a])
        self.assertIn("연결 자료 없음",html)
        self.assertFalse(Parsed(method_settings_html({},"assay")).css("source-branch"))

    def test_both_languages_keep_test_meaning_and_basis(self):
        html=criteria_matrix_html([reference()],"en")+method_settings_html(reference(),"assay","en")
        for text in ("Substance · API","Product · DP","Dried basis","Assay / potency","Method settings","applicability pending"):
            self.assertIn(text,html)


if __name__=="__main__":
    unittest.main(verbosity=2)
