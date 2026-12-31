from __future__ import annotations

from html import escape
from hashlib import sha256
import json
from math import isfinite
from typing import Any

import pandas as pd
import streamlit as st

from validation_visuals import STYLE as VALIDATION_STYLE, render_preparation, render_result_counts


APP_BUILD = "regulatory-basis-2026-12-31.1"


Q14_STATUS_OPTIONS = ["Defined", "Partial", "Gap", "N/A"]

CORRECTION_MODES = ("combined", "dry_purity_and_moisture")
CORRELATION_BASES = ("Unconfirmed", "Reported R²", "Reported r; R² evidence needed")
CALCULATION_INPUT_SUFFIXES = (
    "ref", "unit", "level", "weighed", "purity", "stock", "aliquot", "final", "dilution",
    "correction_mode", "moisture", "source_document", "source_version", "source_location",
    "application_scope", "reference_basis", "correction_basis", "recovery_basis", "correlation_basis",
)
CALCULATION_PROFILE_FIELDS = ("product", "batch", "active_substance", "dosage", "strength", "route", "stage")


def calculation_profile_context(profile: dict[str, Any]) -> dict[str, str]:
    return {field: str(profile.get(field, "")) for field in CALCULATION_PROFILE_FIELDS}


def invalidate_calculation_context(record: dict[str, Any], context: dict[str, str]) -> dict[str, Any]:
    updated = dict(record)
    updated["current_profile_context"] = dict(context)
    if record.get("profile_context") != context:
        updated["prior_profile_context"] = record.get("profile_context", {})
        updated["evidence_status"] = "Unconfirmed"
        updated["profile_context_status"] = "Unconfirmed: product/batch/profile changed since the recorded calculation"
        updated["missing_evidence"] = list(dict.fromkeys([
            *record.get("missing_evidence", []), "reviewer_reconfirmation_after_profile_change",
        ]))
    return updated


def effective_correction_pct(purity_pct: float, moisture_pct: float = 0.0, mode: str = "combined") -> float:
    """Use either a single as-is factor or dry-basis purity with moisture once."""
    if mode not in CORRECTION_MODES:
        raise ValueError("Select a supported correction basis")
    if not isfinite(purity_pct) or purity_pct < 0:
        raise ValueError("Purity / potency must be a finite, nonnegative percentage")
    if mode == "combined":
        # A CoA as-is potency may already incorporate water. A saved moisture
        # value from the other mode must never apply a second correction.
        return purity_pct
    if not isfinite(moisture_pct) or not 0 <= moisture_pct <= 100:
        raise ValueError("Moisture must be between 0 and 100 percent")
    if purity_pct > 100:
        raise ValueError("Dry-basis purity must not exceed 100 percent")
    return purity_pct * (1.0 - moisture_pct / 100.0)


def solution_unit_factor(unit: str) -> float | None:
    """Return ug/mL per declared unit; mass-based/ambiguous units need evidence."""
    normalized = unit.strip().replace("µ", "u").replace("μ", "u").replace(" ", "").lower()
    return {"ug/ml": 1.0, "ng/ml": 0.001, "mg/ml": 1000.0}.get(normalized)


def calculate_preparation_basis(
    reference_conc: float,
    level_pct: float,
    weighed_mg: float,
    purity_pct: float,
    stock_volume_ml: float,
    aliquot_ml: float,
    final_volume_ml: float,
    dilution_factor: float,
    unit: str = "ug/mL",
    correction_mode: str = "combined",
    moisture_pct: float = 0.0,
) -> dict[str, Any]:
    """Wrap the existing formula with dimensional units and correction evidence."""
    from app import calculate_sample_prep

    numeric_inputs = (reference_conc, level_pct, weighed_mg, stock_volume_ml, aliquot_ml, final_volume_ml, dilution_factor)
    if any(not isfinite(value) for value in numeric_inputs):
        raise ValueError("Preparation inputs must be finite")
    if min(reference_conc, level_pct, weighed_mg, aliquot_ml) < 0:
        raise ValueError("Concentration, level, weighed amount, and aliquot must be nonnegative")
    if min(stock_volume_ml, final_volume_ml, dilution_factor) <= 0:
        raise ValueError("Volumes and additional dilution factor must be positive")
    correction = effective_correction_pct(purity_pct, moisture_pct, correction_mode)
    factor = solution_unit_factor(unit)
    canonical_reference = reference_conc * factor if factor is not None else reference_conc
    calculated = dict(calculate_sample_prep(
        canonical_reference, level_pct, weighed_mg, correction,
        stock_volume_ml, aliquot_ml, final_volume_ml, dilution_factor,
    ))
    solution_stock = float(calculated["stock_conc"])
    solution_final = float(calculated["final_conc"])
    if factor is not None:
        for key in ("stock_conc", "final_conc", "target_conc"):
            calculated[key] = float(calculated[key]) / factor
        output_unit = unit
        unit_note = "Solution mass/volume units are converted through ug/mL."
    else:
        calculated.update({
            "target_conc": reference_conc * level_pct / 100.0,
            "diff_pct": None,
            "gate": "Info",
            "message": "Target comparison is unconfirmed: provide a supported solution unit or a product-mass/digestion conversion basis.",
        })
        output_unit = "ug/mL"
        unit_note = "A solution in ug/mL cannot be compared directly with ug/g, unspecified ppm, or an unsupported unit. Record product mass, extraction/digestion volume, and dilution basis."
    correction_formula = "P / 100" if correction_mode == "combined" else "(P / 100) × (1 − water / 100)"
    calculated.update({
        "reference_conc": reference_conc, "unit": unit, "output_unit": output_unit,
        "unit_comparable": factor is not None, "unit_note": unit_note,
        "solution_stock_ug_ml": solution_stock, "solution_final_ug_ml": solution_final,
        "weighed_mg": weighed_mg, "purity_pct": purity_pct,
        "moisture_pct": moisture_pct if correction_mode == "dry_purity_and_moisture" else None,
        "correction_mode": correction_mode, "effective_correction_pct": correction,
        "stock_volume_ml": stock_volume_ml, "aliquot_ml": aliquot_ml,
        "final_volume_ml": final_volume_ml, "dilution_factor": dilution_factor, "level_pct": level_pct,
        "formula": "C_stock [ug/mL] = mass [mg] × 1000 [ug/mg] × f / V_stock [mL]; C_final [ug/mL] = C_stock × V_aliquot [mL] / V_final [mL] / D_additional; f = " + correction_formula,
        "dilution_steps": f"Stock {stock_volume_ml:g} mL → aliquot {aliquot_ml:g} mL / final {final_volume_ml:g} mL → additional dilution ÷ {dilution_factor:g}",
    })
    return calculated


def calculation_evidence_status(record: dict[str, Any]) -> tuple[str, list[str]]:
    required = ("source_document", "source_version", "source_location", "reference_basis", "correction_basis", "application_scope", "recovery_basis")
    missing = [field for field in required if not str(record.get(field, "")).strip()]
    if record.get("correlation_basis") != "Reported R²":
        missing.append("correlation_basis")
    if not record.get("unit_comparable", False):
        missing.append("unit_conversion_basis")
    if record.get("confirmation_requested") == "Reviewer confirmed" and not missing:
        return "Reviewer confirmation recorded", []
    return "Unconfirmed", missing


def calculation_missing_evidence_text(missing: list[str], lang: str = "en") -> str:
    labels = {
        "source_document": ("Source document", "출처 문서"),
        "source_version": ("Version / effective date", "버전 / 시행일"),
        "source_location": ("Page / table / cell", "페이지 / 표 / 셀"),
        "application_scope": ("Applicable product / batch / method", "적용 제품 / 배치 / 시험법"),
        "reference_basis": ("Reference concentration basis", "기준농도 근거"),
        "correction_basis": ("CoA correction basis", "CoA 보정 근거"),
        "recovery_basis": ("Recovery calculation basis", "회수율 계산 근거"),
        "correlation_basis": ("Reported R² evidence", "보고서 R² 근거"),
        "unit_conversion_basis": ("Solution / product-mass unit conversion basis", "용액 / 제품 질량 단위 변환 근거"),
        "reviewer_reconfirmation_after_input_change": ("Confirm again after calculation / source changes", "계산값 / 출처 변경 후 다시 확인"),
        "reviewer_reconfirmation_after_profile_change": ("Confirm applicability after product / batch / profile change", "제품 / 배치 / 프로필 변경 후 적용 근거 다시 확인"),
    }
    return ", ".join(labels.get(field, (field, field))[1 if lang == "ko" else 0] for field in missing)


def calculation_basis_report_frame(records: dict[str, dict[str, Any]]) -> pd.DataFrame:
    fields = {
        "evidence_status": "Source review status", "gate": "Numerical preparation gate",
        "source_document": "Source document", "source_version": "Version / effective date",
        "source_location": "Page / table / cell", "application_scope": "Applicable product / batch / method",
        "reference_basis": "Reference concentration basis", "correction_basis": "CoA / correction evidence",
        "correction_mode": "Correction mode", "purity_pct": "Entered purity / potency (%)",
        "moisture_pct": "Moisture applied (%)", "effective_correction_pct": "Combined correction (%)",
        "weighed_mg": "Weighed amount (mg)", "stock_volume_ml": "Stock volume (mL)",
        "aliquot_ml": "Aliquot (mL)", "final_volume_ml": "Final volume (mL)",
        "dilution_factor": "Additional dilution factor", "formula": "Dimensional formula",
        "dilution_steps": "Dilution steps", "unit_note": "Unit comparison basis",
        "solution_final_ug_ml": "Calculated solution concentration (ug/mL)",
        "recovery_basis": "Recovery calculation basis", "correlation_basis": "Reported correlation expression",
        "linearity_r2": "R² entered in calculation", "missing_evidence": "Missing evidence",
        "profile_context": "Profile at calculation / source review", "current_profile_context": "Current product profile",
        "prior_profile_context": "Prior product profile requiring applicability review", "profile_context_status": "Profile applicability status",
    }
    rows = []
    for record in records.values():
        for key, label in fields.items():
            value = record.get(key)
            if key == "missing_evidence" and isinstance(value, list):
                value = calculation_missing_evidence_text(value) or "None recorded"
            if isinstance(value, dict):
                value = "; ".join(f"{field}: {item or 'Unconfirmed'}" for field, item in value.items())
            if isinstance(value, list):
                value = ", ".join(value) or "None recorded"
            if value is None or value == "":
                value = "Not applied (single combined factor)" if key == "moisture_pct" and record.get("correction_mode") == "combined" else "Unconfirmed / not recorded"
            rows.append({"Test item": record.get("test_item", "Unconfirmed"), "Field": label, "Value": str(value)})
    return pd.DataFrame(rows, columns=["Test item", "Field", "Value"])


