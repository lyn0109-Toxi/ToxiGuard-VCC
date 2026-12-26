"""Source-linked triage of extracted text, separate from numerical decisions.

Fit only on the small authored example set below. No upload is used to fit
the model or retained in the process-wide model cache.
"""
from __future__ import annotations

from collections import Counter
from functools import lru_cache
import re
import unicodedata

from ctd_metrics import MAX_ENTRIES
from ctd_outcomes import _ocr
from ctd_review import MAX_GAP_RISKS

from evidence_clauses import denied, statements

BUILD = "document-alerts-2.4"
PURPOSE = "locate_unresolved_evidence_and_trend_statements_for_review"
MAX_EXAMPLES = 30  # Per category. Keep counting and screening after this limit.
MIN_SIMILARITY = 0.43
MIN_MARGIN = 0.08

# Positive and counter-examples are synthetic, never historical outcomes.
EXAMPLES = {
    "validation": (
        "시험법 변경 후 재밸리데이션을 실시하지 않았다",
        "시험방법 변경 후 재밸리데이션이 완료되지 않았다",
        "변경된 시험방법의 밸리데이션이 미완료 상태이다",
        "시험법 밸리데이션 자료가 누락되었다",
        "분석법 검증이 완료되지 않았다",
        "정밀성 시험이 허용기준을 충족하지 못했다",
        "정확성 평가 결과가 허용기준을 벗어났다",
        "The revised method has not been validated",
        "Revalidation is pending after the method change",
        "Method validation remains incomplete",
        "The validation report is missing",
        "This procedure lacks a validation report",
        "The method lacks validation evidence",
        "Precision failed the acceptance criteria",
        "Accuracy did not meet acceptance criteria",
    ),
    "stability": (
        "장기 안정성 시험에서 유연물질이 지속적으로 증가했다",
        "보관 중 불순물이 증가하는 경향을 보였다",
        "불순물 함량이 규격 상한에 근접하였다",
        "안정성 시험에서 함량이 지속적으로 감소했다",
        "장기 보관 중 용출률이 감소하고 있다",
        "Impurity levels increased during storage",
        "Related substances showed an increasing trend",
        "Impurity levels approached the specification limit",
        "Assay decreased over time in the stability study",
        "Dissolution declined during storage",
    ),
    "investigation": (
        "일탈 원인 조사가 아직 진행 중이다",
        "일탈 조사가 종결되지 않았다",
        "기준 일탈 원인이 확인되지 않았다",
        "시정 및 예방조치가 미완료 상태이다",
        "재시험 결과와 최초 시험 결과가 일치하지 않았다",
        "The deviation investigation remains open",
        "The deviation investigation is open",
        "The deviation investigation is ongoing",
        "The out of specification investigation is ongoing",
        "OOS root cause has not been identified",
        "일탈의 근본 원인을 규명하지 못하였다",
        "Corrective action is overdue",
        "Retest results differ from the original test results",
    ),
    "evidence": (
        "안정성 자료가 누락되었다",
        "서명된 출하 성적서 제출을 연기하기로 결정했다",
        "품질 관련 증빙 제출을 보류한 상태이다",
        "시험 성적서가 첨부 목록에서 빠졌다",
        "나머지 시험 기록은 차기 제출본에 반영할 예정이다",
        "원자료가 확보되지 않았다",
        "추가 자료 제출이 지연되고 있다",
        "배치 시험 성적서를 추후 제출할 예정이다",
        "제조기록서가 첨부되지 않았다",
        "추가 자료를 기한 내 제출하지 못했다",
        "안정성 자료를 제출하지 못했습니다",
        "The analytical records are yet to be supplied",
        "The test records have yet to be submitted",
        "Supporting data are missing",
        "Stability data have not been submitted",
        "The raw data are unavailable",
        "The certificate of analysis will be provided later",
        "Submission of additional data has been delayed",
    ),
    "neutral": (
        "밸리데이션", "시험방법 변경", "안정성 시험", "유연물질", "일탈 조사", "정확성 평가",
        "시험법 변경 후 재밸리데이션을 완료했다", "변경된 시험방법의 밸리데이션이 완료되었다",
        "정밀성 시험이 허용기준을 충족하였다", "시험 결과가 허용기준을 벗어나지 않았다",
        "안정성 시험에서 함량이 감소하지 않았다", "유연물질이 증가하지 않았다",
        "일탈 조사가 종결되었다", "기준 일탈은 없었다", "자료 제출을 완료하였다",
        "The procedure has a validation report", "The records have been supplied",
        "일탈의 근본 원인을 규명했다", "안정성 자료를 이미 제출했다",
        "Method validation", "Acceptance criteria", "Stability study", "Impurity levels",
        "Deviation investigation", "Corrective action", "Method change", "Test results",
        "The revised method has been validated", "Precision met the acceptance criteria",
        "Assay did not decrease over time", "No increasing trend in related substances",
        "Impurity levels did not increase during storage", "No deviations were observed",
        "The deviation investigation is closed", "All data have been submitted",
        "The validation report is available", "No data are missing",
        "All impurities comply with the specification limit",
        "Related substances remained within specification throughout storage",
    ),
}

