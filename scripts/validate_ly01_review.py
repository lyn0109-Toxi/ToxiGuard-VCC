"""Optional local end-to-end check using the supplied English LY-01 teaching files."""
import argparse
import json
from pathlib import Path
import sys

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ctd_review_ui import import_documents, STATE_KEY
from ctd_qos_ui import offline_report, review_memo
from document_risk_ui import alert_memo
from validation_excel_import import read_workbook, build_validation_review


def verify(folder, output=None):
    names = ("01_LY-01_CTD.docx", "02_LY-01_CTA.docx", "03_LY-01_Validation.xlsx")
    book = read_workbook((folder/names[2]).read_bytes(), names[2])
    preview = build_validation_review(book)
    assert preview["series_count"] == 5 and preview["usable_points"] == preview["expected_points"] == 35
    sheet_rows = next(s["rows"] for s in book["sheets"] if s["name"] == "Impurity A")
    ql, reporting, rrf, main, level, spec = [sheet_rows[n-1][2]["raw"] for n in (61,62,80,82,83,84)]
    assert (ql,reporting,rrf,main,level,spec) == (0.1,0.2,0.8,1000,0.02,0.2)
    assert abs(reporting / main * 100 - level) < 1e-9
    assert abs(ql / main * 100 - 0.01) < 1e-9
    print("Validation workbook · 35/35 points · reporting 0.02% · individual specification 0.20%")
    records = import_documents([{"name":name, "content":(folder/name).read_bytes()} for name in names])
    assert len(records) == 3 and all(r["result"]["status"] == "ok" for r in records)
    page = AppTest.from_file(str(ROOT/"streamlit_app.py"),default_timeout=120)
    page.query_params.update({"enter":"1", "page":"ctd", "lang":"en"})
    page.session_state[STATE_KEY] = records

    def rerun():
        page.run()
        assert not page.exception, [e.message for e in page.exception]
        return page.session_state["_ctd_analysis_cache"]

    rerun()
    page.toggle(key="basis_open_ctd_review").set_value(True)
    rerun()
    page.selectbox(key="basis_topic_ctd_review_structure").set_value("impurity")
    rerun()
    assert any("Q3B(R2)" in x.value for x in page.markdown)
    next(w for w in page.pills if (w.key or "").startswith("ctd_qos_")).set_value("trends")
    rerun()
    next(w for w in page.select_slider if (w.key or "").startswith("ctd_qos_")).set_value(24.)
    analysis = rerun()
    export = analysis["exports"]["en"]
    snapshot = json.loads(export["json"])
    basis = snapshot["regulatory_crosswalk"]
    assert basis["applicability"] == "unconfirmed"
    assert {"Q3A", "Q3B", "KR-CTA", "US-IND"} <= {s["id"] for s in basis["references"]}
    by_id = {section["id"]:section for section in snapshot["sections"]}
    linked = [by_id[key] for key in basis["body_section_ids"]["impurity"]]
    assert linked and all(s["kind"] == "content" and s["location"] for s in linked)
    print("LY-01 primary locations", [(s["code"],s["location"]) for s in linked][:12])
    review = snapshot["reviewed_stability"]
    pair, links = review["comparison"], review["candidates"]
    plan, = snapshot["protocol_summary"]["documents"]
    assert plan["target_n"] == 36 and plan["allocation"]["planned_period_slots"] == 72
    assert "result cell 3" not in review["source"]
    assert [loc["ref"]["result_cell"] for loc in review["locations"]] == [9, 9]
    assert review["focus"] == 24 and (pair["within"],pair["total"],pair["limit"]) == (14,14,spec)
    assert abs(pair["relative_pct"] - 46.19164619) < 1e-6
    assert [x["batches"] for x in links["cta"]] == [["LY-01-P01"]]
    sheet, = links["method_sheets"]
    assert (sheet["method"],sheet["sheet"],sheet["cell"]) == ("LY-01-M2","Impurity A","B38")
    doc = next(d for d in snapshot["quality_summary"]["documents"] if d["document_id"] == review["document_id"])
    html = offline_report(doc,"en",review)
    screen = "".join(h.proto.body for h in page.get("html"))
    for text in (screen,html,export["memo"]):
        for marker in ("14/14","Month 24","LY-01-M2","Impurity A!B38","The investigational product batch candidate is LY-01-P01."):
            assert marker in text, marker
    assert snapshot["risk_screen"]["ml_available"]
    assert not any("probabilities have not been estimated" in source["excerpt"]
                   for item in snapshot["risk_screen"]["signals"] for source in item["sources"])
    assert snapshot["risk_screen"]["score_type"] == "text_similarity"
    if output:
        output.mkdir(exist_ok=False,parents=True)
        (output/"LY-01_Quality_Review_EN.html").write_text(html,encoding="utf-8")
        (output/"LY-01_Nora_Review_EN.md").write_text(review_memo(review,"en") + alert_memo(snapshot["risk_screen"],"en"),encoding="utf-8")
    print("LY-01 verified · 14/14 · month 24 · LY-01-P01 · Impurity A!B38 · 36 participants / 72 period slots")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("--output",type=Path,help="Optional new directory for the two offline examples")
    args = parser.parse_args()
    verify(args.folder, args.output)
