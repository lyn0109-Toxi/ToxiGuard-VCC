"""Combine source-bound product, control, toxicology and resolution records.

Finding a referenced file in the upload set never verifies its contents or an
issue's closure. Extractors retain their original study and document scopes.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import PurePosixPath
import unicodedata

from ctd_nonclinical import extract_nonclinical_insights
from ctd_quality_insights import extract_quality_insights
from ctd_resolution import extract_resolution_insights
from ctd_metrics import MAX_ENTRIES


def _filename(value) -> str:
    if not isinstance(value, str):
        return ""
    return unicodedata.normalize("NFC", PurePosixPath(value.replace("\\", "/")).name).strip().casefold()


def build_document_intelligence(report: dict, metrics: list[dict]) -> dict:
    quality = extract_quality_insights(report, metrics)
    nonclinical = extract_nonclinical_insights(report.get("sections", []))
    resolution = extract_resolution_insights(report.get("sections", []))
    profile_conflicts, excluded_conflicts = [], []
    for conflict in report.get("conflicts", []):
        candidates = quality.get("identity", {}).get(conflict.get("field"), [])
        keys = {(item.get("document_id"), item.get("location"), item.get("value")) for item in candidates}
        retained = [item for item in conflict.get("evidence", [])
                    if (item.get("document_id"), item.get("location"), item.get("value")) in keys]
        if len({unicodedata.normalize("NFC", str(item.get("value", ""))).strip().casefold() for item in retained}) > 1:
            profile_conflicts.append({**deepcopy(conflict), "evidence": deepcopy(retained),
                                      "values": list(dict.fromkeys(item.get("value", "") for item in retained))})
        else:
            excluded_conflicts.append(conflict.get("id"))
    # Annotate only an exact filename match; do not infer supporting content.
    uploads = report.get("documents", [])
    resolution = deepcopy(resolution)
    for issue in resolution.get("issues", []):
        for link in issue.get("links", []):
            target = _filename(link.get("target")) if link.get("kind") == "document" else ""
            matches = [document for document in uploads if target and _filename(document.get("name")) == target]
            link["matching_upload_ids"] = [document.get("id", document.get("file_id", "")) for document in matches]
            link["match_basis"] = "filename_only" if matches else "not_matched"
            link["verification"] = "unverified"
    controls = quality.get("controls", [])
    studies = nonclinical.get("studies", [])
    issues = resolution.get("issues", [])
    limitations = list(dict.fromkeys(str(item) for bundle in (quality, nonclinical, resolution)
                                    for item in bundle.get("limitations", [])))
    if len(metrics) >= MAX_ENTRIES:
        limitations.append(f"표 결과가 {MAX_ENTRIES}건 표시 상한에 도달했습니다. 문서별로 나눠 추가 결과를 확인하세요.")
    # Capability notes and "nothing identified" notices are not truncation.
    limit_terms = ("bound", "truncat", "partial", "incomplete", "clipped", "상한", "일부", "제한", "불완전")
    scope_limits = [note for note in limitations if any(term in note.casefold() for term in limit_terms)]
    return {"schema_version": 1, "review_status": "unconfirmed", "quality": quality,
            "nonclinical": nonclinical, "resolution": resolution,
            "profile_conflicts": profile_conflicts, "excluded_identity_conflict_ids": excluded_conflicts,
            "counts": {"substance_controls": sum(row.get("entity") == "substance" for row in controls),
                       "product_controls": sum(row.get("entity") == "product" for row in controls),
                       "unassigned_controls": sum(row.get("entity") not in {"substance", "product"} for row in controls),
                       "studies": len(studies), "reported_studies": sum(row.get("status") == "reported" for row in studies),
                       "detailed_study_records": sum(row.get("record_kind") == "detailed_study" for row in studies),
                       "study_summary_records": sum(row.get("record_kind") == "summary_row" for row in studies),
                       "issues": len(issues), "reference_only_issues": sum(row.get("evidence_type") == "reference_only" for row in issues)},
            "limited": bool(report.get("limited") or scope_limits), "limitations": scope_limits,
            "notes": [note for note in limitations if note not in scope_limits]}