# A shared technical noun or heading alone is insufficient for an alert.
_CUES = {
    "validation": r"미완료|누락|하지\s*않|되지\s*않|못했|못하|벗어|미실시|미수행|\b(?:not|pending|incomplete|missing|failed|lacks?)\b",
    "stability": r"증가|감소|근접|상승|저하|하락|\b(?:increas|decreas|approach|declin|ris[ei]|fell)",
    "investigation": r"진행\s*중|미완료|미해결|않|지연|미종결|규명하지\s*못|\b(?:ongoing|open|not|overdue|differ|pending|unresolved)\b",
    "evidence": r"누락|않|지연|추후|미제출|미확보|제출하지\s*못|\b(?:missing|not|unavailable|later|delayed|yet to be (?:supplied|provided|submitted|received|attached))\b",
}

# Negation alone ("probabilities have not been estimated") does not
# identify a deliverable. Require a reference to material to be supplied.
_EVIDENCE_SUBJECT = re.compile(
    r"자료|성적서|기록|보고서|근거|문서|데이터|증빙|첨부|제출|증명서|시험결과"
    r"|\b(?:data|evidence|records?|documents?|documentation|certificates?|reports?|"
    r"files?|attachments?|appendices|appendix|results?|submission|CoA|dossier)\b", re.I)


# A second route requires BOTH a subject and explicit state within a short
# statement and a match to that specific class. Never lower global cutoffs.
_CONTEXT = {
    "evidence": (
        r"자료|성적서|기록|보고서|문서|증빙|제출|첨부|크로마토그램|\b(?:data|chromatograms?|records?|documents?|reports?|certificates?|coa|submission|analytical package)\b",
        r"(?:받지|수령하지|전달받지|제공받지)\s*못(?:했|하|한)|포함되지\s*않"
        r"|\b(?:yet to (?:send|supply|provide|submit|deliver)|not (?:yet )?(?:been )?received)\b"
        r"|미뤘|미루었|미뤄|연기(?:했|하|되|된|됐)|보류(?:했|하|되|된)|빠졌|누락(?:되|됐)|(?:제출본|신청서|제출자료)에서\s*제외(?:되|됐)|제출되지\s*않|차기\s*제출본에\s*포함"
        r"|\b(?:omitted|left out|deferred|postponed|missing|unavailable|not (?:yet )?(?:been )?(?:provided|submitted|attached|included)|(?:subsequent|next) amendment)\b"),
    "investigation": (
        r"일탈|편차|근본\s*원인|원인\s*조사|시정\s*조치|\b(?:oos|deviation|investigations?|root cause|corrective action)\b",
        r"진행\s*중|미종결|미해결|종결되지\s*않|원인.{0,14}(?:밝혀지지\s*않|(?:찾지|규명하지|확인하지)\s*못)|조사\s*중|결론.{0,12}(?:기다리|나오지\s*않)"
        r"|\b(?:open|ongoing|in progress|pending|unresolved|no closure|yet to close|not (?:yet )?(?:been )?(?:closed|determined|identified))\b"),
    "validation": (
        r"밸리데이션|(?:분석법|시험법|시험방법).{0,32}검증|정밀성|정확성|\b(?:(?:re)?validat(?:ion|ed|ing)|accuracy|precision)\b",
        r"(?:검증|밸리데이션)(?:이|은|도)?\s*(?:아직\s*)?남아\s*있"
        r"|미완료|미실시|끝나지\s*않|완료되지\s*않|완료하지\s*못|미달"
        r"|\b(?:incomplete|pending|not (?:yet )?(?:been )?(?:completed|validated)|awaits? .{0,18}validation|failed)\b"),
    "stability": (
        r"유연물질|관련\s*물질|불순물|분해물|\b(?:impurit(?:y|ies)|related substances|degradants?)\b",
        r"높아졌|증가(?:했|하|한)|상승(?:했|하|한)|\b(?:rose|risen|rising|climbed|increased)\b"),
}
_CONTEXT = {key: (re.compile(subject, re.I), re.compile(state, re.I))
            for key, (subject, state) in _CONTEXT.items()}
