"""Synthetic PDF development comparisons and provenance boundary checks."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ctd_metrics import extract_ctd_metrics


def fixture(*, document="fixture", page=28, table=2, ocr=False):
    # A Word-exported PDF can split merged headers into several physical bands.
    rows = [
        (["", "", "Result"], [(1,1,"restart"),(2,1,"restart"),(3,2,"")]),
        (["Test Items", "Specifications", ""], [(1,1,"restart"),(2,1,"restart"),(3,2,"")]),
        (["", "", "Fixture tablet 500 mg", "Fixture tablet 500 mg"], [(1,1,"continue"),(2,1,"continue"),(3,1,"restart"),(4,1,"restart")]),
        (["", "", "", ""], [(1,1,"restart"),(2,1,"restart"),(3,1,"continue"),(4,1,"continue")]),
        (["", "", "(DEV-001)", "(REF-002)"], [(1,1,"continue"),(2,1,"continue"),(3,1,""),(4,1,"")]),
        (["Assay", "95.0 – 105.0 %", "97.9%", "98.0%"], [(1,1,""),(2,1,""),(3,1,""),(4,1,"")]),
        (["Dissolution", "NLT 50%, 15 min; NLT 70%, 60 min", "78.0% 98.0%", "87.0% 101.0%"], [(1,1,""),(2,1,""),(3,1,""),(4,1,"")]),
        (["Impurities", "NMT 0.5%; NMT 0.1%; NMT 0.7%", "0.0% 0.0% 0.1%", "0.0% 0.0% 0.1%"], [(1,1,""),(2,1,""),(3,1,""),(4,1,"")]),
        (["Water", "NMT 5%", "0%", ""], [(1,1,""),(2,1,""),(3,1,""),(4,1,"")]),
    ]
    source_units=[];texts=[];offset=0
    for number,(values,geometry) in enumerate(rows,1):
        text="\t".join(values)
        ref={"format":"pdf","page":page,"table":table,"row":number,
             "grid_cells":[dict(column=c,span=s,vertical_merge=m) for c,s,m in geometry],
             "cells":[c for c,_,_ in geometry],
             "cell_bboxes":[[100*(c-1),20*number,100*(c+s-1),20*(number+1)] for c,s,_ in geometry],
             "bbox_units":"pdf_points"}
        if ocr:ref.update(ocr=True,verification="ocr_unverified",text_mode="ocr_table")
        source_units.append(dict(text=text,location=f"Page {page}, table {table}, row {number}",
                                 source_ref=ref,offset=offset,length=len(text)))
        texts.append(text);offset+=len(text)+1
    return dict(id=document+"-section",document_id=document,document_name="Fixture.pdf",kind="content",
                code="3.2.P.2.4",title="Manufacturing Process Development",text="\n".join(texts),source_units=source_units)


def development(sections):
    return [row for row in extract_ctd_metrics(sections) if row.get("record_scope")=="development_batch_comparison"]


class PDFDevelopmentChecks(unittest.TestCase):
    def test_assay_links_both_batch_leaves_and_physical_evidence(self):
        rows=development([fixture()]);assay=[r for r in rows if r["test"]=="Assay"]
        self.assertEqual([(r["batch"],r["value"],r["result"]) for r in assay],
                         [("DEV-001",97.9,"97.9%"),("REF-002",98.0,"98.0%")])
        self.assertEqual([r["source_ref"]["result_column"] for r in assay],[3,4])
        self.assertEqual([r["batch_source_ref"]["batch_cell"] for r in assay],[3,4])
        self.assertEqual(assay[0]["batch_source_ref"]["row"],5)
        self.assertEqual(assay[0]["result_header_source_ref"]["result_span"],2)
        self.assertEqual(assay[0]["product_header_source_ref"]["row"],3)
        self.assertEqual(assay[0]["batch_product_as_stated"],"Fixture tablet 500 mg")
        self.assertEqual(assay[0]["entity_scope_evidence"]["evidence"]["source_ref"]["product_column"],3)

    def test_development_limits_never_become_approved_specifications(self):
        rows=development([fixture()])
        self.assertTrue(rows)
        self.assertTrue(all(r["comparison"]=="unassessed" and r["lower"] is None and r["upper"] is None for r in rows))
        self.assertTrue(all(r["reason"]=="development_comparison_not_release_specification" for r in rows))
        self.assertEqual(rows[0]["criterion"],"95.0 – 105.0 %")

    def test_multivalue_results_are_kept_raw_without_assigning_times(self):
        rows=development([fixture()])
        dissolution=[r for r in rows if r["test"]=="Dissolution"]
        self.assertEqual([r["result"] for r in dissolution],["78.0% 98.0%","87.0% 101.0%"])
        self.assertTrue(all(r["value"] is None and r["comparison"]=="unassessed" for r in dissolution))
        self.assertTrue(all("timepoint" not in r for r in dissolution))

    def test_blank_and_zero_remain_distinct(self):
        rows=[r for r in development([fixture()]) if r["test"]=="Water"]
        self.assertEqual([(r["result"],r["value"]) for r in rows],[("0%",0.0),("",None)])

    def test_headers_do_not_cross_page_document_or_table_boundaries(self):
        for field,value in [("page",29),("table",3)]:
            source=fixture()
            for row in source["source_units"][5:]:row["source_ref"][field]=value
            self.assertEqual(development([source]),[])
        left=fixture(document="left");right=fixture(document="right")
        left["source_units"]=left["source_units"][:5];right["source_units"]=right["source_units"][5:]
        self.assertEqual(development([left,right]),[])

    def test_batch_children_must_exactly_cover_parent_without_overlap(self):
        for change in ["span","column","duplicate","bbox"]:
            source=fixture();row=source["source_units"][4]
            if change=="span":row["source_ref"]["grid_cells"][2]["span"]=2
            if change=="column":row["source_ref"]["grid_cells"][3]["column"]=5
            if change=="duplicate":row["text"]=row["text"].replace("REF-002","DEV-001")
            if change=="bbox":row["source_ref"]["cell_bboxes"][3][0]+=10
            self.assertEqual(development([source]),[],change)

    def test_result_row_geometry_must_match_batch_leaf(self):
        for change in ["span","bbox","criterion_bbox"]:
            source=fixture();row=source["source_units"][5]
            if change=="span":row["source_ref"]["grid_cells"][2]["span"]=2
            elif change=="bbox":row["source_ref"]["cell_bboxes"][2][2]-=10
            else:row["source_ref"]["cell_bboxes"][1][0]+=10
            self.assertEqual([r for r in development([source]) if r["test"]=="Assay"],[])

    def test_ambiguous_duplicate_header_and_truncated_rows_are_rejected(self):
        source=fixture();duplicate=deepcopy(source["source_units"][4]);duplicate["source_ref"]["row"]=6
        for row in source["source_units"][5:]:row["source_ref"]["row"]+=1
        source["source_units"].insert(5,duplicate)
        self.assertEqual(development([source]),[])
        source=fixture();source["source_units"][5]["truncated"]=True
        self.assertEqual([r for r in development([source]) if r["test"]=="Assay"],[])

    def test_source_must_explicitly_belong_to_development(self):
        source=fixture();source["code"]="3.2.P.5.1"
        self.assertEqual(development([source]),[])
        source=fixture();source["source_units"][0]["source_ref"].pop("cell_bboxes")
        self.assertEqual(development([source]),[])

    def test_ocr_verification_is_independent_of_observed_numeric_value(self):
        rows=development([fixture(ocr=True)])
        assay=[r for r in rows if r["test"]=="Assay"]
        self.assertEqual([r["value"] for r in assay],[97.9,98.0])
        self.assertTrue(all(r["comparison"]=="unassessed" and r["verification_required"]
                            and r["source_verification"]=="ocr_unverified" for r in rows))

    def test_input_and_original_header_words_stay_unchanged(self):
        source=fixture();original=deepcopy(source)
        rows=development([source])
        self.assertEqual(source,original)
        self.assertEqual(rows[0]["batch_label_as_stated"],"(DEV-001)")
        self.assertEqual(rows[0]["parameter_header_source_ref"]["row"],2)


if __name__=="__main__":unittest.main(verbosity=2)
