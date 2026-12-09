"""Human-readable, bilingual TXT memos for the review studio.

Only display fields are selected. Internal record identities, dependency hashes,
build metadata and raw history are not exported. Source and reviewer wording is
preserved; generated labels describe recorded evidence without deciding a cause,
QA disposition or release suitability. This module performs no I/O or mutation.
"""
from __future__ import annotations

from typing import Any

import review_investigations as investigations


def _t(lang: str, ko: str, en: str) -> str:
    return ko if lang == "ko" else en


def _text(value: Any) -> str:
    """Keep source strings intact, including whitespace, qualifiers and zero."""
    if value is None:
        return ""
    if isinstance(value, (str, int, float, bool)):
        return str(value)
    if isinstance(value, list):
        return "\n".join(_text(item) for item in value)
    raise ValueError("Memo display fields must contain text or scalar values")


def _field(lines: list[str], label: str, value: Any, lang: str, blank: str | None = None) -> None:
    text = _text(value)
    if text == "":
        text = blank if blank is not None else _t(lang, "미기록", "Not recorded")
    lines.append(f"  {label}: {text}")


def _record_state(record: dict, lang: str) -> str:
    return _t(lang, "재검토 필요 · 이전 근거", "Recheck required · previous evidence") if record.get("stale") else _t(lang, "현재 입력 기준의 기록", "Recorded against current inputs")


def _metadata(lines: list[str], record: dict, lang: str) -> None:
    _field(lines, _t(lang, "기록 상태", "Record status"), _record_state(record, lang), lang)
    _field(lines, _t(lang, "검토자", "Reviewer"), record.get("reviewer"), lang)
    _field(lines, _t(lang, "기록 시각", "Recorded at"), record.get("at"), lang)


def _hypotheses(lines: list[str], story: dict, row: dict | None, lang: str) -> None:
    lines += ["", _t(lang, "원인 후보와 근거 방향", "Causal hypotheses and evidence direction")]
    hypotheses = row["hypotheses"] if row else {}
    labels = {
        "untested": _t(lang, "현재 검증 기록 없음 · 원인 미확정", "No current verification · cause unconfirmed"),
        "supported": _t(lang, "지지 근거 기록 있음 · 원인 미확정", "Supporting evidence recorded · cause unconfirmed"),
        "refuted": _t(lang, "반박 근거 기록 있음 · 원인 미확정", "Refuting evidence recorded · cause unconfirmed"),
        "mixed": _t(lang, "지지·반박 근거 공존 · 원인 미확정", "Supporting and refuting evidence coexist · cause unconfirmed"),
        "inconclusive": _t(lang, "판별 불충분 · 원인 미확정", "Inconclusive evidence · cause unconfirmed"),
    }
    if hypotheses:
        items = [(hypothesis, labels[investigations.hypothesis_assessment(row, hid)]) for hid, hypothesis in hypotheses.items()]
    else:
        items = [(hypothesis, labels["untested"]) for hypothesis in story.get("hypotheses", [])]
    if not items:
        lines.append(_t(lang, "원인 후보 미기록", "No causal hypotheses recorded"))
    for number, (hypothesis, assessment) in enumerate(items, 1):
        lines.append(f"{number}) {_text(hypothesis.get('title'))}")
        _field(lines, _t(lang, "근거 방향", "Evidence direction"), assessment, lang)
        _field(lines, _t(lang, "가능한 발생 경로", "Possible mechanism"), hypothesis.get("mechanism"), lang)
        _field(lines, _t(lang, "가설을 구분할 근거", "Discriminating evidence"), hypothesis.get("expected_evidence"), lang)