_STORAGE = re.compile(r"보관|안정성|\b(?:storage|stability|over time)\b", re.I)


def _context_match(text):
    if len(text) > 240:
        return None
    # A trend needs a measurement subject and a storage context. Likewise
    # an unresolved cause must be tied to an actual deviation or investigation.
    matches = [key for key, (subject, state) in _CONTEXT.items()
               if subject.search(text) and state.search(text)
               and (key != "stability" or _STORAGE.search(text))]
    return matches[0] if len(matches) == 1 else None


@lru_cache(maxsize=1)
def _model():
    """One nearest neighbour by cosine distance in character TF-IDF space."""
    from sklearn.feature_extraction.text import TfidfVectorizer

    labels, texts = zip(*((key, example) for key, group in EXAMPLES.items() for example in group))
    vectorizer = TfidfVectorizer(analyzer="char", ngram_range=(2, 5), sublinear_tf=True)
    vectors = vectorizer.fit_transform(texts)
    return vectorizer, vectors.T, labels


def _classify(batch):
    vectorizer, examples, labels = _model()
    texts = [" ".join(unicodedata.normalize("NFC", row[-1]).split()) for row in batch]
    # A sparse dot product of L2-normalised vectors is cosine similarity.
    scores = (vectorizer.transform(texts) @ examples).toarray()
    for row, text, values in zip(batch, texts, scores):
        if denied(text):
            continue
        best = int(values.argmax())
        label = labels[best]
        if (label != "neutral" and values[best] >= MIN_SIMILARITY and re.search(_CUES[label], text, re.I)
                and (label != "validation" or re.search(r"밸리데이션|시험법|시험방법|분석법|검증|정확성|정밀성|validat|method|accuracy|precision", text, re.I))
                and (label != "evidence" or _EVIDENCE_SUBJECT.search(text))):
            runner_up = max(score for key, score in zip(labels, values) if key != label)
            if values[best] - runner_up >= MIN_MARGIN:
                yield label, row, round(float(values[best]), 3), "similarity"
                continue
        key = _context_match(text)
        if key:
            score = max(float(s) for k, s in zip(labels, values) if k == key)
            if score >= .20:
                yield key, row, round(score, 3), "context"


def _passages(text):
    """Keep offsets into unnormalised units, including long single-line sources."""
    for start, part in statements(text):
        end = start + len(part)
        while end - start > 420:
            yield start, text[start:start + 420]
            start += 340
        yield start, text[start:end]


def _source(item):
    return {key: item.get(key, "") for key in ("document_id", "document_name", "location", "excerpt", "source_ref")}


