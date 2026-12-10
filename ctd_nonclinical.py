"""Bounded, source-scoped nonclinical study statements; no safety assessment.

Values are reported strings, never converted doses or inferred NOAELs. Explicit
study anchors may continue across source paragraphs/pages in one section; an
unanchored narrative is confined to its original source unit.
"""
from copy import deepcopy
from hashlib import sha256
import re

MAX_STUDIES = 100
MAX_SECTIONS = 2000
MAX_SECTION_CHARS = 120_000
MAX_VALUE_CHARS = 1000
MAX_FACTS = 40

_ALIASES = {
    "study_id": ("study id", "study identifier", "study number", "study no", "시험번호", "시험 번호", "연구번호", "연구 번호"),
    "study_type": ("study type", "study", "study title", "시험명", "시험유형", "시험 유형", "연구명"),
    "species": ("species", "animal species", "종", "동물종", "시험동물"),
    "route": ("route", "route of administration", "투여경로", "투여 경로"),
    "duration": ("duration", "study duration", "treatment duration", "투여기간", "투여 기간", "시험기간"),
    "doses": ("dose", "doses", "dose levels", "dose level", "용량", "투여용량", "투여 용량"),
    "noael": ("noael", "무독성량", "무독성 용량"),
    "loael": ("loael", "최소독성량", "최소 독성 용량"),
    "findings": ("findings", "key findings", "observations", "관찰소견", "관찰 소견", "독성소견", "주요소견"),
    "outcome": ("outcome", "conclusion", "result", "results", "결론", "결과"),
    "status": ("status", "study status", "상태", "시험상태"),
    "exposure_basis": ("exposure basis", "exposure", "노출 기준", "노출"),
    "reversibility": ("reversibility", "recovery", "가역성", "회복"),
}
_LABELS = {key: values[0] for key, values in _ALIASES.items()}
_LOOKUP = {value.casefold(): key for key, values in _ALIASES.items() for value in values}
_LABEL = "|".join(re.escape(value) for value in sorted(_LOOKUP, key=len, reverse=True))
_PAIRS = re.compile(r"(?:^|[;；]\s*)(?P<label>" + _LABEL + r")\s*[:：=]\s*", re.I)
_SCOPE = re.compile(r"toxicolog|non[- ]?clinical|pre[- ]?clinical|비임상|전임상|독성", re.I)
_TYPE = re.compile(r"(?:(?:single|repeat(?:ed)?)[- ]dose(?:\s+toxicity)?|genotoxicity|mutagenicity|carcinogenicity|reproductive(?:\s+(?:and\s+developmental\s+)?toxicity)?|developmental\s+toxicity|safety\s+pharmacology|toxicokinetic|local\s+tolerance|급성독성|단회투여독성|반복투여독성|반복\s*투여\s*독성|유전독성|생식독성|발암성|안전성약리)", re.I)
_PLANNED = re.compile(r"\b(?:planned|pending|proposed|scheduled|not yet (?:conducted|performed|completed)|to be (?:conducted|performed))\b|계획|예정|진행\s*예정|미완료", re.I)
_NOT_DONE = re.compile(r"\b(?:not (?:conducted|performed|provided|available|submitted)|no (?:study|studies|data) (?:was |were )?(?:conducted|performed|provided|available|submitted))\b|미실시|수행되지\s*않|제출되지\s*않|자료\s*없|미제공", re.I)
_XREF = re.compile(r"\b(?:see|refer to|cross.reference)\b|참조|참고", re.I)
_DOSE_UNIT = r"(?:[µμu]?g|mg|ng)\s*/\s*kg(?:\s*(?:/|per)\s*(?:day|d))?|(?:mg|[µμu]?g)\s*/\s*m[lL]"
_SPECIES = re.compile(r"\b(?:cynomolgus\s+monkeys?|rhesus\s+monkeys?|beagle\s+dogs?|rats?|mice|mouse|dogs?|rabbits?|monkeys?|hamsters?|guinea\s+pigs?)\b|랫드|마우스|토끼|원숭이|비글견", re.I)
_ROUTE = re.compile(r"\b(?:oral\s+gavage|intravenous|subcutaneous|intraperitoneal|intramuscular|inhalation|orally|oral|dermal|topical)\b|경구|정맥|피하|복강|근육|흡입|경피", re.I)
_DURATION = re.compile(r"\b\d+(?:\.\d+)?\s*[- ]\s*(?:days?|weeks?|months?|years?)\b|\d+(?:\.\d+)?\s*(?:일|주|개월|년)(?:간)?", re.I)
_ANCHOR = re.compile(r"^\s*(?:#{1,6}\s*)?(?:study\s+(?:id|identifier|number|no\.?)|시험\s*번호|연구\s*번호)\s*[:：=#]\s*(.+)$", re.I)
_NUMBERED_STUDY = re.compile(r"^\s*(?:#{1,6}\s*)?Study\s+(?!type\b|id\b|identifier\b|number\b|no\b|duration\b|status\b|title\b)([A-Za-z0-9][\w.-]*)\s*[:：]\s*(.+)$", re.I)