def _verifications(lines: list[str], row: dict | None, lang: str) -> None:
    lines += ["", _t(lang, "검증 기록", "Verification records")]
    records = row["verifications"] if row else []
    if not records:
        lines.append(_t(lang, "검증 기록 미기록", "No verification recorded"))
        return
    outcomes = {"supports": _t(lang, "가설 지지", "Supports the hypothesis"), "refutes": _t(lang, "가설 반박", "Refutes the hypothesis"),
                "inconclusive": _t(lang, "미결 · 추가 확인 필요", "Inconclusive · further checking needed")}
    current = sum(not record["stale"] for record in records)
    lines.append(_t(lang, f"현재 {current}건 / 재검토 {len(records) - current}건", f"{current} current / {len(records) - current} requiring recheck"))
    numbers = {hid: index for index, hid in enumerate(row["hypotheses"], 1)}
    for number, record in enumerate(records, 1):
        lines.append(_t(lang, f"검증 {number}", f"Verification {number}"))
        hypothesis = row["hypotheses"][record["hypothesis_id"]]
        _field(lines, _t(lang, "대상 원인 후보", "Hypothesis checked"), f"{numbers[record['hypothesis_id']]}) {hypothesis['title']}", lang)
        _field(lines, _t(lang, "확인 종류", "Outcome"), outcomes[record["outcome"]], lang)
        _field(lines, _t(lang, "검증 근거와 확인 내용", "Evidence and findings"), record["evidence"], lang)
        _metadata(lines, record, lang)


def _choice(lines: list[str], row: dict | None, lang: str) -> None:
    lines += ["", _t(lang, "값 선택", "Value selection")]
    choice = row.get("value_choice") if row else None
    if not choice:
        lines.append(_t(lang, "값 선택 미기록", "No value selection recorded"))
        return
    _field(lines, _t(lang, "선택 구분", "Selection type"),
           _t(lang, "잠정 선택 기록", "Provisional selection recorded") if choice["provisional"] else _t(lang, "최종 선택 기록 · 잠정 아님", "Final selection recorded · non-provisional"), lang)
    _field(lines, _t(lang, "선택값", "Selected value"), choice["value"], lang)
    _field(lines, _t(lang, "선택 사유와 근거", "Reason and evidence"), choice["reason"], lang)
    _metadata(lines, choice, lang)


def _impact(lines: list[str], row: dict | None, lang: str) -> None:
    lines += ["", _t(lang, "영향평가", "Impact assessment")]
    impact = row.get("impact") if row else None
    if not impact:
        lines.append(_t(lang, "영향평가 미기록", "No impact assessment recorded"))
        return
    _field(lines, _t(lang, "평가 내용", "Assessment"), impact["assessment"], lang)
    _field(lines, _t(lang, "평가 범위", "Assessed scope"), impact["scope"], lang)
    _metadata(lines, impact, lang)


def _closure(lines: list[str], row: dict | None, lang: str) -> None:
    lines += ["", _t(lang, "조사 종결", "Investigation closure")]
    closure = row.get("closure") if row else None
    if not closure:
        if row and row["closure_history"]:
            lines.append(_t(lang, "이전 종결 이후 다시 열린 조사 · 현재 종결 기록 없음", "Reopened after a previous closure · no current closure"))
        else:
            lines.append(_t(lang, "현재 종결 기록 없음", "No current closure recorded"))
        return
    dispositions = {
        "explained": _t(lang, "차이 설명과 근거 확인에 따른 종결", "Closed with evidence explaining the difference"),
        "corrected": _t(lang, "정정 근거 확인에 따른 종결", "Closed with correction evidence"),
        "limited": _t(lang, "한계·사용 제한을 둔 종결", "Closed with limitations and use restrictions"),
    }
    _field(lines, _t(lang, "종결 구분", "Disposition"), dispositions[closure["disposition"]], lang)
    _field(lines, _t(lang, "종결 사유와 근거", "Closure reason and evidence"), closure["reason"], lang)
    _field(lines, _t(lang, "남은 미확인·사용 제한", "Remaining uncertainty and use restrictions"), closure["limitations"], lang)
    _field(lines, _t(lang, "검토자", "Reviewer"), closure["reviewer"], lang)
    _field(lines, _t(lang, "기록 시각", "Recorded at"), closure["at"], lang)