def screen_documents(records, report, metrics, intelligence):
    """Scan every extracted unit independently of the CTD checklist filter."""
    counts = Counter()
    signals = []
    coverage = []
    limited = bool(report.get("limited") or intelligence.get("limited") or len(metrics) >= MAX_ENTRIES)

    def add(category, method, sources, **details):
        counts[category] += 1
        if counts[category] <= MAX_EXAMPLES:
            signals.append({"category": category, "method": method, "sources": sources,
                            "status": "review_required", "ocr_unverified": any(_ocr(source) for source in sources), **details})

    for metric in metrics:
        if metric.get("comparison") == "outside" and not _ocr(metric):
            add("outside", "rule", [_source(metric)], **{key: metric.get(key, "") for key in
                                                        ("test", "batch", "criterion", "result", "unit", "basis")})
    for conflict in intelligence.get("profile_conflicts", []):
        add("identity", "rule", [_source(item) for item in conflict["evidence"]], field=conflict["field"],
            values=conflict["values"])

    pending = []
    seen = set()
    classified = set()

    def flush():
        for category, (doc, unit, index, offset, passage), score, route in _classify(pending):
            # Keep separate findings in a paragraph. Only merge the same cue
            # encountered twice in overlapping windows of a long statement.
            match = (_CONTEXT[category][1].search(passage) if route == "context"
                     else re.search(_CUES[category], passage, re.I))
            # Stem matching belongs to the detector. Quote a whole source word.
            cue = ""
            if match:
                end = match.end()
                while end < len(passage) and passage[end].isalpha():
                    end += 1
                cue = passage[match.start():end]
            token = (doc["file_id"], index, offset + (match.start() if match else 0), category)
            if token in seen:
                continue
            seen.add(token)
            classified.add((doc["file_id"], unit.get("location", ""), passage.strip()))
            source = {"document_name": doc["name"], "document_id": doc["file_id"],
                      "location": unit.get("location", ""), "source_ref": unit.get("source_ref", {}),
                      "unit_index": index, "offset": offset, "excerpt": passage}
            add(category, "ml", [source], similarity=score, cue=cue, route=route)
        pending.clear()

    ml_available = True
    try:
        _model()
    except (ImportError, OSError):
        ml_available = False
    for doc in records:
        result = doc["result"]
        units = result.get("units", [])
        partial = bool(result.get("status") != "ok" or not units or result.get("truncated")
                       or result.get("unreadable_pages") or result.get("figure_ocr_pending_regions")
                       or result.get("figure_ocr_failed_regions") or result.get("figure_ocr_unavailable_regions"))
        count = chars = ocr = 0
        for index, unit in enumerate(units):
            text = unit.get("text", "")
            if not text.strip():
                continue
            partial |= bool(unit.get("truncated") or unit.get("complete") is False)
            count += 1
            chars += len(text)
            ocr += int(_ocr(unit.get("source_ref", {})))
            if ml_available:
                for offset, passage in _passages(text):
                    pending.append((doc, unit, index, offset, passage))
                    if len(pending) >= 256:
                        flush()
        limited |= partial or not count
        coverage.append({"name": doc["name"], "document_id": doc["file_id"], "units": count,
                         "characters": chars, "ocr_units": ocr, "partial": partial or not count})
    if pending:
        flush()

    # Keep explicit gap mentions from the existing, scoped CTD rule engine.
    # Avoid counting the same evidence twice when ML located it as well.
    gaps = [r for r in report.get("risks", []) if r["id"].startswith("reported_gap_")]
    for gap in gaps:
        if not denied(gap["excerpt"]) and (gap["document_id"], gap["location"], gap["excerpt"].strip()) not in classified:
            add("gap", "rule", [_source(gap)])
    return {"build": BUILD, "status": "review_required", "ml_available": ml_available,
            "ml_purpose": PURPOSE, "score_type": "text_similarity",
            "model": "TF-IDF / 1-NN", "training": "synthetic_ko_en", "scope": report.get("scope"),
            "coverage": coverage, "limited": limited or len(gaps) >= MAX_GAP_RISKS,
            "counts": dict(counts), "signals": signals, "max_examples_per_category": MAX_EXAMPLES}