def _str(value):
    return "" if value is None else str(value)


def _eligible(section):
    code = _str(section.get("code"))
    title = " ".join(_str(section.get(key)) for key in ("title", "heading_text"))
    text_headings = _str(section.get("text")).splitlines()[:5]
    explicit_heading = any(re.fullmatch(r"\s*(?:#{1,6}\s*)?(?:\d+(?:\.\d+)*\s+)?(?:toxicology(?:\s+(?:summary|studies|study reports))?|non[- ]?clinical(?:\s+(?:studies|toxicology|study reports|summary))?|비임상(?:\s*(?:시험|독성|요약))?|전임상(?:\s*(?:시험|독성|요약))?|독성(?:\s*(?:시험|요약))?)\s*", line, re.I)
                           for line in text_headings)
    return section.get("kind") in {"content", "unclassified"} and (
        bool(re.match(r"^(?:2\.(?:4|6)|4\.2\.3)(?:\.|$)", code)) or bool(_SCOPE.search(title)) or explicit_heading)


def _spans(section, key):
    values = section.get(key, [])
    for source in values if isinstance(values, list) else []:
        if not isinstance(source, dict):
            continue
        start, length = source.get("offset"), source.get("length")
        if type(start) is int and type(length) is int and start >= 0 and length >= 0:
            yield source, start, start + length


def _origin(section, start, end):
    for key in ("line_sources", "source_units"):
        matches = [source for source, left, right in _spans(section, key)
                   if left <= start and end <= right]
        if len(matches) == 1:
            source = matches[0]
            return {"location": _str(source.get("location", section.get("location"))),
                    "source_ref": deepcopy(source.get("source_ref", section.get("source_ref", {})))}
    return {"location": _str(section.get("location")), "source_ref": deepcopy(section.get("source_ref", {}))}


def _unit_key(section, start, end):
    for index, (_, left, right) in enumerate(_spans(section, "source_units")):
        if left <= start and end <= right:
            return index
    return ("source", _origin(section, start, end)["location"])


def _complete(section, start, end):
    for key in ("source_units", "line_sources"):
        for source, left, right in _spans(section, key):
            if not (left < end and start < right):
                continue
            if source.get("complete") is False:
                return False
            if source.get("trailing_line_incomplete") and key == "line_sources":
                return False
            if not source.get("truncated") or source.get("complete") is True:
                continue
            text = source.get("text")
            if not isinstance(text, str):
                return False
            if text.endswith(("\n", "\r")):
                continue
            tail = left + max(text.rfind("\n"), text.rfind("\r")) + 1
            if start < right and tail < end:
                return False
    return True


def _split(line):
    if "\t" in line:
        return line.split("\t")
    if "|" in line:
        return line.strip().strip("|").split("|")
    return re.split(r" {2,}", line.strip()) if re.search(r" {2,}", line.strip()) else None


def _header(cell):
    cell = cell.strip()
    match = re.fullmatch(r"(.+?)\s*\(([^()]*)\)", cell)
    name, unit = (match.group(1).strip(), match.group(2).strip()) if match else (cell, "")
    role = _LOOKUP.get(name.casefold())
    return role, unit


def _pairs(line):
    found = list(_PAIRS.finditer(line))
    return [(_LOOKUP[item.group("label").casefold()], line[item.end():found[i + 1].start() if i + 1 < len(found) else len(line)].strip())
            for i, item in enumerate(found)]