def review_text(data: dict, state: dict, lang: str = "ko", story_id: str | None = None) -> str:
    """Return all topic memos, or one topic when ``story_id`` is supplied.

    ``state`` is the studio envelope containing ``case_name`` and keyed
    ``investigations``. Missing investigations are labelled unrecorded. Existing
    core records are validated before export so invalid closure claims do not
    become readable conclusions. Strings entered in sources and review records
    are not translated, normalized or replaced by numeric interpretations.
    """
    if not isinstance(data, dict) or not isinstance(state, dict):
        raise ValueError("Review data and studio state must be objects")
    if lang not in {"ko", "en"}:
        raise ValueError("Memo language must be ko or en")
    case_name = _text(data.get("name") or data.get("case"))
    saved_name = _text(state.get("case_name"))
    if case_name and saved_name and case_name != saved_name:
        raise ValueError("Studio state belongs to a different review case")
    if data.get("case_fingerprint") and state.get("case_fingerprint") and data["case_fingerprint"] != state["case_fingerprint"]:
        raise ValueError("Studio state belongs to a different case version")
    stories = data.get("stories", [])
    records = state.get("investigations", {})
    if not isinstance(stories, list) or not isinstance(records, dict) or any(not isinstance(story, dict) or not story.get("id") for story in stories):
        raise ValueError("Review topics and investigations have invalid shapes")
    selected = stories if story_id is None else [story for story in stories if story["id"] == story_id]
    if story_id is not None and not selected:
        raise ValueError("Unknown review topic")
    title = _t(lang, "ToxiGuard VCC 검토 메모", "ToxiGuard VCC review memo")
    name = saved_name or case_name or _t(lang, "사례 미지정", "Case not specified")
    lines = [title, "=" * len(title), _text(name),
             _t(lang, f"검토 범위: {'전체' if story_id is None else '선택한'} {len(selected)}개 주제", f"Review scope: {len(selected)} {'total' if story_id is None else 'selected'} topics"), "",
             _t(lang, "원문 사실·원인 후보·검증·값 선택·조사 종결은 별개 기록입니다. 원인 확정, QA 승인 및 출하 적합성은 이 메모에서 판정하지 않습니다.",
                      "Source facts, causal hypotheses, verifications, value selections and investigation closures are separate records. This memo does not determine a confirmed cause, QA approval or release suitability.")]
    if not selected:
        lines += ["", _t(lang, "연결된 검토 주제가 없습니다.", "No review topics are connected.")]
    for number, story in enumerate(selected, 1):
        row = records.get(story["id"])
        if row is not None:
            investigations.validate_state(row)
            if row["issue_id"] != story["id"]:
                raise ValueError("Investigation identity does not match the review topic")
        heading = f"{number}. {_text(story.get('title'))}"
        lines += ["", heading, "-" * len(heading)]
        if story.get("subtitle"):
            lines.append(_text(story["subtitle"]))
        status = _t(lang, "미기록", "Not recorded") if row is None else (_t(lang, "종결 기록됨", "Closure recorded") if row["status"] == "closed" else _t(lang, "열린 조사", "Open investigation"))
        _field(lines, _t(lang, "조사 상태", "Investigation status"), status, lang)
        lines += ["", _t(lang, "원문 사실", "Source facts")]
        facts = story.get("facts", [])
        if not facts:
            lines.append(_t(lang, "원문 사실 미기록", "No source facts recorded"))
        for fact in facts:
            lines.append("- " + _text(fact.get("label")))
            _field(lines, _t(lang, "원문 표기", "Original wording"), fact.get("value"), lang, blank=_t(lang, "공란 · 기재값 없음", "Blank · no reported value"))
            source = " · ".join(part for part in [_text(fact.get("source_id")), _text(fact.get("location"))] if part)
            _field(lines, _t(lang, "출처", "Source"), source, lang)
        _hypotheses(lines, story, row, lang)
        _verifications(lines, row, lang)
        _choice(lines, row, lang)
        _impact(lines, row, lang)
        _closure(lines, row, lang)
        lines += ["", _t(lang, "다음 조치", "Next action")]
        planned = story.get("impact", {}).get("next_action")
        _field(lines, _t(lang, "자료에 제시된 조치", "Action proposed in the case"), planned, lang)
    return "\n".join(lines) + "\n"