Q14_ANALYTICAL_PROCEDURE_CHECKS: list[dict[str, str]] = [
    {
        "Q14 check": "ATP and intended purpose",
        "Status": "Partial",
        "Risk": "High",
        "Problem signal": "The intended purpose, quality attribute, reportable result, range or performance rationale is unclear. A formal ATP document is not universally required.",
        "Evidence to request": "Analytical target profile or equivalent rationale linking CQA, intended purpose, performance criteria, and reportable range.",
        "CTD update": "3.2.P.5.2 / 3.2.P.5.3 / 3.2.P.5.6",
        "Q14 anchor": "Intended purpose and performance criteria guide development; Q14 permits minimal and enhanced approaches.",
    },
    {
        "Q14 check": "Attribute and matrix definition",
        "Status": "Partial",
        "Risk": "High",
        "Problem signal": "API, placebo, excipient, degradation product, dissolution medium, digestion matrix, or trace-level matrix effect is not explicitly covered.",
        "Evidence to request": "Matrix map, specificity/selectivity design, forced degradation or interference justification, and representative sample set.",
        "CTD update": "3.2.P.5.2 / 3.2.P.5.3",
        "Q14 anchor": "Procedure should measure the intended attribute with needed specificity/selectivity.",
    },
    {
        "Q14 check": "Technology and apparatus selection",
        "Status": "Partial",
        "Risk": "Medium",
        "Problem signal": "HPLC/UPLC/ICP/LC-MS/GC-MS/dissolution apparatus was chosen without explaining why it is fit for the product and operating environment.",
        "Evidence to request": "Technology selection rationale, detector sensitivity rationale, apparatus/column/source selection basis, and operating environment assumptions.",
        "CTD update": "3.2.P.2 / 3.2.P.5.2",
        "Q14 anchor": "ATP and operating environment inform technology selection.",
    },
    {
        "Q14 check": "Calibration model and reportable range",
        "Status": "Partial",
        "Risk": "High",
        "Problem signal": "R2 passes but intercept, weighting, low-level range, LOD/LOQ, or range relative to the specification/PDE/AI level is not justified.",
        "Evidence to request": "Calibration model, weighting rationale, intercept assessment, residuals, lower/upper range justification, and LOD/LOQ versus reference level.",
        "CTD update": "3.2.P.5.3 / 3.2.P.5.6",
        "Q14 anchor": "Performance should be shown over the reportable range including calibration model and range limits.",
    },
    {
        "Q14 check": "Critical procedure parameters",
        "Status": "Gap",
        "Risk": "High",
        "Problem signal": "pH, mobile phase, flow, column temperature, extraction, digestion, filter, wavelength, MS transition, or dissolution condition impacts are not ranked.",
        "Evidence to request": "Risk assessment or prior-knowledge table identifying procedure parameters that can impact performance.",
        "CTD update": "3.2.P.5.2 / 3.2.P.5.3",
        "Q14 anchor": "Risk management should identify parameters that can impact procedure performance.",
    },
    {
        "Q14 check": "Robustness and parameter ranges",
        "Status": "Partial",
        "Risk": "High",
        "Problem signal": "Robustness or justified operating conditions are unclear for the intended approach. DoE and MODR are optional enhanced tools.",
        "Evidence to request": "Approach-appropriate robustness evidence, prior knowledge or justified experiments and operating conditions; enhanced DoE/MODR only where chosen.",
        "CTD update": "3.2.P.5.3 / 3.2.P.5.6",
        "Q14 anchor": "Robustness and analytical procedure parameter ranges support procedure understanding.",
    },
    {
        "Q14 check": "Analytical procedure control strategy",
        "Status": "Partial",
        "Risk": "High",
        "Problem signal": "System suitability, SST failure action, solution stability, blank/carryover, integration, sequence, sample hold, or re-injection rules are incomplete.",
        "Evidence to request": "Procedure control strategy covering SST, sample/standard stability, blank controls, carryover, sequence controls, integration, and failure handling.",
        "CTD update": "3.2.P.5.2 / 3.2.P.5.3",
        "Q14 anchor": "Procedure control strategy should maintain performance in routine use.",
    },
    {
        "Q14 check": "Established conditions and lifecycle change",
        "Status": "Gap",
        "Risk": "Medium",
        "Problem signal": "Which method parameters are regulatory commitments, which are operational ranges, and what change category applies are not defined.",
        "Evidence to request": "Applicable lifecycle change rationale, comparability expectation and revalidation trigger; EC/PAR/MODR where used, not as universal requirements.",
        "CTD update": "3.2.P.5.2 / 3.2.P.5.3 / lifecycle management",
        "Q14 anchor": "Enhanced understanding can support ECs and lifecycle change management.",
    },
    {
        "Q14 check": "Transfer and comparability strategy",
        "Status": "Partial",
        "Risk": "Medium",
        "Problem signal": "Method transfer depends only on acceptance criteria without representative samples, reference materials, or comparability logic.",
        "Evidence to request": "Transfer protocol, representative samples/reference materials, affected performance characteristics, and comparability criteria.",
        "CTD update": "3.2.P.5.3 / site transfer package",
        "Q14 anchor": "Changes and transfers should evaluate affected performance characteristics and comparability.",
    },
]


ELEMENTAL_IMPURITY_ELEMENTS: list[dict[str, Any]] = [
    {"Element": "As", "Class": "Class 1", "Scope": "Core 7", "Oral PDE (ug/day)": 15.0, "Parenteral PDE (ug/day)": 15.0, "Inhalation PDE (ug/day)": 2.0, "Risk question": "Toxic element; evaluate all potential API, excipient, equipment, water, and container sources."},
    {"Element": "Cd", "Class": "Class 1", "Scope": "Core 7", "Oral PDE (ug/day)": 5.0, "Parenteral PDE (ug/day)": 2.0, "Inhalation PDE (ug/day)": 3.0, "Risk question": "Toxic element; evaluate all potential API, excipient, equipment, water, and container sources."},
    {"Element": "Hg", "Class": "Class 1", "Scope": "Core 7", "Oral PDE (ug/day)": 30.0, "Parenteral PDE (ug/day)": 3.0, "Inhalation PDE (ug/day)": 1.0, "Risk question": "Toxic element; evaluate all potential API, excipient, equipment, water, and container sources."},
    {"Element": "Pb", "Class": "Class 1", "Scope": "Core 7", "Oral PDE (ug/day)": 5.0, "Parenteral PDE (ug/day)": 5.0, "Inhalation PDE (ug/day)": 5.0, "Risk question": "Toxic element; evaluate all potential API, excipient, equipment, water, and container sources."},
    {"Element": "Co", "Class": "Class 2A", "Scope": "Core 7", "Oral PDE (ug/day)": 50.0, "Parenteral PDE (ug/day)": 5.0, "Inhalation PDE (ug/day)": 3.0, "Risk question": "Naturally occurring or process-related risk; usually included in broad Q3D screening."},
    {"Element": "Ni", "Class": "Class 2A", "Scope": "Core 7", "Oral PDE (ug/day)": 200.0, "Parenteral PDE (ug/day)": 20.0, "Inhalation PDE (ug/day)": 6.0, "Risk question": "Catalyst, stainless steel, or excipient/source risk; usually included in broad Q3D screening."},
    {"Element": "V", "Class": "Class 2A", "Scope": "Core 7", "Oral PDE (ug/day)": 100.0, "Parenteral PDE (ug/day)": 10.0, "Inhalation PDE (ug/day)": 1.0, "Risk question": "Naturally occurring or catalyst/source risk; usually included in broad Q3D screening."},
    {"Element": "Ag", "Class": "Class 2B", "Scope": "Full 24", "Oral PDE (ug/day)": 150.0, "Parenteral PDE (ug/day)": 15.0, "Inhalation PDE (ug/day)": 7.0, "Risk question": "Assess if intentionally added, catalyst-related, or source-specific risk is present."},
    {"Element": "Au", "Class": "Class 2B", "Scope": "Full 24", "Oral PDE (ug/day)": 300.0, "Parenteral PDE (ug/day)": 300.0, "Inhalation PDE (ug/day)": 3.0, "Risk question": "Assess if intentionally added, catalyst-related, or source-specific risk is present."},
    {"Element": "Ir", "Class": "Class 2B", "Scope": "Full 24", "Oral PDE (ug/day)": 100.0, "Parenteral PDE (ug/day)": 10.0, "Inhalation PDE (ug/day)": 1.0, "Risk question": "Assess if intentionally added, catalyst-related, or source-specific risk is present."},
    {"Element": "Os", "Class": "Class 2B", "Scope": "Full 24", "Oral PDE (ug/day)": 100.0, "Parenteral PDE (ug/day)": 10.0, "Inhalation PDE (ug/day)": 1.0, "Risk question": "Assess if intentionally added, catalyst-related, or source-specific risk is present."},
    {"Element": "Pd", "Class": "Class 2B", "Scope": "Full 24", "Oral PDE (ug/day)": 100.0, "Parenteral PDE (ug/day)": 10.0, "Inhalation PDE (ug/day)": 1.0, "Risk question": "Assess if intentionally added, catalyst-related, or source-specific risk is present."},
    {"Element": "Pt", "Class": "Class 2B", "Scope": "Full 24", "Oral PDE (ug/day)": 100.0, "Parenteral PDE (ug/day)": 10.0, "Inhalation PDE (ug/day)": 1.0, "Risk question": "Assess if intentionally added, catalyst-related, or source-specific risk is present."},
    {"Element": "Rh", "Class": "Class 2B", "Scope": "Full 24", "Oral PDE (ug/day)": 100.0, "Parenteral PDE (ug/day)": 10.0, "Inhalation PDE (ug/day)": 1.0, "Risk question": "Assess if intentionally added, catalyst-related, or source-specific risk is present."},
    {"Element": "Ru", "Class": "Class 2B", "Scope": "Full 24", "Oral PDE (ug/day)": 100.0, "Parenteral PDE (ug/day)": 10.0, "Inhalation PDE (ug/day)": 1.0, "Risk question": "Assess if intentionally added, catalyst-related, or source-specific risk is present."},
    {"Element": "Se", "Class": "Class 2B", "Scope": "Full 24", "Oral PDE (ug/day)": 150.0, "Parenteral PDE (ug/day)": 80.0, "Inhalation PDE (ug/day)": 130.0, "Risk question": "Assess if intentionally added, catalyst-related, or source-specific risk is present."},
    {"Element": "Tl", "Class": "Class 2B", "Scope": "Full 24", "Oral PDE (ug/day)": 8.0, "Parenteral PDE (ug/day)": 8.0, "Inhalation PDE (ug/day)": 8.0, "Risk question": "Assess if intentionally added, catalyst-related, or source-specific risk is present."},
    {"Element": "Ba", "Class": "Class 3", "Scope": "Full 24", "Oral PDE (ug/day)": 1400.0, "Parenteral PDE (ug/day)": 700.0, "Inhalation PDE (ug/day)": 300.0, "Risk question": "Lower oral toxicity class; evaluate route and formulation/source-specific risk."},
    {"Element": "Cr", "Class": "Class 3", "Scope": "Full 24", "Oral PDE (ug/day)": 11000.0, "Parenteral PDE (ug/day)": 1100.0, "Inhalation PDE (ug/day)": 3.0, "Risk question": "Lower oral toxicity class; evaluate route and formulation/source-specific risk."},
    {"Element": "Cu", "Class": "Class 3", "Scope": "Full 24", "Oral PDE (ug/day)": 3000.0, "Parenteral PDE (ug/day)": 300.0, "Inhalation PDE (ug/day)": 30.0, "Risk question": "Lower oral toxicity class; evaluate route and formulation/source-specific risk."},
    {"Element": "Li", "Class": "Class 3", "Scope": "Full 24", "Oral PDE (ug/day)": 550.0, "Parenteral PDE (ug/day)": 250.0, "Inhalation PDE (ug/day)": 25.0, "Risk question": "Lower oral toxicity class; evaluate route and formulation/source-specific risk."},
    {"Element": "Mo", "Class": "Class 3", "Scope": "Full 24", "Oral PDE (ug/day)": 3000.0, "Parenteral PDE (ug/day)": 1500.0, "Inhalation PDE (ug/day)": 10.0, "Risk question": "Lower oral toxicity class; evaluate route and formulation/source-specific risk."},
    {"Element": "Sb", "Class": "Class 3", "Scope": "Full 24", "Oral PDE (ug/day)": 1200.0, "Parenteral PDE (ug/day)": 90.0, "Inhalation PDE (ug/day)": 20.0, "Risk question": "Lower oral toxicity class; evaluate route and formulation/source-specific risk."},
    {"Element": "Sn", "Class": "Class 3", "Scope": "Full 24", "Oral PDE (ug/day)": 6000.0, "Parenteral PDE (ug/day)": 600.0, "Inhalation PDE (ug/day)": 60.0, "Risk question": "Lower oral toxicity class; evaluate route and formulation/source-specific risk."},
]


Q3D_ROUTE_COLUMNS = {
    "Oral": "Oral PDE (ug/day)",
    "Parenteral": "Parenteral PDE (ug/day)",
    "Inhalation": "Inhalation PDE (ug/day)",
}


def _route_pde(item: dict[str, Any], route: str) -> float:
    if route not in Q3D_ROUTE_COLUMNS or Q3D_ROUTE_COLUMNS[route] not in item:
        raise ValueError("No verified Q3D PDE for this route")
    return float(item[Q3D_ROUTE_COLUMNS[route]])


def q3d_candidates(route: str) -> set[str]:
    """Q3D(R2) Table 5.1, non-intentionally-added elements for risk assessment."""
    if route not in Q3D_ROUTE_COLUMNS:
        raise ValueError("Unsupported route")
    elements = {"As", "Cd", "Hg", "Pb", "Co", "Ni", "V"}
    if route in ("Parenteral", "Inhalation"):
        elements.update(("Li", "Sb", "Cu"))
    if route == "Inhalation":
        elements.update(("Ba", "Mo", "Sn", "Cr"))
    return elements