def _new(section, start, raw, explicit=False):
    return {"section": section, "start": start, "end": start + len(raw), "raw": [raw],
            "fields": {}, "facts": [], "explicit": explicit, "partial": False, "units": set()}


def _put(block, key, value, origin, limitations):
    value = value.strip()
    if len(value) > MAX_VALUE_CHARS:
        block["partial"] = True
        limitations.add("An overlong field was omitted rather than clipped into a result.")
        return
    if len(block["facts"]) >= MAX_FACTS:
        block["partial"] = True
        limitations.add("A study exceeded the bounded fact count.")
        return
    fact = {"label": _LABELS[key], "value": value, **deepcopy(origin)}
    if fact in block["facts"]:
        return
    block["facts"].append(fact)
    old = block["fields"].get(key)
    if old is not None and old != value and key not in {"findings", "outcome", "exposure_basis", "reversibility", "doses"}:
        block["partial"] = True
        limitations.add("Repeated conflicting labels remain separate source facts; no value was selected as authoritative.")
        block["fields"][key] = old + " | " + value
    elif key in {"findings", "outcome", "exposure_basis", "reversibility", "doses"} and old is not None and old != value:
        block["fields"][key] = old + "; " + value
    else:
        block["fields"][key] = value


def _narrative(line):
    """Only short explicit species/route/duration/dose/NOAEL statements."""
    output = []
    for key, pattern in (("study_type", _TYPE), ("species", _SPECIES), ("route", _ROUTE), ("duration", _DURATION)):
        match = pattern.search(line)
        if match:
            output.append((key, match.group(0)))
    for key in ("noael", "loael"):
        match = re.search(r"\b" + key + r"\b\s*(?:was|is|of|at|=|:)?\s*(.{1,180}?)(?=\.(?!\d)|;|$)", line, re.I)
        if match:
            value = match.group(1).strip()
            # Do not turn a reference or a speculative statement into a result.
            if not _XREF.search(value) and re.match(r"(?:[<>≤≥]?\s*\d|ND\b|not established\b|not determined\b|not identified\b)", value, re.I):
                output.append((key, value))
    match = re.search(r"\bdoses?\s+(?:levels?\s+)?(?:of|at)\s+([^;]{1,200}?" + _DOSE_UNIT + r")", line, re.I)
    if match:
        output.append(("doses", match.group(1).strip()))
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z])", line)
    for sentence in sentences:
        if re.search(r"\b(?:no toxicity (?:was )?observed|no adverse (?:effects?|findings?)|non[- ]?adverse|reversib(?:le|ility)|irreversible|hepatocellular|hypertrophy|necrosis|mortality|lesions?)\b|독성.*관찰되지|가역|비가역|비유해|괴사", sentence, re.I):
            if len(sentence) <= 600:
                output.append(("findings", sentence.strip()))
    return output


