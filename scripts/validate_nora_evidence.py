"""Synthetic CTD review, protocol, reference and applied workbook links."""
from pathlib import Path
import sys
from copy import deepcopy
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nora_evidence import evidence_candidates


class EvidenceConnections(unittest.TestCase):
    def setUp(self):
        self.group = dict(test="Impurity A", analyte="Impurity A", entity="product", product_name="LY-01",
                          strength="40 mg", unit="%", method="LY-01-M2", basis="label", condition="25 C")
        self.doc = dict(document_id="ctd", products=["LY-01"], specs=[
            dict(entity="product",test="Impurity A",method="LY-01-M2",criterion="0.10%",source={"location":"Table 4"})])
        self.pair = dict(names=["LY-01-P01","LY-01-P02"], limit=.2)
        self.protocol = dict(name="plan.txt", document_id="plan",
                             fields={"product":{"values":[{"text":"LY-01"}]}},
                             excerpts={"batch":{"text":"Investigational product batch LY-01-P01", "source":{"location":"Line 7"}}})
        self.packet = dict(context={"product":"LY-01","batch":"LY-01-P01","strength":"40 mg"},
                           profile_key="related_substances", source={"filename":"Book.xlsx","sheet":"Precision"},
                           rows=[{"Item":"Impurity A","Unit":"%","Result":.12}],
                           provenance=[{"source_cells":{"Result":{"kind":"number","coordinate":"B7"}}}])
        self.imports = {"related_substances":{"packet":self.packet,"stale":False}}
        self.workspace = dict(product=dict(name="LY-01",material_type="finished_product",strength=40,strength_unit="mg"),
                              selected=["related_substances"],tests={"related_substances":
                              dict(source="Method archive",version="LY-01-M2",location="p. 6")})

    def links(self):
        return evidence_candidates(self.doc,self.group,self.pair,[self.protocol],self.imports,self.workspace)

    def test_evidence_is_located_but_does_not_transfer_a_limit_or_certify(self):
        before = deepcopy(self.pair)
        links = self.links()
        self.assertEqual(links["validation"][0]["cell"], "B7")
        self.assertEqual(links["cta"][0]["batches"], ["LY-01-P01"])
        self.assertEqual(links["reference"][0]["location"], "p. 6")
        self.assertEqual(links["specification"][0]["source"]["location"], "Table 4")
        self.assertEqual(links["status"], "verify_applicability")
        self.assertEqual(before, self.pair)

    def test_separate_protocol_sentences_and_method_sheet_do_not_transfer_status(self):
        self.protocol["excerpts"]["batch"]["text"] += ". LY-01-P02 was excluded from allocation."
        self.group.update(method="", basis="unspecified")
        self.doc["specs"][0]["method"]="HPLC   LY-01-M2"
        def unit(sheet, row, text):
            return dict(text=text,source_ref=dict(format="xlsx",sheet=sheet,row=row,cells=[f"B{row}"]))
        units=[unit("Index",2,"LY-01 / Methods"),unit("Index",5,"LY-01-P01"),
               unit("Index",6,"LY-01-P02"),unit("Impurity A",2,"LY-01-M2 / Impurity A record"),
               unit("Impurity A",6,"Max repeatability RSD (%)"),
               unit("Impurity A",38,"04  Precision and intermediate precision")]
        book=dict(file_id="excel",name="evidence.xlsx",result=dict(status="ok",units=units))
        def links():
            return evidence_candidates(self.doc,self.group,self.pair,[self.protocol],{}, {},[book])
        self.assertEqual(links()["cta"][0]["batches"],["LY-01-P01"])
        self.assertEqual(links()["method_sheets"][0]["cell"], "B38")
        self.assertEqual(links()["method_sheets"][0]["method"],"LY-01-M2")
        self.assertFalse(links()["validation"])
        self.assertEqual(self.pair["limit"], .2)
        units[3]["text"]="LY-01-M20 / Impurity A record"
        self.assertFalse(links()["method_sheets"])
        units[3]["text"]="LY-01-M2 / Impurity A record"
        book["result"]["truncated"]=True
        self.assertFalse(links()["method_sheets"])
        book["result"]["truncated"]=False
        units[1]["text"]="LY-01-P010"
        self.assertFalse(links()["method_sheets"])
        self.doc["specs"].append(dict(self.doc["specs"][0],method="HPLC   LY-01-M3"))
        self.assertFalse(links()["method_sheets"])

    def test_wrong_unit_batch_method_and_stale_records_do_not_link(self):
        self.packet["rows"][0]["Unit"]="ppm"
        self.protocol["excerpts"]["batch"]["text"] += "0"
        self.workspace["tests"]["related_substances"]["version"]="LY-01-M1"
        self.doc["specs"][0]["method"]="LY-01-M1"
        for key in ("validation","cta","reference","specification"):
            self.assertFalse(self.links()[key])
        self.packet["rows"][0]["Unit"]="%"
        self.imports["related_substances"]["stale"]=True
        self.assertFalse(self.links()["validation"])

    def test_missing_identity_partial_extraction_and_ambiguous_products(self):
        self.protocol["multiple_versions"]=True
        self.packet["context"]["strength"]="20 mg"
        self.workspace["product"]["material_type"]="api"
        for key in ("cta","validation","reference"):
            self.assertFalse(self.links()[key])
        self.doc["limited"]=True
        self.assertFalse(self.links()["specification"])

    def test_no_qualifier_and_no_assay_or_unrelated_validation_substitution(self):
        self.packet["rows"][0]["Item"]="Impurity B"
        self.assertFalse(self.links()["validation"])
        self.packet["rows"][0]["Item"]="Impurity A"
        self.packet["provenance"][0]["source_cells"]["Result"]["kind"]="formula"
        self.assertFalse(self.links()["validation"])
        self.group["basis"]="unspecified"
        self.assertFalse(self.links()["reference"])


if __name__ == "__main__":
    unittest.main()