def elemental_scope_frame(scope: str = "core7", route: str = "Oral") -> pd.DataFrame:
    if scope not in ("core7", "full24"):
        raise ValueError("Unsupported Q3D scope")
    candidates = q3d_candidates(route)
    full_scope = scope == "full24"
    rows: list[dict[str, Any]] = []
    for item in ELEMENTAL_IMPURITY_ELEMENTS:
        include = full_scope or item["Element"] in candidates
        route_pde = _route_pde(item, route)
        rows.append(
            {
                "Include": include,
                "Intentionally added": False,
                "Element": item["Element"],
                "ICH Q3D class": item["Class"],
                "Default scope": "Table 5.1" if item["Element"] in candidates else "Source review",
                "Source / risk question": item["Risk question"],
                "Route": route,
                "Route PDE entered (ug/day)": route_pde,
                "Control target / J-value note": "Q3D Table A.2.1 default; edit if product-specific route/PDE justification applies",
                "LOQ / target (%)": 10.0 if include else 0.0,
                "Spike recovery (%)": 92.0 if include else 0.0,
                "Precision RSD (%)": 12.0 if include else 0.0,
                "Note": "Q3D risk assessment + method validation raw data required" if include else "Add if product/source risk applies",
            }
        )
    return pd.DataFrame(rows)


def pde_concentration_limits(pde_ug_day: float, daily_intake_g_day: float) -> dict[str, float | None]:
    if not (isfinite(pde_ug_day) and isfinite(daily_intake_g_day)) or pde_ug_day <= 0 or daily_intake_g_day <= 0:
        return {
            "permitted_conc_ug_g": None,
            "control_threshold_ug_day": None,
            "control_threshold_conc_ug_g": None,
        }
    permitted = pde_ug_day / daily_intake_g_day
    control_ug_day = pde_ug_day * 0.30
    return {
        "permitted_conc_ug_g": permitted,
        "control_threshold_ug_day": control_ug_day,
        "control_threshold_conc_ug_g": control_ug_day / daily_intake_g_day,
    }


def apply_q3d_pde_limits(frame: pd.DataFrame, daily_intake_g_day: float) -> pd.DataFrame:
    calculated = frame.copy()
    pde = pd.to_numeric(calculated["Route PDE entered (ug/day)"], errors="coerce")
    loq_pct = pd.to_numeric(calculated["LOQ / target (%)"], errors="coerce")
    valid = calculated["Route"].isin(Q3D_ROUTE_COLUMNS)
    pde = pde.where(valid & (pde > 0) & (pde < float("inf")))
    loq_pct = loq_pct.where((loq_pct > 0) & (loq_pct < float("inf")))
    if isfinite(daily_intake_g_day) and daily_intake_g_day > 0:
        calculated["Permitted concentration (ug/g)"] = pde / daily_intake_g_day
        calculated["Control threshold 30% PDE (ug/day)"] = pde * 0.30
        calculated["Control threshold concentration (ug/g)"] = (pde * 0.30) / daily_intake_g_day
        calculated["Calculated LOQ vs control threshold (ug/g)"] = calculated["Control threshold concentration (ug/g)"] * loq_pct / 100
    else:
        calculated["Permitted concentration (ug/g)"] = None
        calculated["Control threshold 30% PDE (ug/day)"] = None
        calculated["Control threshold concentration (ug/g)"] = None
        calculated["Calculated LOQ vs control threshold (ug/g)"] = None
    return calculated


def _tdi_percent(tdi_ug_day: float | None, mdd_mg_day: float) -> float | None:
    if tdi_ug_day is None or tdi_ug_day <= 0 or mdd_mg_day <= 0:
        return None
    return tdi_ug_day / (mdd_mg_day * 10.0)


def _lower_percent(percent_limit: float, tdi_ug_day: float | None, mdd_mg_day: float) -> tuple[float, str]:
    tdi_pct = _tdi_percent(tdi_ug_day, mdd_mg_day)
    if tdi_pct is None or percent_limit <= tdi_pct:
        return percent_limit, f"{percent_limit:g}%"
    return tdi_pct, f"{tdi_ug_day:g} ug/day TDI"


def _check_impurity_inputs(mdd, exposure, concentration):
    if not all(isfinite(x) for x in (mdd, exposure, concentration)) or mdd <= 0 or concentration <= 0 or exposure < 0:
        raise ValueError("Positive daily dose and concentration and nonnegative intake required")


def q3a_threshold_frame(mdd_mg_day: float, impurity_pde_ug_day: float, sample_conc_mg_ml: float) -> pd.DataFrame:
    """Q3A(R2), Attachment 1. Organic impurities in a new chemical drug substance."""
    _check_impurity_inputs(mdd_mg_day, impurity_pde_ug_day, sample_conc_mg_ml)
    if mdd_mg_day <= 2000:
        levels = [(0.05, "0.05%"), _lower_percent(0.10, 1000, mdd_mg_day),
                  _lower_percent(0.15, 1000, mdd_mg_day)]
    else:
        levels = [(0.03, "0.03%"), (0.05, "0.05%"), (0.05, "0.05%")]
    rows = [{"Threshold": name, "Limit (%)": value, "Basis": "ICH Q3A(R2) Attachment 1 · " + basis,
             "Gate": "Info"} for name, (value, basis) in zip(("Reporting", "Identification", "Qualification"), levels)]
    return _impurity_frame(rows, mdd_mg_day, impurity_pde_ug_day, sample_conc_mg_ml)


def q3b_threshold_frame(mdd_mg_day: float, impurity_pde_ug_day: float, sample_conc_mg_ml: float) -> pd.DataFrame:
    """Q3B(R2), Attachment 1. Degradation products in a new chemical drug product."""
    _check_impurity_inputs(mdd_mg_day, impurity_pde_ug_day, sample_conc_mg_ml)
    rows: list[dict[str, Any]] = []

    reporting_pct = 0.1 if mdd_mg_day <= 1000 else 0.05
    rows.append({"Threshold": "Reporting", "Limit (%)": reporting_pct, "Basis": "ICH Q3B(R2): <=1 g 0.1%; >1 g 0.05%", "Gate": "Info"})

    if mdd_mg_day < 1:
        identification_pct, identification_basis = _lower_percent(1.0, 5.0, mdd_mg_day)
    elif mdd_mg_day <= 10:
        identification_pct, identification_basis = _lower_percent(0.5, 20.0, mdd_mg_day)
    elif mdd_mg_day <= 2000:
        identification_pct, identification_basis = _lower_percent(0.2, 2000.0, mdd_mg_day)
    else:
        identification_pct, identification_basis = 0.10, "0.10%"
    rows.append({"Threshold": "Identification", "Limit (%)": identification_pct, "Basis": f"ICH Q3B(R2): {identification_basis}", "Gate": "Info"})

    if mdd_mg_day < 10:
        qualification_pct, qualification_basis = _lower_percent(1.0, 50.0, mdd_mg_day)
    elif mdd_mg_day <= 100:
        qualification_pct, qualification_basis = _lower_percent(0.5, 200.0, mdd_mg_day)
    elif mdd_mg_day <= 2000:
        qualification_pct, qualification_basis = _lower_percent(0.2, 3000.0, mdd_mg_day)
    else:
        qualification_pct, qualification_basis = 0.15, "0.15%"
    rows.append({"Threshold": "Qualification", "Limit (%)": qualification_pct, "Basis": f"ICH Q3B(R2): {qualification_basis}", "Gate": "Info"})

    return _impurity_frame(rows, mdd_mg_day, impurity_pde_ug_day, sample_conc_mg_ml)


def _impurity_frame(rows, mdd_mg_day, impurity_pde_ug_day, sample_conc_mg_ml):
    # Keep the entered toxicology value separate even when it exceeds qualification.
    pde_pct = _tdi_percent(impurity_pde_ug_day, mdd_mg_day)
    if pde_pct is not None:
        rows.append({"Threshold": "Product-specific PDE/TDI", "Limit (%)": pde_pct, "Basis": f"Entered PDE/TDI {impurity_pde_ug_day:g} ug/day", "Gate": "Info"})
    frame = pd.DataFrame(rows)
    frame["Method concentration (ug/mL)"] = sample_conc_mg_ml * 10.0 * frame["Limit (%)"]
    return frame


def compare_impurity_ql(ql, reporting, source):
    """Q2(R2) 3.2.3.5. Both numbers must use % of drug substance."""
    if not str(source or "").strip() or not all(v is not None and isfinite(v) and v > 0 for v in (ql, reporting)):
        return "pending"
    return "above" if ql > reporting else "within"


PROFILES: list[dict[str, Any]] = [
    {
        "key": "assay",
        "ko": "함량",
        "en": "Assay",
        "tone": "#2867b2",
        "icon": "vial",
        "purpose": "API potency/water correction, label claim, and 100% reference concentration alignment.",
        "focus": "Prepare around the 100% label-claim concentration. Apply actual weighing, purity/water correction, stock volume, aliquot, final volume, and additional dilution.",
        "basis": "ICH Q2(R2), ICH Q14, ICH Q6A",
        "ctd": "3.2.P.5.2 / 3.2.P.5.3 / 3.2.P.5.6",
        "m14": "ICH M14 is not the analytical validation acceptance basis. Use it only as a safety-evidence traceability prompt when exposure or real-world safety interpretation is discussed.",
        "prep": [2.5, "ug/mL", 100.0, 25.0, 99.8, 100.0, 1.0, 50.0, 2.0],
        "lod": [0.05, 0.15, 0.9992, 12450.0, 240.0, 31125.0, 1867.5, 80.0],
        "rows": [
            ["Specificity interference", 0.12, "% of assay response", "lte", None, 0.2, "Blank/placebo/API impurity interference at assay retention time"],
            ["Linearity R2", 0.9992, "", "gte", 0.999, None, "Check intercept even when R2 passes"],
            ["Accuracy mean recovery", 99.1, "%", "between", 98.0, 102.0, "Usually evaluated around 80/100/120% assay levels"],
            ["Repeatability RSD", 1.1, "%", "lte", None, 2.0, "Six independent sample preparations"],
            ["Intermediate precision RSD", 1.8, "%", "lte", None, 2.0, "Different day, analyst, instrument, or column lot"],
            ["Robustness assay shift", 1.2, "%", "lte", None, 2.0, "Flow, wavelength, column temperature, mobile phase pH/composition"],
        ],
    },
    {
        "key": "related_substances",
        "ko": "유연물질",
        "en": "Related substances",
        "tone": "#b57900",
        "icon": "impurity",
        "purpose": "Control specified, unspecified, and degradation impurities against reporting, identification, and qualification thresholds.",
        "focus": "Reference concentration should match the impurity reporting or specification level, not only the assay 100% level. Low-level spike preparation and LOQ support are critical.",
        "basis": "ICH Q2(R2), ICH Q14, ICH Q3A(R2), ICH Q3B(R2)",
        "ctd": "3.2.S.3.2 / 3.2.S.4 · 3.2.P.5.2 / 3.2.P.5.3 / 3.2.P.5.5 / 3.2.P.5.6",
        "m14": "ICH M14 can support safety question framing if impurity exposure is connected to post-market or real-world safety evidence, but it does not replace impurity qualification or analytical validation rules.",
        "prep": [0.5, "ug/mL", 100.0, 5.0, 98.5, 100.0, 1.0, 100.0, 1.0],
        "lod": [0.01, 0.03, 0.9985, 9800.0, 68.0, 4900.0, 294.0, 50.0],
        "rows": [
            ["Critical pair resolution", 1.8, "Rs", "gte", 1.5, None, "API impurity, degradant, placebo, and nearest peak separation"],
            ["Linearity R2", 0.9985, "", "gte", 0.995, None, "LOQ to at least 120-150% of specification or reporting level"],
            ["LOQ precision RSD", 8.5, "%", "lte", None, 10.0, "Low-level repeat injections or preparations at LOQ"],
            ["Accuracy at threshold level", 92.0, "%", "between", 80.0, 120.0, "Recovery at reporting/identification/specification levels"],
            ["Repeatability RSD", 6.2, "%", "lte", None, 10.0, "Independent impurity sample preparations"],
            ["Forced degradation mass balance", 97.0, "%", "between", 95.0, 105.0, "Supports specificity and stability-indicating claim"],
        ],
    },
    {
        "key": "dissolution",
        "ko": "용출",
        "en": "Dissolution",
        "tone": "#087f86",
        "icon": "dissolution",
        "purpose": "Confirm the method can measure release performance and discriminate formulation or process changes.",
        "focus": "Reference concentration should reflect nominal concentration after complete dissolution or profile timepoint quantitation. Filter, medium, sink condition, and dilution scheme must be traceable.",
        "basis": "ICH Q2(R2), ICH Q14, ICH Q6A",
        "ctd": "3.2.P.2 / 3.2.P.5.2 / 3.2.P.5.3 / 3.2.P.5.6",
        "m14": "ICH M14 may help connect dissolution performance to clinical or real-world safety/effectiveness questions, but method validation is still judged by analytical and product-performance evidence.",
        "prep": [20.0, "ug/mL", 100.0, 20.0, 99.0, 100.0, 5.0, 50.0, 9.9],
        "lod": [0.2, 0.6, 0.9990, 8700.0, 320.0, 174000.0, 5220.0, 20.0],
        "rows": [
            ["Filter compatibility recovery", 99.0, "%", "between", 98.0, 102.0, "Filtered vs centrifuged or unfiltered reference solution"],
            ["Linearity R2", 0.9990, "", "gte", 0.995, None, "Range should cover early and late timepoint concentrations"],
            ["Accuracy mean recovery", 101.5, "%", "between", 95.0, 105.0, "Spike/recovery in dissolution medium"],
            ["Repeatability profile RSD", 4.2, "%", "lte", None, 5.0, "Typically stricter at later timepoints; early low release may justify wider review"],
            ["Intermediate precision mean difference", 6.5, "%", "lte", None, 10.0, "Different analyst/day/apparatus"],
            ["Discriminatory power", 1.0, "rank-order flag", "gte", 1.0, None, "Method should detect meaningful formulation or process change"],
        ],
    },
    {
        "key": "elemental_impurities",
        "ko": "금속불순물",
        "en": "Elemental impurities",
        "tone": "#2f7d46",
        "icon": "atom",
        "purpose": "Connect ICP method capability, PDE/control threshold, and product-specific risk assessment.",
        "focus": "Reference concentration should be connected to permitted daily exposure, maximum daily dose, and J/control threshold. Acid digestion and matrix spike recovery are central.",
        "basis": "ICH Q2(R2), ICH Q14, ICH Q3D(R2)",
        "ctd": "3.2.P.5.2 / 3.2.P.5.3 / 3.2.P.5.5 / 3.2.P.5.6",
        "m14": "ICH M14 can frame safety follow-up if elemental exposure is interpreted with real-world safety data. The CMC control decision remains anchored to Q3D and validated method capability.",
        "prep": [0.3, "ug/g or ppm", 100.0, 500.0, 100.0, 50.0, 1.0, 100.0, 333.3333],
        "lod": [0.01, 0.03, 0.9991, 6200.0, 8.0, 1860.0, 186.0, 30.0],
        "rows": [
            ["LOQ / control threshold", 10.0, "%", "lte", None, 30.0, "LOQ should be meaningfully below the J/control threshold"],
            ["Calibration R2", 0.9991, "", "gte", 0.995, None, "Matrix-matched or appropriately corrected calibration"],
            ["Spike recovery", 92.0, "%", "between", 70.0, 150.0, "Matrix spike recovery across representative elements"],
            ["Repeatability RSD", 12.0, "%", "lte", None, 20.0, "Independent digestions or preparations"],
            ["Intermediate precision RSD", 18.0, "%", "lte", None, 25.0, "Different day, analyst, instrument tune, or digestion batch"],
            ["Blank contribution", 12.0, "% of LOQ response", "lte", None, 20.0, "Reagent, vessel, and digestion blank control"],
        ],
    },
    {
        "key": "nitrosamines",
        "ko": "니트로사민",
        "en": "Nitrosamines",
        "tone": "#c45b1d",
        "icon": "molecule",
        "purpose": "Verify highly sensitive trace-level method performance against acceptable intake and product-specific nitrosamine risk.",
        "focus": "Reference concentration should be derived from acceptable intake, maximum daily dose, and sample concentration. Matrix effects, carryover, and isotope/internal standard performance are critical.",
        "basis": "ICH Q2(R2), ICH Q14, ICH M7(R2), health authority nitrosamine guidance",
        "ctd": "3.2.P.5.2 / 3.2.P.5.3 / 3.2.P.5.5 / 3.2.P.5.6",
        "m14": "ICH M14 is useful only as a safety-evidence connection layer when nitrosamine findings must be interpreted against real-world exposure or safety questions; it is not the CMC method validation rule.",
        "prep": [0.03, "ng/mL", 100.0, 100.0, 100.0, 100.0, 1.0, 100.0, 333.3333],
        "lod": [0.001, 0.003, 0.9988, 42000.0, 18.0, 1260.0, 126.0, 10.0],
        "rows": [
            ["Matrix interference at RT", 8.0, "% of LOQ response", "lte", None, 20.0, "Blank, placebo, API, excipient, and extraction solvent selectivity"],
            ["LOQ / acceptable intake level", 10.0, "%", "lte", None, 30.0, "Confirm LOQ is below the concentration derived from AI and maximum daily dose"],
            ["Linearity R2", 0.9988, "", "gte", 0.995, None, "Low ng/mL range; check intercept and weighting model"],
            ["Accuracy mean recovery", 88.0, "%", "between", 70.0, 130.0, "Evaluate near LOQ, AI-derived level, and upper validation level"],
            ["Precision RSD", 14.0, "%", "lte", None, 20.0, "Independent extraction and injection sequence"],
            ["Carryover after high standard", 6.0, "% of LOQ response", "lte", None, 20.0, "Critical for trace nitrosamine LC-MS/GC-MS methods"],
        ],
    },
]