def _finish(block, studies, limitations):
    if not block:
        return
    fields, section = block["fields"], block["section"]
    evidence_keys = set(fields) & {"species", "route", "duration", "doses", "noael", "loael", "findings", "outcome", "status"}
    if not evidence_keys or not (block["explicit"] or fields.get("study_id") or fields.get("study_type")):
        return
    raw = "\n".join(block["raw"])
    if any(_XREF.search(fields.get(key, "")) for key in ("noael", "loael", "outcome")):
        block["partial"] = True
        limitations.add("A study field contains a cross-reference; the referenced result was not inferred.")
    if re.search(r"\b(?:ongoing|in progress|interim)\b|진행\s*중|중간\s*결과", fields.get("status", ""), re.I):
        block["partial"] = True
    def substantive(value):
        return bool(value.strip()) and not re.fullmatch(r"(?:[-—–]+|ND|N/D|not (?:provided|available)|pending|미기재|미제공)", value.strip(), re.I)
    if not any(substantive(fields.get(key, "")) for key in ("noael", "loael", "findings", "outcome")):
        block["partial"] = True
    # Status comes from source language, never presence/absence of a toxicity finding.
    # Missing recovery/NOAEL information does not mean the study was absent.
    # Unlabelled status language must explicitly describe the study itself.
    study_status = re.findall(r"(?:\b(?:study|studies|시험|연구)\b[^.\n]{0,100}(?:not (?:conducted|performed)|planned|pending|scheduled)|(?:planned|pending|proposed)\b[^.\n]{0,80}\bstudy\b)", raw, re.I)
    state_text = " ".join([fields.get("status", ""), fields.get("study_type", ""), *study_status])
    if _NOT_DONE.search(state_text):
        status = "not_provided"
    elif _PLANNED.search(state_text):
        status = "planned"
    elif block["partial"] or not fields.get("species") or not (fields.get("study_type") or fields.get("study_id")) or not any(fields.get(key) for key in ("noael", "loael", "findings", "outcome")):
        status = "partial"
    else:
        status = "reported"
    origin = _origin(section, block["start"], block["start"] + len(block["raw"][0]))
    identifier = sha256((_str(section.get("id")) + "\0" + str(block["start"]) + "\0" + raw).encode()).hexdigest()[:20]
    findings = [fact["value"] for fact in block["facts"] if fact["label"] in {_LABELS["findings"], _LABELS["reversibility"], _LABELS["exposure_basis"]} and fact["value"]]
    studies.append({"id": "ctdn_" + identifier, "section_id": section.get("id"), "section_code": section.get("code", ""),
                    "document_id": section.get("document_id", ""), "document_name": section.get("document_name", ""), **origin,
                    "study_id": fields.get("study_id", ""), "study_type": fields.get("study_type", ""),
                    "species": fields.get("species", ""), "route": fields.get("route", ""), "duration": fields.get("duration", ""),
                    "doses": [fact["value"] for fact in block["facts"] if fact["label"] == _LABELS["doses"]],
                    "noael": fields.get("noael", ""), "loael": fields.get("loael", ""), "findings": findings,
                    "outcome": fields.get("outcome", ""), "status": status, "facts": deepcopy(block["facts"]), "excerpt": raw[:1200]})


