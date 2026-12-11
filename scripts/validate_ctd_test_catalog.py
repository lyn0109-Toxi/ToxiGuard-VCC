"""Source-row catalog navigation must preserve evidence and selection IDs."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ctd_test_catalog import build_test_catalog, filter_test_catalog


def record(identifier="a", *, batch="A", result="97.9%", point="", **changes):
    row=dict(id=identifier,metric_id="metric-"+identifier,test="Assay",criterion="95–105%",entity="product",
             unit="%",basis="unspecified",method="HPLC",record_scope="development_batch_comparison",
             record_kind="batch_comparison_observation",document_id="document-sha",document_name="Fixture.pdf",
             location="Page 28, table 58, row 12",batch=batch,result=result,timepoint=point,value=97.9,
             source_ref=dict(format="pdf",page=28,table=58,row=12,result_cell=3 if batch=="A" else 4),
             entity_scope_evidence=dict(evidence=dict(source_ref=dict(format="pdf",page=28,table=58,row=4,product_column=3 if batch=="A" else 4))))
    row.update(changes)
    return row


class CatalogChecks(unittest.TestCase):
    def test_two_batch_leaves_share_one_physical_test_row(self):
        first=record();second=record("b",batch="B",result="98.0%",value=98.0)
        entries=build_test_catalog([first,second])
        self.assertEqual(len(entries),1)
        self.assertEqual(entries[0]["records"],[first,second])
        self.assertTrue(entries[0]["source_namespace_complete"])
        self.assertNotIn("result_cell",entries[0]["source_ref"])
        self.assertEqual(entries[0]["records"][1]["source_ref"]["result_cell"],4)

    def test_duplicate_batch_point_is_a_list_not_a_pivot(self):
        rows=[record("a",point="T0"),record("b",point="T0",result="98.0%"),record("c",point="12M",result="96.0%")]
        entries=build_test_catalog(rows)
        self.assertEqual(len(entries),1)
        self.assertEqual([r["result"] for r in entries[0]["records"]],["97.9%","98.0%","96.0%"])

    def test_zero_blank_nd_dash_and_identical_duplicates_survive(self):
        rows=[record(str(i),result=value,value=None) for i,value in enumerate([0,"","ND","-",None])]
        rows.append(deepcopy(rows[0]))
        entries=build_test_catalog(rows)
        self.assertEqual(len(entries),1)
        self.assertEqual([r["result"] for r in entries[0]["records"]],[0,"","ND","-",None,0])

    def test_namespace_boundaries_never_mix(self):
        for field,value in [("page",29),("table",59),("row",13),("part","other.xml"),("sheet","Other"),("physical_row",17)]:
            other=record("b");other["source_ref"][field]=value
            self.assertEqual(len(build_test_catalog([record(),other])),2,field)
        self.assertEqual(len(build_test_catalog([record(),record("b",document_id="other-document")])),2)

    def test_context_boundaries_never_mix(self):
        for field,value in [("test","Other"),("criterion","NMT 1%"),("entity","substance"),("unit","mg"),
                            ("basis","dry"),("analyte","S"),("strand","AS"),("method","UV"),
                            ("record_scope","release"),("record_kind","timepoint_observation"),
                            ("storage_condition","40C/75%RH"),("qualifier","maximum")]:
            self.assertEqual(len(build_test_catalog([record(),record("b",**{field:value})])),2,field)

    def test_incomplete_provenance_never_joins_another_control(self):
        for field in ["page","table","row","format"]:
            first=record();second=record("b")
            first["source_ref"].pop(field);second["source_ref"].pop(field)
            self.assertEqual(len(build_test_catalog([first,second])),2,field)
        first=record();second=record("b");first.pop("document_id");second.pop("document_id")
        self.assertEqual(len(build_test_catalog([first,second])),2)

    def test_missing_id_and_namespace_still_preserve_repeated_rows(self):
        first=record();first.pop("id");first.pop("metric_id");first["source_ref"]={}
        entries=build_test_catalog([first,deepcopy(first)])
        self.assertEqual(len(entries),2)
        self.assertEqual(sum(len(e["records"]) for e in entries),2)
        self.assertNotEqual(entries[0]["id"],entries[1]["id"])

    def test_complete_identical_rows_without_ids_keep_both_records(self):
        first=record();first.pop("id");first.pop("metric_id")
        entries=build_test_catalog([first,deepcopy(first)])
        self.assertEqual(len(entries),1);self.assertEqual(len(entries[0]["records"]),2)

    def test_ids_do_not_depend_on_result_order_or_filter(self):
        first=record();second=record("b",batch="B",result="98.0%")
        other=record("c",test="Water")
        entries=build_test_catalog([first,second,other]);reverse=build_test_catalog([other,second,first])
        self.assertEqual({e["test"]:e["id"] for e in entries},{e["test"]:e["id"] for e in reverse})
        self.assertEqual(entries[0]["id"],build_test_catalog([second])[0]["id"])
        self.assertEqual(filter_test_catalog(entries,query="assay")[0]["id"],entries[0]["id"])

    def test_verification_is_not_promoted_or_conflated(self):
        first=record();second=record("b",source_verification="ocr_unverified",verification_required=True,comparison="unassessed")
        entries=build_test_catalog([first,second])
        self.assertEqual(len(entries),2)
        self.assertEqual(entries[1]["records"][0]["comparison"],"unassessed")
        self.assertTrue(entries[1]["records"][0]["verification_required"])

    def test_all_entities_and_source_order_are_default(self):
        rows=[record(),record("b",test="Water",entity="unassigned"),record("c",test="Impurity",entity="substance")]
        entries=build_test_catalog(rows)
        self.assertEqual(filter_test_catalog(entries),entries)
        self.assertEqual([e["test"] for e in filter_test_catalog(entries,entity="unassigned")],["Water"])
        self.assertEqual([e["test"] for e in filter_test_catalog(entries,query="fixture")],["Assay","Water","Impurity"])
        self.assertEqual(filter_test_catalog(entries,query="nonexistent"),[])

    def test_word_and_spreadsheet_rows_need_their_own_namespace(self):
        for kind,ref in [("docx",dict(format="docx",table=1,row=2)),("xlsx",dict(format="xlsx",sheet="Results",row=2))]:
            first=record(source_ref=ref);second=record("b",batch="B",source_ref=deepcopy(ref))
            self.assertEqual(len(build_test_catalog([first,second])),1,kind)

    def test_unassigned_filter_retains_missing_and_legacy_scope_without_rewriting_them(self):
        entries=build_test_catalog([record(entity=""),record("b",entity="unspecified")])
        self.assertEqual(len(filter_test_catalog(entries,entity="unassigned")),2)
        self.assertEqual([e['entity'] for e in entries],["","unspecified"])

    def test_no_silent_cap_and_no_input_mutation(self):
        rows=[record(str(i),test="Assay "+str(i)) for i in range(2100)]
        before=deepcopy(rows);entries=build_test_catalog(rows)
        self.assertEqual(len(entries),2100);self.assertEqual(rows,before)
        entries[0]["records"][0]["result"]="changed"
        self.assertEqual(rows,before)


if __name__=="__main__":unittest.main(verbosity=2)