ICONS = {
    "vial": '<path d="M9 2.8h6"/><path d="M10 2.8v5.5l-4.1 7.4A3.8 3.8 0 0 0 9.2 21h5.6a3.8 3.8 0 0 0 3.3-5.3L14 8.3V2.8"/><path d="M8 15h8"/>',
    "impurity": '<circle cx="7" cy="8" r="3"/><circle cx="16.5" cy="6.5" r="2.4"/><circle cx="15" cy="16" r="3.2"/><path d="m9.7 8.8 3.9 1.7"/><path d="m15.7 8.8-.4 3.9"/><path d="M7.8 10.8l4.6 3.4"/>',
    "dissolution": '<path d="M5 7h14"/><path d="M7 7v7.5A4.8 4.8 0 0 0 11.8 19h.4A4.8 4.8 0 0 0 17 14.5V7"/><path d="M8 13c1.2-1 2.5-1 3.8 0s2.7 1 4.2 0"/><path d="M10 3h4"/>',
    "atom": '<circle cx="12" cy="12" r="1.7"/><ellipse cx="12" cy="12" rx="8.5" ry="3.4"/><ellipse cx="12" cy="12" rx="8.5" ry="3.4" transform="rotate(60 12 12)"/><ellipse cx="12" cy="12" rx="8.5" ry="3.4" transform="rotate(120 12 12)"/>',
    "molecule": '<circle cx="5.8" cy="12" r="2.8"/><circle cx="15.8" cy="6.5" r="2.5"/><circle cx="17.6" cy="17.2" r="3"/><path d="m8.2 10.6 5.5-3"/><path d="m8.4 13.3 6.4 2.7"/><path d="M16.2 9.1l1 5.1"/>',
}


def _label(profile: dict[str, Any], lang: str) -> str:
    return str(profile["en"] if lang == "en" else profile["ko"])


def _rows(profile: dict[str, Any]) -> pd.DataFrame:
    return pd.DataFrame(profile["rows"], columns=["Item", "Result", "Unit", "Rule", "Lower", "Upper", "Note"])


def q14_problem_frame(test_item: str = "Analytical procedure") -> pd.DataFrame:
    frame = pd.DataFrame(Q14_ANALYTICAL_PROCEDURE_CHECKS)
    frame.insert(0, "Test item", test_item)
    for field in ("Source document", "Source version", "Source location", "Application scope", "Evidence reviewer", "Evidence fingerprint"):
        frame[field] = ""
    frame["Evidence status"] = "Unconfirmed"
    return frame


def q14_evidence_fingerprint(row: pd.Series) -> str:
    fields = ("Test item", "Q14 check", "Status", "Risk", "Problem signal", "Evidence to request", "CTD update", "Q14 anchor", "Source document", "Source version", "Source location", "Application scope", "Evidence reviewer")
    values = {field: str(row.get(field, "")).strip() for field in fields}
    return sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


def evaluate_q14_problem(row: pd.Series) -> str:
    """Compatibility gate values; Defined describes input, not verified evidence."""
    status = str(row.get("Status", "")).strip()
    risk = str(row.get("Risk", "")).strip()
    if status == "Defined":
        required = ("Source document", "Source version", "Source location", "Application scope", "Evidence reviewer")
        verified = row.get("Evidence status") == "Reviewer confirmed" and all(str(row.get(field, "")).strip() and not pd.isna(row.get(field)) for field in required)
        return "Pass" if verified and row.get("Evidence fingerprint") == q14_evidence_fingerprint(row) else "Review"
    if status == "N/A":
        return "Info"
    if status in {"Gap", "Partial"}:
        return "Review"
    if risk in {"High", "Medium"}:
        return "Review"
    return "Info"


def _profile(key: str) -> dict[str, Any]:
    return next((profile for profile in PROFILES if profile["key"] == key), PROFILES[0])


def _ensure_tables() -> dict[str, pd.DataFrame]:
    if "validation_ext_tables" not in st.session_state:
        st.session_state.validation_ext_tables = {profile["key"]: _rows(profile) for profile in PROFILES}
    for profile in PROFILES:
        st.session_state.validation_ext_tables.setdefault(profile["key"], _rows(profile))
    return st.session_state.validation_ext_tables


def _ensure_q14_tables() -> dict[str, pd.DataFrame]:
    if "q14_development_tables" not in st.session_state:
        st.session_state.q14_development_tables = {
            profile["key"]: q14_problem_frame(_label(profile, "en")) for profile in PROFILES
        }
    for profile in PROFILES:
        st.session_state.q14_development_tables.setdefault(profile["key"], q14_problem_frame(_label(profile, "en")))
        frame = st.session_state.q14_development_tables[profile["key"]]
        for field in ("Source document", "Source version", "Source location", "Application scope", "Evidence reviewer", "Evidence fingerprint", "Evidence status"):
            if field not in frame:
                frame[field] = "Unconfirmed" if field == "Evidence status" else ""
    return st.session_state.q14_development_tables


def _element_gate(row: pd.Series) -> str:
    route = row.get("Route")
    if route not in Q3D_ROUTE_COLUMNS:
        return "Review"
    if not bool(row.get("Include", False)):
        if row.get("Intentionally added") or row.get("Element") in q3d_candidates(route):
            return "Review"
        return "N/A"
    pde = pd.to_numeric(row.get("Route PDE entered (ug/day)"), errors="coerce")
    loq_pct = pd.to_numeric(row.get("LOQ / target (%)"), errors="coerce")
    recovery = pd.to_numeric(row.get("Spike recovery (%)"), errors="coerce")
    rsd = pd.to_numeric(row.get("Precision RSD (%)"), errors="coerce")
    if not all(isfinite(v) for v in (pde, loq_pct, recovery, rsd)) or pde <= 0 or loq_pct <= 0 or rsd < 0:
        return "Review"
    source = next((e for e in ELEMENTAL_IMPURITY_ELEMENTS if e["Element"] == row.get("Element")), None)
    if (not source or pde != _route_pde(source, route)
            or pd.isna(row.get("Permitted concentration (ug/g)"))):
        return "Review"
    if loq_pct > 30:
        return "Review"
    if recovery < 70 or recovery > 150:
        return "Review"
    if rsd > 20:
        return "Review"
    return "Screen only"