def extract_nonclinical_insights(sections: list[dict]) -> dict:
    """Extract at most 100 independent, explicitly bounded source study records.

    Explicit Study-ID/Study headings continue across source units within one
    section until a new study/heading. All fact provenance stays with its line.
    Unanchored narratives never collect fields from other source units.
    """
    studies = []
    limitations = {"Source-reported nonclinical statements only; no clinical safety, PDE, MRSD or human-dose inference."}
    if not isinstance(sections, list):
        return {"studies": [], "limitations": sorted(limitations | {"No section list was supplied."})}
    if len(sections) > MAX_SECTIONS:
        limitations.add("The section-count extraction bound was reached.")
    for section in sections[:MAX_SECTIONS]:
        if not isinstance(section, dict) or not _eligible(section):
            continue
        text = _str(section.get("text"))
        if len(text) > MAX_SECTION_CHARS:
            cut = text[:MAX_SECTION_CHARS]
            text = cut[:max(cut.rfind("\n"), cut.rfind("\r")) + 1]
            limitations.add("The section-character extraction bound was reached; incomplete final lines were omitted.")
        block, header, header_scope, offset = None, None, None, 0
        for raw_line in text.splitlines(keepends=True):
            line = raw_line.rstrip("\r\n")
            start, end = offset, offset + len(line)
            offset += len(raw_line)
            if not line.strip():
                continue
            if not _complete(section, start, end):
                if block:
                    block["partial"] = True
                header = None
                limitations.add("A clipped or incomplete source line was not promoted into a study value.")
                continue
            if section.get("limited") and end == len(text) and not raw_line.endswith(("\n", "\r")):
                # Older producers may only flag the whole section. With no
                # explicit complete-line provenance, its trailing value is unsafe.
                complete_sources = [source for source, left, right in _spans(section, "line_sources")
                                    if left <= start and end <= right and source.get("complete") is True]
                if not complete_sources:
                    if block:
                        block["partial"] = True
                    limitations.add("An unterminated line in a limited section lacked complete-line provenance.")
                    continue
            unit = _unit_key(section, start, end)
            origin = _origin(section, start, end)
            cells = _split(line)
            roles = [_header(cell) for cell in cells] if cells else []
            keys = [role for role, _ in roles]
            if len(keys) >= 3 and all(keys) and len(set(keys)) == len(keys) and ("study_id" in keys or "study_type" in keys) and len(set(keys) & {"species", "route", "duration", "doses", "noael", "findings"}) >= 2:
                _finish(block, studies, limitations)
                block = None
                header = roles
                ref = origin["source_ref"]
                header_scope = (ref.get("table"), ref.get("page")) if isinstance(ref, dict) and ("table" in ref or "page" in ref) else unit
                continue
            if header is not None:
                ref = origin["source_ref"]
                scope = (ref.get("table"), ref.get("page")) if isinstance(ref, dict) and ("table" in ref or "page" in ref) else unit
                if scope != header_scope:
                    header = None
                elif cells and len(cells) == len(header):
                    if all(re.fullmatch(r"\s*:?-{2,}:?\s*", cell) for cell in cells):
                        continue
                    row = _new(section, start, line, explicit=True)
                    for (key, declared_unit), value in zip(header, cells):
                        value = value.strip()
                        if declared_unit and key in {"doses", "noael", "loael"} and re.fullmatch(r"[<>≤≥]?\s*[+-]?\d+(?:\.\d+)?", value):
                            value += " " + declared_unit
                        _put(row, key, value, origin, limitations)
                    _finish(row, studies, limitations)
                    if len(studies) >= MAX_STUDIES:
                        break
                    continue
                else:
                    header = None
            pairs = _pairs(line.strip())
            anchor = _ANCHOR.match(line)
            numbered = _NUMBERED_STUDY.match(line)
            explicit_title = any(key == "study_type" for key, _ in pairs) and not line.strip().lower().startswith("study type")
            new_anchor = bool(anchor or numbered or explicit_title)
            new_type_heading = bool(_TYPE.search(line)) and not pairs and (
                line.strip().startswith("#") or bool(re.match(r"^\s*\d+(?:\.\d+)*\s+", line))
                or len(line.strip()) <= 140 and not re.search(r"[.!?;]", line) and bool(re.search(r"\b(?:toxicity|genotoxicity|carcinogenicity|pharmacology|study|studies)\s*$|독성\s*시험\s*$", line, re.I)))
            plain_heading = bool(re.fullmatch(r"\s*(?:other\s+(?:(?:nonclinical|toxicology|toxicity)\s+)?studies|clinical(?:\s+(?:summary|studies))?|quality|pharmacology|appendix|다른\s*시험|기타\s*(?:독성\s*)?시험|임상\s*시험|품질)\s*", line, re.I))
            unrelated_heading = (bool(re.match(r"^\s*(?:#{1,6}\s+|\d+(?:\.\d+){1,}\s+)", line)) or plain_heading) and not new_anchor
            if new_anchor or new_type_heading or unrelated_heading:
                _finish(block, studies, limitations)
                block = None
            if unrelated_heading and not new_type_heading:
                continue
            if block and not block["explicit"] and unit not in block["units"]:
                _finish(block, studies, limitations)
                block = None
            narrative = _narrative(line) if not pairs else []
            if block is None and (new_anchor or new_type_heading or _TYPE.search(line)):
                block = _new(section, start, line, explicit=new_anchor or new_type_heading)
            elif block is not None:
                block["raw"].append(line)
                block["end"] = end
            if block is None:
                if pairs or re.search(r"\b(?:NOAEL|LOAEL)\b", line, re.I):
                    limitations.add("An unanchored field or cross-reference was not joined to another study.")
                continue
            block["units"].add(unit)
            if numbered:
                _put(block, "study_id", numbered.group(1), origin, limitations)
                _put(block, "study_type", numbered.group(2), origin, limitations)
            for key, value in pairs + narrative:
                _put(block, key, value, origin, limitations)
            if len(studies) >= MAX_STUDIES:
                break
        if len(studies) < MAX_STUDIES:
            _finish(block, studies, limitations)
        if len(studies) >= MAX_STUDIES:
            studies = studies[:MAX_STUDIES]
            limitations.add("The study-count extraction bound was reached.")
            break
    if not studies:
        limitations.add("No explicitly scoped nonclinical study was extracted; inspect the original source.")
    return {"studies": studies, "limitations": sorted(limitations)}
