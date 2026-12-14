"""Prepare a complete, cited method draft after a subject is identified.

This is documentary setup, not an execution record or laboratory approval.
Every operation returns a copy. A caller must archive an identified prior scope
before switching to another subject, market or source. Existing user recipes,
overrides and deliberately cleared seeded fields are retained.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any
from unicodedata import normalize

from analytical_workspace import MASS_MG, new_workspace, refresh_reviews, select_tests
from method_reference_defaults import resolve_catalog, seed_defaults

SETUP_KEY = "compendial_setup"
PREP_MARKER_KEY = "compendial_setup_markers"
KP_ID = "kr-telmisartan-api"
KP_URL = "https://www.mfds.go.kr/brd/m_211/down.do?brd_id=data0005&data_tp=A&file_seq=7&seq=14975"
KP_VERSION = "MFDS 2026-44 (2026-06-29)"
KP_REAGENT_URL = "https://www.mfds.go.kr/brd/m_211/down.do?brd_id=data0005&data_tp=A&file_seq=11&seq=14975#page=277"


class SetupScopeConflict(ValueError):
    """Archive the current identified workspace, then retry on a blank one."""


def _t(lang: str, ko: str, en: str) -> str:
    return ko if lang == "ko" else en


def _name(value: Any) -> str:
    return "".join(normalize("NFC", str(value or "")).casefold().split())


def requires_new_workspace(workspace: dict, profile: dict) -> bool:
    """Distinguish a first identity assignment from a genuine scope switch."""
    product = workspace.get("product", {})
    identified = any(product.get(field) for field in ("name", "api_name", "reference_key"))
    if identified:
        old = resolve_catalog(product, lang=profile.get("lang", "ko"))
        if old.get("material_type") != profile.get("material_type"):
            return True
        if old.get("id") != "unresolved" and profile.get("id") != "unresolved":
            return old["id"] != profile["id"] or bool(old.get("seed_allowed")) != bool(profile.get("seed_allowed"))
        before, after = old.get("context", {}), profile.get("context", {})
        return any(_name(before.get(field)) != _name(after.get(field)) for field in ("name", "api_name", "market", "dosage_form", "form", "reference_key"))
    # Source fields can survive removal of the product name. They still must not
    # silently become a specification for another subject.
    for record in workspace.get("tests", {}).values():
        saved = record.get("reference_default_context", {})
        if saved and saved.get("reference_id") != profile.get("id"):
            return True
    return False


def _kp_source(printed: int, pdf: int) -> dict:
    return {"source": "대한민국약전 · 텔미사르탄 각조", "source_url": KP_URL + f"#page={pdf}", "version": KP_VERSION,
            "location": f"별표 3 · Telmisartan · printed p.{printed} / PDF p.{pdf}",
            "status": "source_verified", "applicability": "pending"}


def _card(title: str, body: str, printed: int, pdf: int, kind: str = "source_derived") -> dict:
    return {"title": title, "body": body, "value_kind": kind, **_kp_source(printed, pdf)}


def _kp_cards(lang: str) -> dict[str, list[dict]]:
    # Annex 5, printed p.273 / PDF p.277, identifies 아세트산탈수물 as
    # (CH3CO)2O. It is acetic anhydride, not anhydrous/glacial acetic acid.
    return {
        "identity": [_card(_t(lang, "확인 방법", "Identification"),
            _t(lang, "IR 브롬화칼륨정제법: 표준품과 비교. 유연물질 LC법의 검액·표준액 주피크 유지시간도 비교합니다. IR 채취량·분광범위는 이 각조에서 미기재입니다.",
                     "IR potassium-bromide disc comparison with the reference standard; also compare main-peak retention times in the related-substances LC method. No IR quantity or spectral range is specified in this monograph."), 1166, 1167)],
        "assay": [
            _card(_t(lang, "시료와 비수 적정", "Sample and nonaqueous titration"),
                _t(lang, "약 190 mg. 포름산(무수) 5 mL와 아세트산탈수물(acetic anhydride) 75 mL를 사용하고 0.1 mol/L 과염소산으로 전위차적정합니다. 공시험을 보정합니다. 이 두 용매량은 80 mL 정용 원액이 아닙니다.",
                         "Approximately 190 mg; use anhydrous formic acid 5 mL and acetic anhydride (아세트산탈수물) 75 mL, then titrate potentiometrically with 0.1 mol/L perchloric acid and correct for the blank. These solvent quantities do not define an 80 mL volumetric stock."), 1167, 1168),
            _card(_t(lang, "정량 기준과 환산", "Assay basis and equivalence"),
                _t(lang, "건조물 기준 98.0–101.0%. 0.1 mol/L 과염소산 1 mL는 텔미사르탄 25.73 mg에 해당합니다. 실제 채취량·적정량·공시험·적정액 표정·건조감량은 별도 입력해야 합니다. 유연물질 LC 조제를 이 적정법에 사용하지 않습니다.",
                         "98.0–101.0% on the dried basis. Each mL of 0.1 mol/L perchloric acid is equivalent to 25.73 mg of telmisartan. Actual weighing, titre, blank, titrant standardization and loss on drying remain separate inputs. Do not transfer the related-substances LC preparation to this assay."), 1167, 1168)],
        "related_substances": [
            _card(_t(lang, "검액·표준액 조제", "Sample and reference preparation"),
                _t(lang, "검액: 약 100 mg + 메탄올 20 mL + 1 mol/L 수산화나트륨 100 µL, 초음파로 녹이고 메탄올로 40 mL 정용. 표준액: 표준품 100 mg을 같은 방식으로 40 mL로 하고 1 mL를 메탄올로 100 mL 정용. 차광하여 즉시 사용합니다.",
                         "Sample: approximately 100 mg, methanol 20 mL and 1 mol/L sodium hydroxide 100 µL; dissolve by sonication and dilute to 40 mL with methanol. Reference: prepare 100 mg RS similarly to 40 mL, then dilute 1 mL to 100 mL with methanol. Protect from light and use immediately."), 1166, 1167),
            _card(_t(lang, "LC 조건·이동상", "LC conditions and mobile phases"),
                _t(lang, "UV 230 nm; C18, 내경 약 4.0 mm × 길이 약 12.5 cm, 입자 5 µm; 약 40 °C; 1 mL/min; 검액·표준액 각 2 µL. A: 물 1000 mL에 인산이수소칼륨 2.0 g과 1-펜탄설폰산나트륨 3.8 g, 인산으로 pH 3.0. B: 아세토니트릴:메탄올 4:1. 시간(min)/A:B(vol%): 0–2/70:30; 2–27/70→20:30→80; 27–32/20:80; 32–32.1/70:30; 32.1–37/70:30.",
                         "UV 230 nm; C18, approximately 4.0 mm ID × 12.5 cm, 5 µm particles; around 40 °C; 1 mL/min; sample/reference injections 2 µL. A: potassium dihydrogen phosphate 2.0 g and sodium 1-pentanesulfonate 3.8 g in water 1000 mL, adjusted to pH 3.0 with phosphoric acid. B: acetonitrile:methanol 4:1. Time (min)/A:B (vol%): 0–2/70:30; 2–27/70→20:30→80; 27–32/20:80; 32–32.1/70:30; 32.1–37/70:30."), 1167, 1168),
            _card(_t(lang, "시스템적합성", "System suitability"),
                _t(lang, "텔미사르탄과 유연물질 II 분리도 ≥3.0, 유연물질 II 대칭계수 0.9–1.5. 표준액 2 µL씩 6회 주입, 텔미사르탄 피크면적 RSD ≤5.0%. 성능 확인용 용액은 각조 원문을 따릅니다. 이 반복 주입은 독립 검액 조제 정밀성 검증이 아닙니다.",
                         "Telmisartan/related substance II resolution ≥3.0; related substance II symmetry 0.9–1.5. Six 2 µL standard injections: telmisartan peak-area RSD ≤5.0%. Follow the monograph for the performance solution. Repeated injections are separate from precision using independently prepared samples."), 1167, 1168),
            _card(_t(lang, "명목 조제농도 · 계산", "Nominal preparation concentrations · calculated"),
                _t(lang, "검액 100 mg / 40 mL = 2.5 mg/mL. 표준액 100 mg / 40 mL × 1/100 = 25 µg/mL. 채취량 산술이며 실제 표준품 역가·수분·회수율을 반영한 농도가 아닙니다. 유연물질의 AS 정의를 임의 해석하여 배치 결과를 계산하지 않습니다.",
                         "Sample: 100 mg / 40 mL = 2.5 mg/mL. Reference: 100 mg / 40 mL × 1/100 = 25 µg/mL. These are nominal mass/volume calculations, without assigned RS potency, water or recovery. Do not reinterpret the monograph's AS definition to calculate a batch result."), 1166, 1167, "calculated_nominal")],
        "water": [_card(_t(lang, "건조감량", "Loss on drying"),
            _t(lang, "1 g, 105 °C, 1.5% 이하. 각조의 건조 시간은 미기재이며 임의로 채우지 않습니다. Karl Fischer 수분 시험과 구별합니다.",
                     "1 g at 105 °C; not more than 1.5%. No drying duration is specified in this monograph; leave it unfilled. This is separate from Karl Fischer water determination."), 1167, 1168)],
    }


def _kp_metrics(lang: str) -> dict[str, list[dict]]:
    """Display-only summaries of source settings, never typed result inputs."""
    def metric(label: str, value: str, detail: str, printed: int = 1167, pdf: int = 1168) -> dict:
        return {"label": label, "value": value, "detail": detail, "value_kind": "source_derived", **_kp_source(printed, pdf)}

    return {
        "identity": [
            metric(_t(lang, "IR 확인", "IR identity"), _t(lang, "KBr · 표준품 비교", "KBr · reference comparison"),
                   _t(lang, "채취량·분광범위 미기재", "Quantity and spectral range not specified"), 1166, 1167),
            metric(_t(lang, "LC 확인", "LC identity"), _t(lang, "주피크 유지시간 비교", "Main-peak retention times"),
                   _t(lang, "유연물질법의 검액·표준액 비교", "Compare sample and reference in the related-substances method"), 1166, 1167)],
        "assay": [
            metric(_t(lang, "시료량", "Sample amount"), _t(lang, "약 190 mg", "Approx. 190 mg"),
                   _t(lang, "비수 전위차적정", "Nonaqueous potentiometric titration")),
            metric(_t(lang, "포름산 · 아세트산탈수물", "Formic acid · acetic anhydride"), "5 mL + 75 mL",
                   _t(lang, "포름산(무수) · 아세트산탈수물; 80 mL 정용 아님", "Anhydrous formic acid · acetic anhydride; not an 80 mL volumetric stock")),
            metric(_t(lang, "과염소산 적정액", "Perchloric-acid titrant"), "0.1 mol/L",
                   _t(lang, "공시험 보정", "Blank correction")),
            metric(_t(lang, "텔미사르탄 당량", "Telmisartan equivalence"), "25.73 mg / mL",
                   _t(lang, "0.1 mol/L 과염소산 1 mL당", "Per mL of 0.1 mol/L perchloric acid")),
            metric(_t(lang, "건조물 함량 기준", "Dried-basis assay criterion"), "98.0–101.0%",
                   _t(lang, "실제 건조감량·적정액 표정값 별도", "Actual loss on drying and titrant standardization remain separate"))],
        "related_substances": [
            metric(_t(lang, "검액 조제", "Sample preparation"), _t(lang, "약 100 mg → 40 mL", "Approx. 100 mg → 40 mL"),
                   _t(lang, "메탄올 정용 · 차광 · 즉시 사용", "Methanol to volume · protect from light · use immediately"), 1166, 1167),
            metric(_t(lang, "표준액 조제", "Reference preparation"), "100 mg → 40 mL → 1/100",
                   _t(lang, "1 mL를 100 mL 정용 · 실제 표준품 역가 별도", "Dilute 1 mL to 100 mL · assigned RS potency remains separate"), 1166, 1167),
            metric(_t(lang, "검출 · 주입량", "Detection · injection"), "230 nm · 2 µL",
                   _t(lang, "UV · 검액·표준액 각각 주입", "UV · inject sample and reference separately")),
            metric(_t(lang, "컬럼", "Column"), _t(lang, "C18 · 약 4.0 × 125 mm", "C18 · approx. 4.0 × 125 mm"),
                   _t(lang, "입자 5 µm · 원문 길이 약 12.5 cm", "5 µm particles · source length approximately 12.5 cm")),
            metric(_t(lang, "컬럼 온도 · 유량", "Column temperature · flow"), _t(lang, "약 40 °C · 1 mL/min", "Around 40 °C · 1 mL/min"),
                   _t(lang, "기울기 용리는 세부 조건에서 확인", "See detailed conditions for the gradient")),
            metric(_t(lang, "시스템적합성", "System suitability"), "Rs ≥3.0 · RSD ≤5.0%",
                   _t(lang, "유연물질 II 대칭계수 0.9–1.5 · 표준액 6회 주입", "Related substance II symmetry 0.9–1.5 · six standard injections"))],
        "water": [
            metric(_t(lang, "검체량", "Sample quantity"), "1 g", _t(lang, "건조감량 시험", "Loss-on-drying test")),
            metric(_t(lang, "건조 온도", "Drying temperature"), "105 °C", _t(lang, "각조 조건", "Monograph condition")),
            metric(_t(lang, "건조감량 한도", "Loss-on-drying limit"), "≤1.5%", _t(lang, "Karl Fischer 수분과 구별", "Separate from Karl Fischer water")),
            metric(_t(lang, "건조 시간", "Drying duration"), _t(lang, "미기재", "Not specified"), _t(lang, "각조에 없는 시간을 추정하지 않음", "Do not infer a duration absent from the monograph"))],
    }


def _origin(field: str, source: dict, note: str, **extra) -> dict:
    return {"field": field, "value_kind": "source_derived", **source, "basis_note": note, **extra}


def _method_preparation(record: dict, text: str, source: dict) -> None:
    markers = record.setdefault("reference_default_markers", {})
    if "preparation" in markers:
        return
    owned = any(row.get("field") == "preparation" for row in record.get("input_sources", []))
    preserved = record.get("preparation") not in (None, "") or owned
    markers["preparation"] = {"profile_id": KP_ID, "action": "preserved_existing" if preserved else "seeded"}
    if not preserved:
        record["preparation"] = text
        record.setdefault("input_sources", []).append(_origin("preparation", source, "Compendial setup; actual execution and applicability remain unconfirmed."))


def _seed_preparation(prep: dict, amount_mg: float, stock_ml: float | None, steps: list[dict], source: dict,
                      lang: str, approximate: bool = False) -> bool:
    """Seed a coherent untouched recipe; convert only exact mass units."""
    markers = prep.setdefault(PREP_MARKER_KEY, {})
    if markers:
        return False
    unit = prep.get("amount_unit", "mg")
    target = {"amount": amount_mg / MASS_MG[unit] if unit in MASS_MG else None,
              "stock_ml": stock_ml, "steps": deepcopy(steps)}
    owned = {origin.get("field") for origin in prep.get("input_sources", [])}
    conflict = unit not in MASS_MG or prep.get("basis") != "direct_analyte"
    conflict = conflict or bool(owned) or any(prep.get(field) for field in ("source", "version", "location", "basis_note"))
    conflict = conflict or prep.get("value_kind", "entered") != "entered"
    for field, expected in target.items():
        current = prep.get(field)
        empty = current is None or current == "" or (field == "steps" and current == [])
        if field in owned or (not empty and current != expected):
            conflict = True
    for field in target:
        markers[field] = {"profile_id": KP_ID, "action": "preserved_existing" if conflict else "seeded"}
    if conflict:
        return False
    note = _t(lang, "약전의 명목 조제 설정입니다. 실제 채취량·표준품 역가·수분·추출률·회수율은 별도 확인합니다.",
              "Nominal monograph setup. Actual weighing, assigned RS potency, water, extraction and recovery remain separate.")
    for field, expected in target.items():
        # None stock and empty steps describe the absence of a source setting,
        # not new measured inputs; leave them without fabricated provenance.
        if expected is None or expected == []:
            continue
        prep[field] = deepcopy(expected)
        prep.setdefault("input_sources", []).append(_origin(field, source, note, approximate=approximate if field == "amount" else False,
                                                           source_amount_mg=amount_mg if field == "amount" else None))
    for field, value in (("source", source["source"] + "\n" + source["source_url"]), ("version", source["version"]),
                         ("location", source["location"]), ("basis_note", note)):
        if prep.get(field) in (None, "") and field not in owned:
            prep[field] = value
    if prep.get("value_kind") == "entered":
        # Only a newly seeded, coherent recipe receives this provenance kind.
        prep["value_kind"] = "source_derived"
    return True


def _source_recipe_compatible(record: dict, method: dict, preparation: str) -> bool:
    expected = {**method["fields"], "preparation": preparation}
    return all(record.get(field) in (None, "") or record.get(field) == expected.get(field)
               for field in ("specification", "procedure", "preparation", "sst"))


def initialize_identified_case(workspace: dict, profile: dict, lang: str = "ko") -> dict:
    """Seed all supported source tests; require explicit archiving on switches."""
    if lang not in {"ko", "en"} or not isinstance(workspace, dict) or not isinstance(profile, dict):
        raise ValueError("Use a workspace, resolved profile and ko/en language")
    if requires_new_workspace(workspace, profile):
        raise SetupScopeConflict("subject_switch_requires_archive")
    result = deepcopy(workspace)
    context = profile.get("context", {})
    product = result["product"]
    product["material_type"] = context.get("material_type", profile.get("material_type", "api"))
    for field in ("name", "api_name", "market", "dosage_form", "form"):
        if not product.get(field) and context.get(field):
            product[field] = context[field]
    if profile.get("seed_allowed"):
        product["reference_key"] = profile["id"]
    keys = list(profile.get("tests", {})) if profile.get("seed_allowed") else []
    if keys:
        select_tests(result, list(dict.fromkeys([*result["selected"], *keys])))
        for key in keys:
            result = seed_defaults(result, key, profile, lang)
    cards: dict[str, list[dict]] = {}
    if profile.get("id") == KP_ID and profile.get("seed_allowed"):
        cards = _kp_cards(lang)
        preparation_texts = {"assay": cards["assay"][0]["body"], "related_substances": cards["related_substances"][0]["body"], "water": cards["water"][0]["body"]}
        for key, text in preparation_texts.items():
            card = cards[key][0]
            _method_preparation(result["tests"][key], text, {field: card[field] for field in ("source", "source_url", "version", "location", "status", "applicability")})
        if _source_recipe_compatible(result["tests"]["assay"], profile["tests"]["assay"], preparation_texts["assay"]):
            _seed_preparation(result["tests"]["assay"]["sample"], 190.0, None, [], _kp_source(1167, 1168), lang, approximate=True)
        if _source_recipe_compatible(result["tests"]["related_substances"], profile["tests"]["related_substances"], preparation_texts["related_substances"]):
            _seed_preparation(result["tests"]["related_substances"]["sample"], 100.0, 40.0, [], _kp_source(1166, 1167), lang, approximate=True)
            _seed_preparation(result["tests"]["related_substances"]["reference"], 100.0, 40.0, [{"aliquot_ml": 1.0, "final_ml": 100.0}], _kp_source(1166, 1167), lang)
        if _source_recipe_compatible(result["tests"]["water"], profile["tests"]["water"], preparation_texts["water"]):
            _seed_preparation(result["tests"]["water"]["sample"], 1000.0, None, [], _kp_source(1167, 1168), lang)
        cards["assay"][0]["supporting_sources"] = [{"source": "대한민국약전 별표 5 · 아세트산탈수물 (CH3CO)2O", "source_url": KP_REAGENT_URL,
                                                  "version": KP_VERSION, "location": "printed p.273 / PDF p.277", "status": "source_verified", "applicability": "pending"}]
    else:
        for key in keys:
            method = profile["tests"][key]
            source = method["provenance"][0]
            cards[key] = [{"title": _t(lang, "확인한 문서 기준", "Documented reference"),
                           "body": "\n".join(value for field, value in method["fields"].items() if field in {"specification", "procedure"} and value),
                           "value_kind": "source_derived", **source}]
    previous = result.get(SETUP_KEY, {})
    from dp_method_settings import conditions, parameter_rows
    dp_metrics = {}
    if product.get("material_type") == "finished_product":
        for key in keys:
            variants = conditions(profile.get("id", ""), key)
            target = result["tests"][key]
            if len(variants) > 1 and not target.get("documentary_variant_key"):
                target["source_variant_pending"] = True
                target.setdefault("documentary_source_overview", deepcopy(profile["tests"][key]["fields"]))
                for field in ("specification", "procedure", "preparation", "sst"):
                    marker = target.get("reference_default_markers", {}).get(field, {})
                    if marker.get("action") == "seeded" and target.get(field) == profile["tests"][key]["fields"].get(field):
                        target[field] = ""
                cards[key] = []
            elif target.get("documentary_variant") or len(variants) == 1:
                variant = target.get("documentary_variant") or variants[0]
                dp_metrics[key] = parameter_rows(variant, lang)
                cards[key] = [{"title": variant.get("title_ko", variant.get("title", "")), "body": variant.get("body", ""),
                    "value_kind": "source_derived", **{field: variant.get(field, "") for field in ("source", "source_url", "version", "location")}, "applicability": "pending",
                    "supporting_sources": deepcopy(variant.get("supporting_sources", []))}]
    if keys and (not previous or previous.get("profile_id") != profile.get("id")):
        result["active_method_test"] = "assay" if "assay" in keys else keys[0]
    result[SETUP_KEY] = {"profile_id": profile.get("id", "unresolved"), "name": product.get("name", ""),
                         "material_type": product["material_type"], "market": product.get("market", ""),
                         "status": "source_ready" if keys else "source_pending", "test_keys": keys,
                         "condition_cards": cards, "provenance": deepcopy(profile.get("provenance", [])),
                         "metrics": _kp_metrics(lang) if profile.get("id") == KP_ID and profile.get("seed_allowed") else dp_metrics,
                         "applicability": "pending", "scope_issues": deepcopy(profile.get("scope_issues", [])),
                         "notes": [_t(lang, "약전의 문서 설정을 준비했습니다. 실제 배치 실행·시험실 적용성·표준품 CoA·QC 사용 승인은 별도입니다.",
                                      "Documentary setup only. Actual batch execution, laboratory applicability, RS CoA and QC approval remain separate.")]}
    if cards.get("assay", [{}])[0].get("supporting_sources"):
        result[SETUP_KEY]["provenance"].extend(deepcopy(cards["assay"][0]["supporting_sources"]))
    refresh_reviews(result)
    return result


def prepare_setup(workspace: dict, substance: str = "", material_type: str = "api", market: str = "KR", form: str = "", lang: str = "ko", *, name: str | None = None) -> dict:
    """Identify a subject and prepare every available test in one operation.

    ``name`` is an alias for ``substance``. On SetupScopeConflict, the UI can
    archive the original workspace and retry this call with ``new_workspace()``.
    No original workspace is changed, including on rejection or unknown names.
    """
    if name is not None:
        if substance and substance != name:
            raise ValueError("Use one subject name")
        substance = name
    if not isinstance(substance, str) or not substance.strip() or len(substance) > 256:
        raise ValueError("Enter a subject name")
    if material_type not in {"api", "finished_product", "excipient", "starting_material"}:
        raise ValueError("Unknown material type")
    context = {"material_type": material_type, "name": substance.strip(), "market": market,
               "api_name": substance.strip() if material_type == "api" else ""}
    context["dosage_form" if material_type == "finished_product" else "form"] = form
    return initialize_identified_case(workspace, resolve_catalog(context, lang), lang)