def apply_validation_extension(app: Any) -> None:
    # Streamlit reruns the entrypoint in the same imported app module.
    if getattr(app, "_vcc_validation_extension_applied", False):
        return
    app.APP_BUILD = APP_BUILD
    app.COLUMN_KO.update({"Source document": "근거 문서", "Source version": "근거 버전", "Source location": "근거 위치", "Application scope": "적용 범위", "Evidence reviewer": "근거 검토자", "Evidence fingerprint": "근거 입력 스냅샷", "Evidence status": "근거 확인 상태"})
    app.KO_TO_COLUMN.update({value: key for key, value in app.COLUMN_KO.items()})
    app.ICON_SVG.update(ICONS)
    app.TEXT["ko"]["calc_help"] = "ICH Q14 분석법 설정 문제점, 시료 제조 농도, 결과 gate를 시험항목별로 검토합니다."
    app.TEXT["en"]["calc_help"] = "Review ICH Q14 method setup risks, sample preparation, and result gates by test item."

    original_initialize_state = app.initialize_state
    original_response_rows = app.response_rows
    original_build_decision_packet = app.build_decision_packet

    def current_calculation_context() -> dict[str, str]:
        profile = dict(app.PROFILE_DEFAULTS)
        profile.update(st.session_state.get("profile_values", {}))
        return calculation_profile_context(profile)

    def refresh_calculation_context() -> None:
        context = current_calculation_context()
        from validation_excel_ui import refresh_import_context
        refresh_import_context(context)
        prior = st.session_state.get("q14_evidence_context")
        if prior is not None and prior != context:
            for frame in st.session_state.get("q14_development_tables", {}).values():
                frame["Evidence status"] = "Unconfirmed"
                frame["Evidence fingerprint"] = ""
        st.session_state["q14_evidence_context"] = context
        records = {
            key: invalidate_calculation_context(record, context)
            for key, record in st.session_state.get("calculation_basis_records", {}).items()
        }
        st.session_state["calculation_basis_records"] = records
        last_calc = st.session_state.get("last_calc")
        if isinstance(last_calc, dict) and "evidence_status" in last_calc:
            st.session_state["last_calc"] = invalidate_calculation_context(last_calc, context)

    def initialize_state() -> None:
        original_initialize_state()
        st.session_state.setdefault("validation_test_item", "assay")
        st.session_state.setdefault("calculation_basis_records", {})
        st.session_state.setdefault("calculation_confirmation_snapshots", {})
        refresh_calculation_context()
        _ensure_tables()
        _ensure_q14_tables()

    def review_frame(include_gate: bool = True) -> pd.DataFrame:
        tables = _ensure_tables()
        frames = []
        for profile in PROFILES:
            df = tables[profile["key"]].copy().drop(columns=["Gate"], errors="ignore")
            df.insert(0, "Test item", _label(profile, "en"))
            df["CTD update"] = profile["ctd"]
            df["Regulatory basis"] = profile["basis"]
            if include_gate:
                df["Gate"] = df.apply(app.evaluate_rule, axis=1)
            frames.append(df)
        return pd.concat(frames, ignore_index=True)

    def summary_frame() -> pd.DataFrame:
        rows = []
        tables = _ensure_tables()
        for profile in PROFILES:
            df = tables[profile["key"]].copy()
            df["Gate"] = df.apply(app.evaluate_rule, axis=1) if len(df) else pd.Series(dtype="object")
            review_count = int((df["Gate"] == "Review").sum())
            info_count = int((df["Gate"] == "Info").sum())
            # Missing/informational rows cannot establish a passed test group.
            # Partial numeric results also stay Info until every row is Pass.
            all_pass = len(df) > 0 and bool(df["Gate"].eq("Pass").all())
            rows.append(
                {
                    "Test item": _label(profile, "en"),
                    "Gate": "Review" if review_count else "Pass" if all_pass else "Info",
                    "Review items": review_count,
                    "Info items": info_count,
                    "Result rows": int(len(df)),
                    "Regulatory basis": profile["basis"],
                    "CTD update": profile["ctd"],
                }
            )
        return pd.DataFrame(rows)

    def q14_report_frame(include_gate: bool = True) -> pd.DataFrame:
        tables = _ensure_q14_tables()
        frames = []
        for profile in PROFILES:
            df = tables[profile["key"]].copy().drop(columns=["Gate"], errors="ignore")
            df["Test item"] = _label(profile, "en")
            if include_gate:
                df["Gate"] = df.apply(evaluate_q14_problem, axis=1)
            frames.append(df)
        return pd.concat(frames, ignore_index=True)

    def render_q14_development_panel(profile: dict[str, Any]) -> pd.DataFrame:
        lang = str(st.session_state.get("lang", "ko"))
        app.mini_heading(
            "ICH Q14 analytical procedure development check" if lang == "en" else "ICH Q14 분석법 설정 문제점",
            "alert",
            "orange",
        )
        st.info(
            "ICH Q14 permits minimal and enhanced approaches. Intended purpose, procedure understanding, robustness and controls need appropriate evidence; a formal ATP, DoE or MODR is not universally required. Defined records input completion only. Pass below means the cited evidence review was recorded, not method validation or QC approval."
            if lang == "en"
            else "ICH Q14는 최소·강화 접근법을 허용합니다. 목적·분석법 이해·강건성·관리전략에 적절한 근거가 필요하며 정식 ATP·DoE·MODR은 보편적 필수사항이 아닙니다. Defined는 입력 완료입니다. 아래 Pass는 원문 검토 기록이며 밸리데이션이나 QC 승인이 아닙니다."
        )
        tables = _ensure_q14_tables()
        selected_key = str(profile["key"])
        status_col = app.COLUMN_KO.get("Status", "Status") if lang == "ko" else "Status"
        risk_col = app.COLUMN_KO.get("Risk", "Risk") if lang == "ko" else "Risk"
        edited = app.delocalize_dataframe(
            st.data_editor(
            app.localize_dataframe(tables[selected_key], lang),
            width="stretch",
            num_rows="dynamic",
            key=f"q14_editor_{selected_key}",
            disabled=[app.COLUMN_KO.get(field, field) if lang == "ko" else field for field in ("Evidence status", "Evidence fingerprint")],
            column_config={
                status_col: st.column_config.SelectboxColumn(status_col, options=app.option_labels(Q14_STATUS_OPTIONS, lang), required=True),
                risk_col: st.column_config.SelectboxColumn(risk_col, options=app.option_labels(["High", "Medium", "Low"], lang), required=True),
            },
            ),
            lang,
        )
        edited = edited.copy().drop(columns=["Gate"], errors="ignore")
        for idx, row in edited.iterrows():
            if row.get("Evidence fingerprint") != q14_evidence_fingerprint(row):
                edited.at[idx, "Evidence status"] = "Unconfirmed"
                edited.at[idx, "Evidence fingerprint"] = ""
        review_index = st.selectbox("Q14 evidence row" if lang == "en" else "Q14 근거 확인 행", list(edited.index), format_func=lambda idx: str(edited.loc[idx, "Q14 check"]), key=f"q14_evidence_row_{selected_key}") if len(edited) else None
        if review_index is not None and st.button("Record Q14 source review" if lang == "en" else "Q14 원문 검토 기록", key=f"q14_evidence_confirm_{selected_key}"):
            row = edited.loc[review_index]
            required = ("Source document", "Source version", "Source location", "Application scope", "Evidence reviewer")
            if row["Status"] == "Defined" and all(str(row.get(field, "")).strip() and not pd.isna(row.get(field)) for field in required):
                edited.at[review_index, "Evidence status"] = "Reviewer confirmed"
                edited.at[review_index, "Evidence fingerprint"] = q14_evidence_fingerprint(row)
            else:
                st.warning("Define the item and record source/version/location/scope/reviewer first." if lang == "en" else "먼저 항목을 정의하고 문서·버전·위치·적용 범위·검토자를 기록하세요.")
        edited["Gate"] = edited.apply(evaluate_q14_problem, axis=1)
        tables[selected_key] = edited.drop(columns=["Gate"], errors="ignore")
        st.session_state.q14_development_tables = tables

        review = edited[edited["Gate"] == "Review"]
        high_review_count = int(((review["Risk"] == "High") & (review["Status"].isin(["Gap", "Partial"]))).sum())
        lifecycle_review_count = int(
            (
                edited["Q14 check"].astype(str).str.contains("lifecycle", case=False)
                & (edited["Gate"] == "Review")
            ).sum()
        )
        metrics = st.columns(4)
        metrics[0].metric("Q14 review items" if lang == "en" else "Q14 검토 항목", str(len(review)))
        metrics[1].metric("High-risk gaps" if lang == "en" else "고위험 gap", str(high_review_count))
        metrics[2].metric("Defined controls" if lang == "en" else "정의된 control", str(int((edited["Status"] == "Defined").sum())))
        metrics[3].metric("Lifecycle gaps" if lang == "en" else "Lifecycle gap", str(lifecycle_review_count))

        st.dataframe(app.display_dataframe(edited, lang), width="stretch", hide_index=True)
        if len(review):
            st.warning(
                "Q14 review is triggered: the method may validate numerically but still lack development rationale or lifecycle control."
                if lang == "en"
                else "Q14 검토가 필요합니다. 수치상 밸리데이션은 통과해도 분석법 개발 근거 또는 lifecycle control이 부족할 수 있습니다."
            )
            st.dataframe(
                app.display_dataframe(review, lang, ["Q14 check", "Status", "Risk", "Problem signal", "Evidence to request", "CTD update"]),
                width="stretch",
                hide_index=True,
            )
        else:
            st.success(
                "No unresolved Q14 input/source-review gate is shown. Experimental support and QC approval require separate review."
                if lang == "en"
                else "Q14 입력·근거 검토 gate에 미해결 항목이 없습니다. 실험 근거와 QC 승인은 별도 검토해야 합니다."
            )
        return edited

    def concentration_review(profile: dict[str, Any]) -> dict[str, Any]:
        lang = str(st.session_state.get("lang", "ko"))
        ref, unit_default, level, weighed, purity, stock_volume, aliquot, final_volume, dilution = profile["prep"]
        prefix = f"ext_prep_{profile['key']}"
        comparison = st.container()
        with st.expander("시료 제조값 입력·수정" if lang == "ko" else "Edit preparation inputs", icon=":material/tune:"):
            correction_mode = st.selectbox(
                "Purity / potency correction basis" if lang == "en" else "순도 / 역가 보정 방식",
                CORRECTION_MODES,
                format_func=lambda value: (
                    {"combined": "Single as-is purity / potency factor (water already included)", "dry_purity_and_moisture": "Dry-basis purity × (1 − moisture fraction)"}
                    if lang == "en" else
                    {"combined": "수분을 이미 반영한 단일 순도 / 역가 보정값", "dry_purity_and_moisture": "건조 기준 순도 × (1 − 수분 비율)"}
                )[value],
                key=f"{prefix}_correction_mode",
            )
            c1, c2, c3 = st.columns(3)
            with c1:
                reference_conc = st.number_input("Reference concentration at 100%" if lang == "en" else "100% 기준농도", min_value=0.000001, value=float(ref), step=0.1, format="%.6f", key=f"{prefix}_ref")
                unit = st.text_input("Concentration unit" if lang == "en" else "농도 단위", value=str(unit_default), key=f"{prefix}_unit")
                level_pct = st.number_input("Validation level %" if lang == "en" else "밸리데이션 level %", min_value=0.0, value=float(level), step=5.0, key=f"{prefix}_level")
            with c2:
                weighed_mg = st.number_input("Actual weighed amount (mg)" if lang == "en" else "실제 칭량량 (mg)", min_value=0.0, value=float(weighed), step=0.1, format="%.4f", key=f"{prefix}_weighed")
                purity_pct = st.number_input("Purity / potency correction %" if lang == "en" else "순도 / 역가 보정 %", min_value=0.0, value=float(purity), step=0.1, format="%.4f", key=f"{prefix}_purity")
                moisture_pct = st.number_input(
                    "Moisture / water % (dry-basis mode only)" if lang == "en" else "수분 % (건조 기준 방식에만 적용)",
                    min_value=0.0, max_value=100.0, value=0.0, step=0.1, format="%.4f",
                    disabled=correction_mode == "combined", key=f"{prefix}_moisture",
                )
                stock_volume_ml = st.number_input("Stock final volume (mL)" if lang == "en" else "Stock 최종부피 (mL)", min_value=0.000001, value=float(stock_volume), step=10.0, format="%.4f", key=f"{prefix}_stock")
            with c3:
                aliquot_ml = st.number_input("Aliquot taken from stock (mL)" if lang == "en" else "Stock에서 취한량 (mL)", min_value=0.0, value=float(aliquot), step=0.1, format="%.4f", key=f"{prefix}_aliquot")
                final_volume_ml = st.number_input("Final volume after aliquot (mL)" if lang == "en" else "희석 후 최종부피 (mL)", min_value=0.000001, value=float(final_volume), step=10.0, format="%.4f", key=f"{prefix}_final")
                dilution_factor = st.number_input("Additional dilution factor" if lang == "en" else "추가 희석배수", min_value=0.000001, value=float(dilution), step=0.5, format="%.4f", key=f"{prefix}_dilution")

        try:
            calc = calculate_preparation_basis(
                reference_conc, level_pct, weighed_mg, purity_pct, stock_volume_ml,
                aliquot_ml, final_volume_ml, dilution_factor, unit, correction_mode, moisture_pct,
            )
        except ValueError as exc:
            # A dry-basis purity above 100% cannot support a concentration.
            # Keep the rest of the review page usable while correcting it.
            calc = {
                "reference_conc": reference_conc, "unit": unit, "output_unit": "ug/mL",
                "stock_conc": None, "final_conc": None, "target_conc": reference_conc * level_pct / 100.0,
                "diff_pct": None, "gate": "Hold", "message": str(exc), "unit_comparable": False,
                "unit_note": "Correct invalid preparation inputs before comparing concentrations.",
                "formula": "Calculation unavailable: invalid preparation input", "dilution_steps": "Unconfirmed",
                "correction_mode": correction_mode, "effective_correction_pct": None,
            }
        with st.expander("계산식과 제조 기준" if lang == "ko" else "Formula and preparation basis", icon=":material/functions:"):
            st.caption(app.profile_copy(profile, "focus", lang))
            st.code(calc["formula"], language=None)
            st.caption(calc["dilution_steps"])
            st.caption(
                "D_additional is the product of later dilution ratios; do not include the aliquot/final-volume step twice. The target uses reference concentration × validation level / 100."
                if lang == "en" else "추가 희석배수는 이후 단계의 희석비를 곱한 값입니다. 취한량/최종부피 단계를 다시 포함하지 마세요. 목표농도 = 기준농도 × 밸리데이션 level / 100입니다."
            )
        evidence_panel = st.expander("계산 근거 및 적용 범위" if lang == "ko" else "Calculation evidence and applicability", icon=":material/description:")
        with evidence_panel:
            evidence: dict[str, Any] = {}
            labels = {
                "source_document": ("Source document / CoA / method", "출처 문서 / CoA / 시험법"),
                "source_version": ("Version / effective date", "버전 / 시행일"),
                "source_location": ("Page / table / cell", "페이지 / 표 / 셀"),
                "application_scope": ("Applicable product / batch / method", "적용 제품 / 배치 / 시험법"),
                "reference_basis": ("Reference concentration basis", "기준농도 근거"),
                "correction_basis": ("CoA correction basis / as-is or dry-basis statement", "CoA 보정 근거 / 현물·건조 기준 설명"),
                "recovery_basis": ("Recovery formula / numerator / denominator / blank subtraction", "회수율 식 / 분자 / 분모 / 비첨가값 차감 근거"),
            }
            for field, (english, korean) in labels.items():
                evidence[field] = st.text_input(english if lang == "en" else korean, key=f"{prefix}_{field}")
            evidence["correlation_basis"] = st.selectbox(
                "Reported correlation expression" if lang == "en" else "보고서 상관계수 표현",
                CORRELATION_BASES,
                format_func=lambda value: value if lang == "en" else {
                    "Unconfirmed": "미확인", "Reported R²": "보고서 R²", "Reported r; R² evidence needed": "보고서 r — R² 근거 필요",
                }[value], key=f"{prefix}_correlation_basis",
            )
            st.caption(
                "The linearity calculation below uses R². A report's r must not be entered as R²; confirm the regression model and expression. Recovery basis is recorded as evidence and is not automatically applied to concentration."
                if lang == "en" else "아래 직선성 계산은 R² 기준입니다. 보고서의 r을 R²로 입력하지 말고 회귀모형과 표현을 확인하세요. 회수율 근거는 기록만 하며 농도에 자동 보정하지 않습니다."
            )
            def record_confirmation() -> None:
                snapshots = dict(st.session_state.get("calculation_confirmation_snapshots", {}))
                snapshots[str(profile["key"])] = {
                    suffix: st.session_state.get(f"{prefix}_{suffix}") for suffix in CALCULATION_INPUT_SUFFIXES
                }
                # R² is rendered separately but belongs to the same evidence.
                snapshots[str(profile["key"])]["linearity_r2"] = st.session_state.get(f"ext_lod_{profile['key']}_r2")
                snapshots[str(profile["key"])]["profile_context"] = current_calculation_context()
                st.session_state["calculation_confirmation_snapshots"] = snapshots

            evidence["confirmation_requested"] = st.selectbox(
                "Source review status" if lang == "en" else "근거 확인 상태", ("Unconfirmed", "Reviewer confirmed"),
                format_func=lambda value: value if lang == "en" else {"Unconfirmed": "미확인", "Reviewer confirmed": "검토자가 근거 확인"}[value],
                key=f"{prefix}_confirmation_requested", on_change=record_confirmation,
            )
        calc.update(evidence)
        calc["test_item"] = _label(profile, "en")
        context = current_calculation_context()
        calc["profile_context"] = dict(context)
        calc["current_profile_context"] = dict(context)
        calc["profile_context_status"] = "Current profile recorded; source applicability requires reviewer confirmation"
        previous_record = st.session_state.get("calculation_basis_records", {}).get(str(profile["key"]), {})
        if previous_record.get("prior_profile_context"):
            calc["prior_profile_context"] = dict(previous_record["prior_profile_context"])
        status, missing = calculation_evidence_status(calc)
        if status != "Unconfirmed":
            current_snapshot = {suffix: st.session_state.get(f"{prefix}_{suffix}") for suffix in CALCULATION_INPUT_SUFFIXES}
            current_snapshot["linearity_r2"] = st.session_state.get(f"ext_lod_{profile['key']}_r2")
            current_snapshot["profile_context"] = context
            saved_snapshot = st.session_state.get("calculation_confirmation_snapshots", {}).get(str(profile["key"]))
            if current_snapshot != saved_snapshot:
                status = "Unconfirmed"
                missing.append("reviewer_reconfirmation_after_input_change")
                if not saved_snapshot or saved_snapshot.get("profile_context") != context:
                    missing.append("reviewer_reconfirmation_after_profile_change")
        calc.update({"evidence_status": status, "missing_evidence": missing})
        with evidence_panel:
            if status == "Unconfirmed":
                st.warning(
                    "Source status: Unconfirmed. Examples and numerical gates do not establish reviewed evidence."
                    if lang == "en" else "근거 상태: 미확인. 예시값과 수치 gate가 검토된 근거를 뜻하지 않습니다."
                )
                if evidence["confirmation_requested"] == "Reviewer confirmed" and missing:
                    st.caption(("Missing evidence: " if lang == "en" else "확인에 필요한 근거: ") + calculation_missing_evidence_text(missing, lang))
                    if any(item.startswith("reviewer_reconfirmation") for item in missing):
                        st.caption("After reviewing the changes, select Unconfirmed, then Reviewer confirmed to record a fresh confirmation." if lang == "en" else "변경 근거를 검토한 뒤 상태를 ‘미확인’으로 바꾸고 ‘검토자가 근거 확인’을 다시 선택하세요.")
            else:
                st.info("Reviewer confirmation recorded; verify the cited document for the applicable product, batch, and method." if lang == "en" else "검토자의 근거 확인 기록입니다. 인용 문서가 해당 제품·배치·시험법에 적용되는지 확인하세요.")
        with comparison:
            gate_label = str(app.localize_value(calc["gate"], lang))
            if calc["gate"] == "Info":
                gate_label = "단위 확인 필요" if lang == "ko" else "Check units"
            render_preparation(calc, lang == "ko", app.svg_icon, gate_label)
            if calc["gate"] in {"Review", "Hold"}:
                st.caption(app.localize_note(str(calc["message"]), lang))
            if calc["gate"] == "Info":
                st.caption(
                    "용액 농도와 질량 기준 농도를 비교하려면 제품 질량·부피·희석 근거를 확인하세요."
                    if lang == "ko" else "To compare solution and product-mass units, verify mass, volume and dilution."
                )
        return calc

    def lod_review(reference_conc: float, unit: str, profile: dict[str, Any]) -> list[str]:
        lang = str(st.session_state.get("lang", "ko"))
        app.mini_heading("LOD / LOQ and intercept risk" if lang == "en" else "LOD / LOQ 및 intercept 리스크", "trend", "orange")
        lod, loq, r2, slope, intercept, response_100, response_loq, lowest = profile["lod"]
        prefix = f"ext_lod_{profile['key']}"
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            lod = st.number_input("LOD", min_value=0.0, value=float(lod), step=0.01, format="%.6f", key=f"{prefix}_lod")
            loq = st.number_input("LOQ", min_value=0.0, value=float(loq), step=0.01, format="%.6f", key=f"{prefix}_loq")
        with c2:
            r2 = st.number_input("Linearity R2" if lang == "en" else "직선성 R2", min_value=0.0, max_value=1.0, value=float(r2), step=0.0001, format="%.6f", key=f"{prefix}_r2")
            st.number_input("Mean slope" if lang == "en" else "평균 slope", value=float(slope), step=100.0, format="%.4f", key=f"{prefix}_slope")
        with c3:
            intercept = st.number_input("Mean intercept" if lang == "en" else "평균 intercept", value=float(intercept), step=10.0, format="%.4f", key=f"{prefix}_intercept")
            response_100 = st.number_input("Response at 100%" if lang == "en" else "100% response", min_value=0.000001, value=float(response_100), step=100.0, format="%.4f", key=f"{prefix}_r100")
        with c4:
            response_loq = st.number_input("Response at LOQ" if lang == "en" else "LOQ response", min_value=0.000001, value=float(response_loq), step=50.0, format="%.4f", key=f"{prefix}_rloq")
            lowest = st.number_input("Lowest linearity level %" if lang == "en" else "최저 직선성 level %", min_value=0.0, value=float(lowest), step=5.0, key=f"{prefix}_lowest")
        result = app.evaluate_lod_linearity(reference_conc, lod, loq, r2, intercept, response_100, response_loq, lowest)
        cols = st.columns(4)
        cols[0].metric("LOD / reference" if lang == "en" else "LOD / 기준농도", f"{float(result['lod_pct']):.2f}%")
        cols[1].metric("LOQ / reference" if lang == "en" else "LOQ / 기준농도", f"{float(result['loq_pct']):.2f}%")
        cols[2].metric("Intercept / 100% response" if lang == "en" else "Intercept / 100% response", f"{float(result['intercept_100_pct']):.2f}%")
        cols[3].metric("Intercept / LOQ response" if lang == "en" else "Intercept / LOQ response", f"{float(result['intercept_loq_pct']):.2f}%")
        notes = list(result["notes"])
        app.mini_heading(app.tr(st.session_state.lang, "risk_notes"), "alert", "orange")
        for note in notes:
            st.success(app.localize_note(note, lang)) if "acceptable" in note else st.warning(app.localize_note(note, lang))
        return [f"{_label(profile, 'en')}: LOD {lod:.6f} {unit}", f"{_label(profile, 'en')}: LOQ {loq:.6f} {unit}", *notes]

    def render_related_pde_panel() -> pd.DataFrame:
        lang = str(st.session_state.get("lang", "ko"))
        app.mini_heading("Related substance PDE/TDI limit" if lang == "en" else "유연물질 PDE/TDI 기준량", "impurity", "gold")
        t = lambda ko, en: ko if lang == "ko" else en
        st.info(t("ICH Q3A(R2)는 신물질 원료의 유기불순물, Q3B(R2)는 해당 신약 완제의 분해생성물을 다룹니다. 보고·구조확인·안전성 입증 기준은 각각 별개입니다. 규격과 검증 범위는 제품 자료와 시험목적에 따라 정하세요.",
                  "ICH Q3A(R2) concerns new chemical substance impurities and Q3B(R2) concerns degradation products in new products. Set specifications and validation ranges separately using product evidence and intended use."))
        paths = {"unconfirmed": t("적용 범위 미확인", "Scope unconfirmed"),
                 "product": t("완제 분해생성물 · Q3B(R2)", "Product degradation · Q3B(R2)"),
                 "substance": t("원료 유기불순물 · Q3A(R2)", "Substance organic impurities · Q3A(R2)"),
                 "other": t("변이원성·니트로사민·기타 별도 평가", "Mutagenic, nitrosamine or other separate assessment")}
        path = st.selectbox(t("검토 대상과 적용 범위", "Impurity and scope"), list(paths),
                            format_func=paths.get, key="related_scope")
        if path not in ("product", "substance"):
            st.session_state.pop("related_pde_frame", None)
            st.caption(t("적용 범위와 물질별 독성 근거를 확인한 뒤 계산합니다. 임상 개발 단계도 별도로 검토하세요.",
                         "Check applicability, development stage and compound-specific toxicology first."))
            return pd.DataFrame()
        c1, c2, c3 = st.columns(3)
        with c1:
            mdd_mg_day = st.number_input(
                "Maximum daily dose of drug substance (mg/day)" if lang == "en" else "원료의약품 최대일일복용량 (mg/day)",
                min_value=0.000001,
                value=50.0,
                step=10.0,
                format="%.6f",
                key="related_mdd_mg_day",
            )
        with c2:
            impurity_pde_ug_day = st.number_input(
                "Product-specific impurity PDE/TDI (ug/day)" if lang == "en" else "제품별 유연물질 PDE/TDI (ug/day)",
                min_value=0.0,
                value=0.0,
                step=10.0,
                format="%.6f",
                key="related_impurity_pde_ug_day",
            )
        with c3:
            sample_conc_mg_ml = st.number_input(
                "Main sample concentration at 100% (mg/mL)" if lang == "en" else "100% 주시료 농도 (mg/mL)",
                min_value=0.000001,
                value=0.5,
                step=0.1,
                format="%.6f",
                key="related_sample_conc_mg_ml",
            )

        calculator = q3b_threshold_frame if path == "product" else q3a_threshold_frame
        frame = calculator(mdd_mg_day, impurity_pde_ug_day, sample_conc_mg_ml)
        reporting = float(frame.iloc[0]["Limit (%)"])
        st.caption(t("복용량·농도의 초기값은 예시입니다. PDE/TDI의 0은 미입력입니다. 표의 농도는 100% 주시료 기준 이론 환산값입니다.",
                     "Initial dose and concentration are examples. Zero PDE/TDI means missing. Concentrations are theoretical at the stated sample level."))
        st.dataframe(app.display_dataframe(frame, lang), width="stretch", hide_index=True)
        context = current_calculation_context()
        key_suffix = path + "_" + sha256(json.dumps(context, sort_keys=True).encode()).hexdigest()[:16]
        ql = st.number_input(t("실측 정량한계 QL (주성분 대비 %)", "Measured QL (% of drug substance)"),
                             min_value=0.0, value=None, format="%.6f", key="related_ql_" + key_suffix)
        product_reporting = st.number_input(t("제품 문서의 보고기준 (%) · 규격 상한과 구분", "Documented reporting level (%) · separate from specification"),
                                            min_value=0.0, value=None, format="%.6f", key="related_reporting_" + key_suffix)
        source = st.text_input(t("원문 근거 · 물질명, 문서 버전, 쪽·표와 환산 기준", "Source · analyte, revision, page/table and conversion basis"),
                               key="related_source_" + key_suffix, max_chars=240).strip()
        # A general threshold cannot clear a stricter product reporting level.
        check_level = reporting if product_reporting is None else min(reporting, product_reporting)
        st.caption(t(f"일반 보고기준 {reporting:g}% · 제품 기준도 입력하면 두 값 중 낮은 값으로 점검합니다.",
                     f"General reporting threshold {reporting:g}%. When a product level is provided, the check uses the lower level."))
        comparison = compare_impurity_ql(ql, check_level, source)
        if comparison == "pending":
            st.caption(t("Q2(R2) §3.2.3.5 · QL과 원문 근거가 있어야 보고기준과 대조합니다.",
                         "Q2(R2) §3.2.3.5 · Enter QL and its source to compare against reporting."))
        elif comparison == "above":
            st.warning(t(f"QL이 비교 기준 {check_level:g}%를 초과합니다. 저농도 정량 성능을 검토하세요.",
                         f"QL exceeds the {check_level:g}% comparison level. Review low-level quantitation."))
        else:
            st.info(t(f"QL이 비교 기준 {check_level:g}% 이하입니다. 입력한 근거의 적절성과 나머지 검증 항목은 별도 확인하세요.",
                      f"QL is at or below {check_level:g}%. Verify source suitability and other characteristics separately."))
        frame.attrs.update(scope=path, context=context, dose=mdd_mg_day, concentration=sample_conc_mg_ml, source=source,
                           ql=ql, comparison=comparison, exposure=impurity_pde_ug_day,
                           reporting=product_reporting, check_level=check_level)
        st.session_state.related_pde_frame = frame
        if not source or impurity_pde_ug_day <= 0:
            return frame
        target = frame[frame["Threshold"] == "Product-specific PDE/TDI"].iloc[0]
        confirmed = st.checkbox(t("원문에서 제품별 노출량과 시료 제조 목적을 대조했습니다.",
                                  "I checked the exposure limit and preparation purpose against the source."),
                                key="exposure_checked_" + sha256(json.dumps(frame.attrs, sort_keys=True).encode()).hexdigest()[:20])
        if confirmed and st.button(t("입력한 PDE/TDI 환산농도를 시료 제조에 복사", "Copy entered PDE/TDI conversion to preparation"),
                                   key="apply_related_pde_ref", width="stretch"):
            st.session_state["ext_prep_related_substances_ref"] = float(target["Method concentration (ug/mL)"])
            st.session_state["ext_prep_related_substances_unit"] = "ug/mL"
            st.session_state["ext_prep_related_substances_level"] = 100.0
            st.rerun()
        return frame

    def render_elemental_scope_panel() -> None:
        lang = str(st.session_state.get("lang", "ko"))
        app.mini_heading("ICH Q3D elemental impurity scope" if lang == "en" else "ICH Q3D 금속불순물 범위", "atom", "green")
        c_route, c_mdd = st.columns(2)
        with c_route:
            route = st.selectbox("Route of administration" if lang == "en" else "투여경로", ["Oral", "Parenteral", "Inhalation"], key="q3d_route")
        with c_mdd:
            daily_intake_g_day = st.number_input(
                "Maximum daily product intake (g/day)" if lang == "en" else "완제 최대일일복용량 (g/day)",
                min_value=0.000001,
                value=2.5,
                step=0.5,
                format="%.6f",
                key="q3d_daily_intake_g_day",
            )
        mode = st.radio(
            "Q3D scope mode" if lang == "en" else "Q3D 검토 범위",
            ["Route-based assessment", "Full Q3D 24 elements"],
            format_func=lambda s: ("투여경로별 위해평가" if lang == "ko" else s)
            if s == "Route-based assessment" else s,
            horizontal=True,
            key="q3d_scope_mode",
        )
        scope_key = "full24" if mode.startswith("Full") else "core7"
        previous_scope = st.session_state.get("q3d_scope_key")
        previous_route = st.session_state.get("q3d_scope_route")
        context = current_calculation_context()
        if (previous_scope != scope_key or previous_route != route or "q3d_element_df" not in st.session_state
                or st.session_state.get("q3d_review_context") != context):
            st.session_state.pop("q3d_element_editor", None)
            st.session_state.q3d_review_context = context
            st.session_state.q3d_scope_key = scope_key
            st.session_state.q3d_scope_route = route
            st.session_state.q3d_element_df = elemental_scope_frame(scope_key, route)

        element_df = apply_q3d_pde_limits(st.session_state.q3d_element_df.copy(), daily_intake_g_day)
        element_df["Gate"] = element_df.apply(_element_gate, axis=1)
        metrics = st.columns(4)

        st.info(
            "Q3D(R2) Table 5.1 · Assess 7 oral, 10 parenteral or 14 inhaled elements plus intentionally added elements. "
            "Assess other sources separately. Full Q3D screening lists 24 candidates. Risk assessment does not require routine testing of every candidate."
            if lang == "en"
            else "Q3D 실무 해석 · 표 5.1의 위해평가 후보는 경구 7종, 주사 10종, 흡입 14종입니다. 의도적으로 첨가한 원소를 표시하고 다른 유입원도 검토하세요. Full Q3D screening은 24종을 표시합니다. 실제 시험 항목은 위해평가 후 결정합니다."
        )
        st.caption("PDE ÷ daily product intake gives µg/g. The 30% PDE control threshold concerns total exposure and variability. LOQ, recovery and RSD defaults are VCC examples. Verify route, daily intake and altered PDEs."
                   if lang == "en" else "PDE를 완제 일일 복용량으로 나눠 허용농도(µg/g)를 계산합니다. PDE의 30%는 총노출과 변동성을 검토할 관리 기준선입니다. LOQ·회수율·RSD 기본값은 VCC 예시입니다. 투여경로와 복용량, 변경한 PDE의 원문을 확인하세요.")
        edited_elements = st.data_editor(
            element_df.drop(
                columns=[
                    "Gate",
                    "Permitted concentration (ug/g)",
                    "Control threshold 30% PDE (ug/day)",
                    "Control threshold concentration (ug/g)",
                    "Calculated LOQ vs control threshold (ug/g)",
                ],
                errors="ignore",
            ),
            width="stretch",
            num_rows="fixed",
            key="q3d_element_editor",
            disabled=["Element", "ICH Q3D class", "Default scope", "Route"],
            column_config={
                "Include": st.column_config.CheckboxColumn("Include", help="Include this element in the validation scope"),
                "ICH Q3D class": st.column_config.SelectboxColumn(
                    "ICH Q3D class", options=["Class 1", "Class 2A", "Class 2B", "Class 3"], required=True
                ),
                "Route PDE entered (ug/day)": st.column_config.NumberColumn("Route PDE entered (ug/day)", min_value=0.0, step=1.0),
                "LOQ / target (%)": st.column_config.NumberColumn("LOQ / target (%)", min_value=0.0, step=1.0),
                "Spike recovery (%)": st.column_config.NumberColumn("Spike recovery (%)", min_value=0.0, step=1.0),
                "Precision RSD (%)": st.column_config.NumberColumn("Precision RSD (%)", min_value=0.0, step=1.0),
            },
        )
        edited_elements = edited_elements.copy()
        edited_elements = apply_q3d_pde_limits(edited_elements, daily_intake_g_day)
        edited_elements["Gate"] = edited_elements.apply(_element_gate, axis=1)
        st.session_state.q3d_element_df = edited_elements.drop(
            columns=[
                "Gate",
                "Permitted concentration (ug/g)",
                "Control threshold 30% PDE (ug/day)",
                "Control threshold concentration (ug/g)",
                "Calculated LOQ vs control threshold (ug/g)",
            ],
            errors="ignore",
        )

        active = edited_elements[edited_elements["Include"]]
        excluded = edited_elements[~edited_elements["Include"] & (edited_elements["Gate"] == "Review")]
        metrics[0].metric("Included elements" if lang == "en" else "포함 원소", f"{len(active)} / 24")
        metrics[1].metric("Table 5.1" if lang == "en" else "경로별 후보", str(len(q3d_candidates(route))))
        metrics[2].metric("Intentionally added" if lang == "en" else "의도적 첨가", str(int(edited_elements["Intentionally added"].sum())))
        metrics[3].metric("Review" if lang == "en" else "검토 필요", str(int((edited_elements["Gate"] == "Review").sum())))
        st.dataframe(
            app.display_dataframe(
                active,
                lang,
                [
                    "Element",
                    "ICH Q3D class",
                    "Default scope",
                    "Route PDE entered (ug/day)",
                    "Permitted concentration (ug/g)",
                    "Control threshold concentration (ug/g)",
                    "LOQ / target (%)",
                    "Calculated LOQ vs control threshold (ug/g)",
                    "Spike recovery (%)",
                    "Precision RSD (%)",
                    "Gate",
                    "Note",
                ],
            ),
            width="stretch",
            hide_index=True,
        )
        if not excluded.empty:
            st.warning(("Excluded candidates needing rationale · " if lang == "en" else "제외 근거를 확인할 원소 · ")
                       + ", ".join(excluded["Element"]))
        if scope_key == "full24" and len(active) < 24:
            st.warning(
                "Full Q3D 24 mode is selected, but not all 24 elements are included. Confirm the exclusion rationale."
                if lang == "en"
                else "Full Q3D 24 모드가 선택되었지만 24종 전체가 포함되지 않았습니다. 제외 근거를 확인하세요."
            )

    def q3d_scope_report_frame() -> pd.DataFrame:
        if ("q3d_element_df" not in st.session_state
                or st.session_state.get("q3d_review_context") != current_calculation_context()):
            frame = elemental_scope_frame("core7").iloc[:0]
            frame["Gate"] = "Review"
            return frame
        else:
            frame = st.session_state.q3d_element_df.copy()
        daily_intake_g_day = float(st.session_state.get("q3d_daily_intake_g_day", 2.5))
        frame = apply_q3d_pde_limits(frame, daily_intake_g_day)
        frame["Gate"] = frame.apply(_element_gate, axis=1)
        return frame[frame["Include"] | (frame["Gate"] == "Review")].copy()

    def related_pde_report_frame() -> pd.DataFrame:
        frame = st.session_state.get("related_pde_frame")
        if (isinstance(frame, pd.DataFrame) and frame.attrs.get("scope") in ("product", "substance")
                and frame.attrs.get("context") == current_calculation_context()):
            return frame.copy()
        return pd.DataFrame(columns=["Threshold", "Limit (%)", "Method concentration (ug/mL)", "Basis", "Gate"])

    def render_validation_results(profile: dict[str, Any], lang: str) -> None:
        ko = lang == "ko"
        tables = _ensure_tables()
        profile_key = profile["key"]
        overview = st.container()
        with st.expander("시험 결과·판정 기준 수정" if ko else "Edit results and acceptance criteria", icon=":material/edit:"):
            rule_col = app.COLUMN_KO.get("Rule", "Rule") if ko else "Rule"
            edited = app.delocalize_dataframe(
                st.data_editor(
                    app.localize_dataframe(tables[profile_key], lang),
                    width="stretch",
                    num_rows="dynamic",
                    column_config={
                        rule_col: st.column_config.SelectboxColumn(
                            rule_col, options=["between", "gte", "lte", "info"], required=True,
                        ),
                    },
                    key=f"vcc_ext_editor_{profile_key}",
                ),
                lang,
            )
        edited = edited.copy().drop(columns=["Gate"], errors="ignore")
        edited["Gate"] = edited.apply(app.evaluate_rule, axis=1)
        tables[profile_key] = edited.drop(columns=["Gate"], errors="ignore")
        st.session_state.validation_ext_tables = tables
        with overview:
            render_result_counts(edited["Gate"].value_counts().to_dict(), ko, app.svg_icon)
            review = edited[edited["Gate"] == "Review"]
            if not review.empty:
                st.markdown("#### " + ("검토가 필요한 결과" if ko else "Results needing review"))
                st.dataframe(
                    app.display_dataframe(review, lang, ["Item", "Result", "Unit", "Rule", "Lower", "Upper"]),
                    width="stretch",
                    hide_index=True,
                )
        with st.expander("전체 판정표" if ko else "All results for this test", icon=":material/table_chart:"):
            st.dataframe(app.display_dataframe(edited, lang), width="stretch", hide_index=True)
        with st.expander(app.tr(lang, "overall_validation_summary"), icon=":material/summarize:"):
            st.dataframe(app.display_dataframe(summary_frame(), lang), width="stretch", hide_index=True)

    def render_validation(lang: str) -> None:
        ko = lang == "ko"
        app.section_header(app.tr(lang, "validation"), app.tr(lang, "calc_help"), "calculator", "orange")
        st.html(VALIDATION_STYLE)
        app.mini_heading(app.tr(lang, "validation_select"), "shield", "teal")
        current = st.session_state.get("validation_test_item", "assay")
        picker_icons = (":material/science:", ":material/grain:", ":material/water_drop:", ":material/bubble_chart:", ":material/hub:")
        with st.container(key="vcc_validation_picker"):
            for column, option, icon in zip(st.columns(len(PROFILES)), PROFILES, picker_icons):
                selected = option["key"] == current
                item_label = _label(option, lang)
                column.button(
                    f"{item_label} · {app.tr(lang, 'selected')}" if selected else item_label,
                    icon=icon,
                    key=f"vcc_ext_{option['key']}",
                    width="stretch",
                    type="primary" if selected else "secondary",
                    on_click=st.session_state.update,
                    kwargs={"validation_test_item": option["key"]},
                )

        profile = _profile(str(current))
        from regulatory_basis import render_basis
        topic = {"related_substances": "impurity", "elemental_impurities": "element",
                 "nitrosamines": "special"}.get(current, "method")
        render_basis(lang, "validation", topic)
        from validation_excel_ui import render as render_excel_import
        render_excel_import(lang, str(profile["key"]), current_calculation_context())
        with st.expander("직접 입력·상세 설정" if ko else "Manual entry and detailed settings", expanded=False):
            preparation, results, evidence = st.tabs(
                [":material/science: 제조·농도", ":material/fact_check: 결과 판정", ":material/folder_open: 규제 근거"]
                if ko else [":material/science: Preparation", ":material/fact_check: Result checks", ":material/folder_open: Regulatory evidence"]
            )
            # The PDE action writes to preparation widgets, so render the evidence
            # tab before creating those widgets while displaying preparation first.
            with evidence:
                with st.expander("가이드라인·CTD 위치" if ko else "Guidelines and CTD locations", icon=":material/menu_book:"):
                    st.markdown(f'**{app.tr(lang, "regulatory_basis")}**  \n{profile["basis"]}')
                    st.markdown(f'**{app.tr(lang, "ctd_location")}**  \n{profile["ctd"]}')
                    st.caption(app.profile_copy(profile, "m14", lang))
                if profile["key"] == "related_substances":
                    with st.expander("PDE/TDI 기준농도" if ko else "PDE/TDI concentration", icon=":material/calculate:"):
                        render_related_pde_panel()
                if profile["key"] == "elemental_impurities":
                    with st.expander("Q3D 원소·허용농도" if ko else "Q3D elements and limits", icon=":material/biotech:"):
                        render_elemental_scope_panel()
                with st.expander("ICH Q14 분석법 개발 근거" if ko else "ICH Q14 procedure development", icon=":material/assignment:"):
                    render_q14_development_panel(profile)
            with preparation:
                app.mini_heading(app.tr(lang, "sample_prep"), "calculator", "teal")
                calc = concentration_review(profile)
                with st.expander("LOD·LOQ·직선성" if ko else "LOD, LOQ and linearity", icon=":material/ssid_chart:"):
                    notes = lod_review(float(calc["reference_conc"]), str(calc["unit"]), profile)
            with results:
                render_validation_results(profile, lang)

            calc["linearity_r2"] = st.session_state.get(f"ext_lod_{profile['key']}_r2")
            records = dict(st.session_state.get("calculation_basis_records", {}))
            records[str(profile["key"])] = dict(calc)
            st.session_state["calculation_basis_records"] = records
            if calc["evidence_status"] == "Unconfirmed":
                notes.append(f"{_label(profile, 'en')}: Source evidence is unconfirmed; numerical examples do not establish product/batch applicability.")
            if not calc["unit_comparable"]:
                notes.append(f"{_label(profile, 'en')}: Solution concentration is in ug/mL; the declared reference unit requires a supported conversion basis.")
            st.session_state["last_calc"] = calc
            st.session_state["last_risk_notes"] = notes

    def response_rows() -> pd.DataFrame:
        refresh_calculation_context()
        rows = original_response_rows()
        reviews = review_frame(include_gate=True)
        additions = []
        for key, record in st.session_state.get("calculation_basis_records", {}).items():
            if record.get("evidence_status") == "Unconfirmed":
                additions.append({
                    "Question": f"Please confirm source/version and calculation basis for {record.get('test_item', key)}.",
                    "Triggered by": "Unconfirmed calculation evidence; numerical agreement is not source confirmation",
                    "Evidence needed": calculation_missing_evidence_text(record.get("missing_evidence", [])) or "Record reviewer verification of cited source and applicable product/batch/method",
                    "CTD update": _profile(key)["ctd"],
                    "Owner": "Analytical / QC / CMC RA",
                })
        for _, row in reviews[reviews["Gate"] == "Review"].head(10).iterrows():
            additions.append(
                {
                    "Question": f"Please provide raw data and sample-preparation rationale for {row['Test item']} - {row['Item']}.",
                    "Triggered by": f"Validation gate review: {row['Result']} {row['Unit']} / rule {row['Rule']}",
                    "Evidence needed": str(row["Note"]),
                    "CTD update": str(row["CTD update"]),
                    "Owner": "Analytical / CMC RA",
                }
            )
        q14_reviews = q14_report_frame(include_gate=True)
        for _, row in q14_reviews[q14_reviews["Gate"] == "Review"].head(12).iterrows():
            additions.append(
                {
                    "Question": f"Please provide the ICH Q14 analytical procedure development rationale for {row['Test item']} - {row['Q14 check']}.",
                    "Triggered by": f"Q14 method setup review: {row['Status']} / {row['Risk']} risk",
                    "Evidence needed": str(row["Evidence to request"]),
                    "CTD update": str(row["CTD update"]),
                    "Owner": "Analytical Development / CMC RA",
                }
            )
        q3d_reviews = q3d_scope_report_frame()
        for _, row in q3d_reviews[q3d_reviews["Gate"] == "Review"].iterrows():
            additions.append(
                {
                    "Question": f"Please provide ICH Q3D source risk assessment, PDE/MDD basis, and ICP validation raw data for {row['Element']}.",
                    "Triggered by": f"Q3D Table 5.1 / {row['Route']} / {row['ICH Q3D class']} / included {row['Include']} / intentionally added {row.get('Intentionally added', False)}",
                    "Evidence needed": f"PDE {row['Route PDE entered (ug/day)']} ug/day, permitted concentration {row['Permitted concentration (ug/g)']} ug/g, LOQ/target {row['LOQ / target (%)']}%, recovery {row['Spike recovery (%)']}%, precision RSD {row['Precision RSD (%)']}%",
                    "CTD update": "3.2.P.5.3 / 3.2.P.5.5 / 3.2.P.5.6",
                    "Owner": "Analytical / Toxicology / CMC RA",
                }
            )
        related_frame = related_pde_report_frame()
        related = related_frame.attrs
        drug_substance = related.get("scope") == "substance"
        additions.append(
            {
                "Question": "Confirm the applicable impurity guideline, approved specification and QL evidence.",
                "Triggered by": f"Scope {related.get('scope', 'unconfirmed')} / QL vs reporting {related.get('comparison', 'pending')}",
                "Evidence needed": "Check source, intended use, dose, compound-specific limits and the qualification dossier.",
                "CTD update": ("3.2.S.3.2 / 3.2.S.4" if drug_substance else "3.2.P.5.5 / 3.2.P.5.6" if related else "Confirm substance or product"),
                "Owner": "Analytical / Toxicology / CMC RA",
            }
        )
        return pd.concat([rows, pd.DataFrame(additions)], ignore_index=True) if additions else rows

    def build_decision_packet(profile: dict[str, Any]) -> str:
        refresh_calculation_context()
        packet = original_build_decision_packet(profile)
        summary = app.markdown_table(summary_frame(), ["Test item", "Gate", "Review items", "Info items", "Result rows", "Regulatory basis", "CTD update"])
        q14_reviews = q14_report_frame(include_gate=True)
        q14_md = app.markdown_table(
            q14_reviews,
            ["Test item", "Q14 check", "Status", "Risk", "Gate", "Evidence status", "Source document", "Source version", "Source location", "Application scope", "Evidence reviewer", "Problem signal", "Evidence to request", "CTD update"],
        )
        reviews = review_frame(include_gate=True)
        review_md = app.markdown_table(reviews[reviews["Gate"] == "Review"], ["Test item", "Item", "Result", "Unit", "Rule", "Lower", "Upper", "Note", "CTD update"])
        related_pde = related_pde_report_frame()
        related_pde_md = "Scope unconfirmed or outside Q3A/B. No threshold applied.\n"
        if not related_pde.empty:
            meta = related_pde.attrs
            source = escape(" ".join(meta["source"].split())) or "unconfirmed"
            related_pde_md = (
                f"Scope {meta['scope']} · MDD {meta['dose']:g} mg/day · sample {meta['concentration']:g} mg/mL. "
                f"QL (% of active) {meta['ql'] if meta['ql'] is not None else 'missing'} · Q2(R2) 3.2.3.5 "
                f"comparison {meta['comparison']} at {meta['check_level']:g}% · "
                f"document reporting (%) {meta['reporting'] if meta['reporting'] is not None else 'missing'} · entered source {source}. "
                "Thresholds are for review only. Verify product limits and the validation protocol separately.\n\n"
                + app.markdown_table(related_pde,
                    ["Threshold", "Limit (%)", "Method concentration (ug/mL)", "Basis", "Gate"]))
        q3d_scope = q3d_scope_report_frame()
        q3d_scope_md = "Route-specific evidence unconfirmed for this product.\n" if q3d_scope.empty else app.markdown_table(
            q3d_scope,
            [
                "Route",
                "Include",
                "Intentionally added",
                "Element",
                "ICH Q3D class",
                "Default scope",
                "Route PDE entered (ug/day)",
                "Permitted concentration (ug/g)",
                "Control threshold concentration (ug/g)",
                "LOQ / target (%)",
                "Calculated LOQ vs control threshold (ug/g)",
                "Spike recovery (%)",
                "Precision RSD (%)",
                "Gate",
                "Note",
            ],
        )
        calculation_records = st.session_state.get("calculation_basis_records", {})
        calculation_md = app.markdown_table(calculation_basis_report_frame(calculation_records), ["Test item", "Field", "Value"]) if calculation_records else "Unconfirmed / not recorded. Open Calculation / Validation to record the source, version, and preparation basis.\n"
        extra = f"## ICH Q14 Analytical Procedure Development Check\n\n{q14_md}\n## Test-Specific Validation Summary\n\n{summary}\n### Calculation Sources and Preparation Basis\n\nNumerical gates check entered values only. Example values remain unconfirmed until source evidence and applicability are reviewed. Recovery evidence is recorded separately and is not an automatic concentration correction.\n\n{calculation_md}\n### Related Substance PDE/TDI Basis\n\n{related_pde_md}\n### ICH Q3D Elemental Impurity Scope\n\n{q3d_scope_md}\n### Validation Items Needing Review\n\n{review_md}\n"
        from regulatory_basis import reference_memo
        extra += "\nQ3D(R2) Tables 5.1 and A.2.1. Screening defaults and editable inputs require source review. "
        extra += "Verify total exposure and variability. The 30% control threshold is separate from method acceptance.\n"
        return packet.replace("## Response Memo Seed", extra + reference_memo() + "\n## Response Memo Seed")

    app.initialize_state = initialize_state
    app.render_validation = render_validation
    # The base memo must summarize the same active result tables as the UI.
    # Otherwise its legacy example tables can still show Pass after clearing
    # every result in the extension's native editor.
    app.validation_summary_frame = summary_frame
    app.response_rows = response_rows
    app.build_decision_packet = build_decision_packet
    app._vcc_validation_extension_applied = True
