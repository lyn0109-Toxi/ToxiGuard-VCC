"""Extract explicitly labelled issue/strategy evidence without adjudicating it.

Pure, bounded and session-neutral: no files, network, uploads or execution.
Returned strings are plain source-derived text, not safe HTML/Markdown. Renderers
must escape them; ``excerpt`` belongs in a closed source-evidence drawer.
Reported completion, an outcome and a document citation never confirm proof or
close an investigation. ICH references describe dossier organisation, not a
mandatory issue-management form or a compliance decision.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
import math
import re
import unicodedata

MAX_ISSUES = 50
MAX_SECTIONS = 2000
MAX_CHARACTERS = 1_000_000
MAX_LINES = 12_000
MAX_PHRASE = 260
MAX_EXCERPT = 4000

_REFERENCES = [
    {"id": "ich-m4q-r1", "title": "ICH M4Q(R1)", "version": "2002-09-12",
     "url": "https://database.ich.org/sites/default/files/M4Q_R1_Guideline.pdf",
     "location": "2.3 Quality Overall Summary; printed page 1 (PDF page 7)",
     "scope": "Quality issues, Module 3 evidence and cross-references to supporting CTD modules"},
    {"id": "ich-m4s-r2", "title": "ICH M4S(R2)", "version": "2002-12-20",
     "url": "https://database.ich.org/sites/default/files/M4S_R2_Guideline.pdf",
     "location": "2.4 Nonclinical Overview / 2.6 summaries; printed pages 1–3 (PDF pages 5–7)",
     "scope": "Separate factual nonclinical summaries, integrated interpretation and study/report references"},
]
_ALIASES = {
    "issue": ("issue", "problem", "concern", "deficiency", "이슈", "쟁점", "문제", "보완사항"),
    "cause": ("cause", "root cause", "suspected cause", "cause suspected", "원인", "근본원인", "추정원인", "원인 추정"),
    "action": ("action", "mitigation", "corrective action", "resolution strategy", "proposed solution", "조치", "개선조치", "해결전략", "보완전략", "대응방안"),
    "evidence": ("evidence", "supporting evidence", "supporting data", "근거", "보완근거", "입증자료", "뒷받침 자료"),
    "outcome": ("outcome", "reported outcome", "결과", "조치결과", "보완결과"),
    "status": ("status", "상태", "진행상태"),
}


def _norm(value: str) -> str:
    return re.sub(r"[\s._-]+", "", unicodedata.normalize("NFC", value).casefold())


_ROLE = {_norm(alias): key for key, aliases in _ALIASES.items() for alias in aliases}
_LABEL = re.compile(r"(?<![\w])(" + "|".join(re.escape(alias) for aliases in _ALIASES.values() for alias in sorted(aliases, key=len, reverse=True)) + r")\s*[:：]\s*", re.I)
_MISSING = re.compile(r"^(?:n/?a|none|not (?:yet )?(?:provided|available|submitted|established|identified|determined)|unknown|undetermined|pending|미제공|미제출|미확인|미상|없음|미정|[-–—]+)[.! ]*$", re.I)
_UNCERTAIN = re.compile(r"\b(?:suspect(?:ed)?|possible|possibly|potential|hypothes[ei]s|may|might|could|likely|uncertain|unconfirmed)\b|추정|의심|가설|가능성|불확실|미확정", re.I)
_PLANNED = re.compile(r"\b(?:propos(?:ed|al)|plan(?:ned|s)?|will|intend(?:ed)?|to be (?:performed|provided|submitted)|not yet (?:started|implemented))\b|제안|예정|계획|추후\s*(?:실시|제출)", re.I)
_PROGRESS = re.compile(r"\b(?:in progress|ongoing|underway|being (?:performed|implemented|evaluated))\b|진행\s*중|수행\s*중|검토\s*중", re.I)
_NEGATIVE = re.compile(r"\b(?:no\s+(?:(?:supporting|confirmatory|resolution|corrective|mitigation)\s+)*(?:evidence|data|action|resolution|outcome)|not\s+(?:yet\s+)?(?:provided|available|submitted|confirmed|verified|resolved|completed|implemented)|without\s+(?:supporting\s+)?(?:evidence|data|proof))\b|미해결|미완료|미이행|미제출|근거\s*없|자료\s*없|확인되지\s*않|해결되지\s*않", re.I)
_NO_EVIDENCE = re.compile(r"\b(?:no\s+(?:supporting\s+)?(?:evidence|data)|not\s+(?:yet\s+)?(?:provided|available|submitted)|without\s+(?:supporting\s+)?(?:evidence|data))\b|미제공|미제출|근거\s*없|자료\s*없", re.I)
_CAUSE_MISSING = re.compile(r"\b(?:unknown|undetermined|not\s+(?:yet\s+)?(?:known|identified|determined|established))\b|미확인|미상|미규명|알\s*수\s*없", re.I)
_NO_ISSUE = re.compile(r"(?:no\s+(?:quality\s+)?(?:issues?|concerns?|problems?|deficiencies?)(?:\s+(?:were\s+)?(?:identified|observed|found|reported|remain(?:s)?))?|(?:문제|이슈|쟁점)\s*없음)[.! ]*", re.I)
_OBSERVATION = re.compile(r"\b(?:results?\s+(?:shows?|showed|indicat(?:e|ed|es)|demonstrat(?:e|ed|es)|confirm(?:ed|s)?|report(?:ed|s)?)|observed|measured|detected|not detected|conforms?|within\s+(?:the\s+)?(?:limits?|criteria|range)|no\s+adverse|RSD|recovery|NOAEL|LOAEL)\b|\d\s*(?:%|mg|µg|μg|ug|ng|ppm|ppb|EU/|IU/)|측정|관찰|불검출|검출|시험\s*결과|기준\s*(?:이내|내|충족)|회수율|무독성량", re.I)
_SECTION_REF = re.compile(r"(?<![\w.])(?:3\.2\.[SPAR](?:\.[1-9]\d*){0,3}|[245](?:\.[1-9]\d*){2,4}|(?:section|CTD|see|refer to|항목|절|참조)\s+([245](?:\.[1-9]\d*){1,4}))(?![\w.])", re.I)
_DOCUMENT_REF = re.compile(r"\b(?:study|report|protocol|document)\s*(?:(?:no\.?|number|id)\s*[:#]?\s*)?([A-Z][A-Z0-9]*(?:[-_/][A-Z0-9]+)+|[A-Z]{1,12}\d[A-Z0-9._/-]*)\b|(?:보고서|문서|시험계획서|시험)\s*(?:번호\s*[:#]?\s*)?([A-Z0-9]+(?:[-_/][A-Z0-9]+)+)", re.I)
_BARE_REF = re.compile(r"\b[A-Z]{1,12}[-_][A-Z0-9]+(?:[-_][A-Z0-9]+)*\b")
_FILENAME = re.compile(r'''["“]([\w][\w.() -]{0,70}\.(?:pdf|docx|xlsx|txt))["”]|(?<![\w/\\])([\w][\w.()-]{0,70}\.(?:pdf|docx|xlsx|txt))(?![\w])''', re.I)
_NARRATIVE = re.compile(
    r"\s*(?P<issue>[A-Za-z][^.!?:]{0,100}\b(?:issue|problem|challenge)\b[^.!?:]{0,60}?)\s+"
    r"(?P<attribution>(?:was|is|has been)\s+(?:attributed\s+to|suspected\s+(?:to\s+be\s+)?due\s+to))\s+"
    r"(?P<cause>[^.!?]{1,220}?)\.\s+"
    r"(?:This|It|The\s+(?:issue|problem|challenge))\s+(?:was|is|has been)\s+"
    r"(?P<action_predicate>(?P<negative>not\s+)?(?:addressed|mitigated)\s+by)\s+"
    r"(?P<action>[^.!?]{1,220}?)\.(?P<tail>.*)\s*", re.I | re.S)
_NARRATIVE_HYPOTHETICAL = re.compile(r"\b(?:for example|hypothetical|imagine|suppose|if|would|could|may|might)\b|예를\s*들|가정", re.I)
_FAILED_OUTCOME = re.compile(r"\s*(?:(?:The\s+(?:issue|problem|challenge)|This|It)\s+(?:was|is|has been)\s+not\s+resolved|(?:This|It|The\s+strategy)\s+failed\s+to\s+mitigate\s+(?:the\s+)?(?:issue|problem|challenge))[.!]?\s*", re.I)


def _text(value) -> str:
    return value if isinstance(value, str) else ""


def _phrase(value: str) -> str:
    value = " ".join(value.split())
    return value if len(value) <= MAX_PHRASE else value[:MAX_PHRASE - 1].rstrip() + "…"


def _reference(value, depth: int = 0):
    """Copy bounded inert provenance; never retain arbitrary caller objects."""
    if depth > 4:
        return None
    if type(value) is float and not math.isfinite(value):
        return None
    if value is None or type(value) in {bool, int, float}:
        return value
    if isinstance(value, str):
        return value[:500]
    if isinstance(value, list):
        return [_reference(item, depth + 1) for item in value[:50]]
    if isinstance(value, dict):
        return {str(key)[:80]: _reference(item, depth + 1) for key, item in list(value.items())[:40] if isinstance(key, str)}
    return None


def _link_data(fields: dict) -> list[dict]:
    links, seen = [], set()
    for value in fields.values():
        for match in _SECTION_REF.finditer(value):
            target = (match[1] or match.group()).upper()
            if ("section", target) not in seen:
                links.append({"label": target, "target": target, "kind": "section"})
                seen.add(("section", target))
        for expression in (_DOCUMENT_REF, _FILENAME, _BARE_REF):
            for match in expression.finditer(value):
                target = next((group for group in match.groups() if group), match.group()).strip()
                if not any(character.isdigit() for character in target) and expression is not _FILENAME:
                    continue
                if ("document", target) not in seen:
                    links.append({"label": target, "target": target, "kind": "document"})
                    seen.add(("document", target))
                if len(links) >= 20:
                    return links
    return links


def _evidence_type(text: str) -> str:
    if not text or _MISSING.fullmatch(text.strip()) or _NO_EVIDENCE.search(text):
        return "not_provided"
    if _PLANNED.search(text):
        return "description_only"
    # An explicit reported finding can accompany a citation. The citation alone
    # is never evidence that the referenced report was uploaded or reviewed.
    if _OBSERVATION.search(text):
        return "reported"
    links = _link_data({"evidence": text})
    if links:
        remainder = text
        for expression in (_DOCUMENT_REF, _FILENAME, _BARE_REF, _SECTION_REF):
            remainder = expression.sub(" ", remainder)
        remainder = re.sub(r"\b(?:see|refer(?:red)?|to|in|the|a|an|and|or|attached|appendix|annex|study|report|protocol|document|section|table|no|id|page|pp?)\b|참조|첨부|보고서|문서|자료|별첨|부록", " ", remainder, flags=re.I)
        if not re.sub(r"[\W\d_]+", "", remainder):
            return "reference_only"
    return "description_only"


def _status(fields: dict, evidence_type: str) -> str:
    action, outcome, declared = (fields.get(key, "") for key in ("action", "outcome", "status"))
    if _NEGATIVE.search(declared) or _NEGATIVE.search(outcome):
        return "not_provided" if evidence_type == "not_provided" and (not action or _MISSING.fullmatch(action.strip())) else "unverified"
    if _PLANNED.search(action + " " + declared):
        return "proposed"
    if _PROGRESS.search(action + " " + declared):
        return "in_progress"
    if evidence_type == "reported":
        return "evidence_reported"
    if evidence_type == "not_provided" and not outcome and (not action or _MISSING.fullmatch(action.strip())):
        return "not_provided"
    return "unverified"


def _record(section: dict, fields: dict, lines: list[dict], header: dict | None = None, suspected: bool = False, field_sources: dict | None = None) -> dict | None:
    issue = fields.get("issue", "").strip()
    if not issue or _MISSING.fullmatch(issue) or _NO_ISSUE.fullmatch(issue):
        return None
    if not lines or any(not line["complete"] for line in lines) or header and not header["complete"]:
        return None
    evidence_type = _evidence_type(fields.get("evidence", ""))
    cause = fields.get("cause", "").strip()
    cause_status = "not_provided" if not cause or _MISSING.fullmatch(cause) or _CAUSE_MISSING.search(cause) else "suspected" if suspected or _UNCERTAIN.search(cause) else "reported"
    excerpt = "\n".join(([header["text"]] if header else []) + [line["text"] for line in lines])
    origin = lines[0]
    fingerprint = [section.get("id"), section.get("document_id"), origin["start"], fields, origin["source_ref"]]
    identifier = sha256(json.dumps(fingerprint, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()[:24]
    result = {"id": "ctdr_" + identifier, "section_id": section.get("id", ""), "section_code": section.get("code", ""),
              "document_id": section.get("document_id", ""), "document_name": _phrase(_text(section.get("document_name"))),
              "location": origin["location"], "source_ref": deepcopy(origin["source_ref"]),
              **{key: _phrase(fields.get(key, "")) for key in ("issue", "cause", "action", "evidence", "outcome")},
              "status": _status(fields, evidence_type), "source_status": _phrase(fields.get("status", "")),
              "cause_status": cause_status, "evidence_type": evidence_type, "proof_status": "unverified",
              "outcome_status": "not_provided" if not fields.get("outcome") or _MISSING.fullmatch(fields["outcome"].strip()) else "proposed" if _PLANNED.search(fields["outcome"]) else "reported",
              "links": _link_data(fields), "excerpt": excerpt[:MAX_EXCERPT],
              "evidence_ref": {"text_start": origin["start"], "text_end": lines[-1]["end"], "block": origin["block"],
                               "row_complete": True, "format": "labelled_block" if header is None else "table_row",
                               "association_basis": "explicit_issue_anchor" if header is None else "explicit_table_row",
                               "multiple_source_blocks": len({line["block"] for line in lines}) > 1},
              "field_values_truncated": any(len(" ".join(value.split())) > MAX_PHRASE for value in fields.values())}
    if header:
        result["header_source_ref"] = deepcopy(header["source_ref"])
    result["field_sources"] = deepcopy(field_sources) if field_sources else {
        key: [{"location": origin["location"], "source_ref": deepcopy(origin["source_ref"]), "text_start": origin["start"], "text_end": origin["end"]}]
        for key, value in fields.items() if value}
    if len(lines) > 1:
        result["source_spans"] = [{"location": line["location"], "source_ref": deepcopy(line["source_ref"]), "text_start": line["start"], "text_end": line["end"]} for line in lines]
    return result


def _lines(section: dict, budget: dict, limitations: list[str]) -> list[dict]:
    sources = section.get("source_units")
    explicit_blocks = isinstance(sources, list) and bool(sources)
    if not isinstance(sources, list) or not sources:
        sources = [{"text": section["text"], "location": section.get("location", ""), "source_ref": section.get("source_ref", {}),
                    "truncated": bool(section.get("limited")), "offset": 0}] if _text(section.get("text")) else section.get("line_sources")
    if not isinstance(sources, list) or not sources:
        sources = [{"text": section.get("text", ""), "location": section.get("location", ""), "source_ref": section.get("source_ref", {}),
                    "truncated": bool(section.get("limited")), "offset": 0}]
    precise = {(line["offset"], _text(line.get("text"))): line for line in section.get("line_sources", []) if isinstance(line, dict) and isinstance(line.get("offset"), int)} if isinstance(section.get("line_sources"), list) else {}
    rows, fallback_offset, inferred_blocks = [], 0, {}
    for block, source in enumerate(sources[:MAX_LINES]):
        if not isinstance(source, dict):
            continue
        raw = _text(source.get("text"))
        remaining = MAX_CHARACTERS - budget["characters"]
        if remaining <= 0 or budget["lines"] >= MAX_LINES:
            limitations.append("input_bound_reached")
            break
        text = raw[:remaining]
        budget["characters"] += len(text)
        start = source.get("offset", fallback_offset)
        start = start if isinstance(start, int) and start >= 0 else fallback_offset
        fragments = text.splitlines(keepends=True)
        for index, fragment in enumerate(fragments):
            if budget["lines"] >= MAX_LINES:
                limitations.append("input_bound_reached")
                break
            line = fragment.rstrip("\r\n")
            end = start + len(line)
            mapped = precise.get((start, line))
            origin = mapped or source
            incomplete = origin.get("complete") is False or (origin.get("trailing_line_incomplete") or origin.get("truncated")) and index == len(fragments) - 1 and not text.endswith(("\n", "\r"))
            incomplete = bool(incomplete or len(text) != len(raw) and index == len(fragments) - 1)
            if incomplete:
                limitations.append("incomplete_source_rows_excluded")
            reference = _reference(origin.get("source_ref", section.get("source_ref", {})))
            block_id = block
            if not explicit_blocks and mapped and isinstance(reference, dict):
                scope = tuple(reference.get(key) for key in ("format", "page", "paragraph", "table", "row", "part", "sheet"))
                # Exact paragraph/table-row boundaries remain separate even if
                # a caller supplied only a flattened section plus line spans.
                scope = json.dumps(scope, ensure_ascii=False, default=str)
                block_id = inferred_blocks.setdefault(scope, len(inferred_blocks))
            rows.append({"text": line, "location": _text(origin.get("location", section.get("location", "")))[:200],
                         "source_ref": reference if isinstance(reference, dict) else {}, "start": start, "end": end,
                         "block": block_id, "complete": not incomplete})
            budget["lines"] += 1
            start += len(fragment)
        fallback_offset = start + (0 if text.endswith("\n") else 1)
        if len(text) != len(raw):
            limitations.append("input_bound_reached")
    return rows


def _cells(text: str) -> tuple[list[str], str] | None:
    separator = "\t" if "\t" in text else "|" if "|" in text else "space"
    cells = re.split(r" {2,}", text.strip()) if separator == "space" else text.split(separator)
    if separator == "|":
        if not cells[0].strip():
            cells = cells[1:]
        if cells and not cells[-1].strip():
            cells = cells[:-1]
    return ([cell.strip() for cell in cells], separator) if len(cells) >= 2 else None


def _table_key(line: dict):
    reference = line["source_ref"]
    if reference.get("table") is not None:
        return (reference.get("format"), reference.get("table"), reference.get("part"), reference.get("sheet"))
    if reference.get("page") is not None:
        return (reference.get("format"), reference.get("page"))
    # Explicit contiguous table syntax in TXT has no native table identifier.
    # Blank/non-tabular rows still end the header, and DOCX/PDF scopes above
    # retain their native table/page identity.
    return ("contiguous_text_table",)


def _extract_section(section: dict, lines: list[dict], limitations: list[str]) -> list[dict]:
    output, header, pending, pending_lines, field_sources = [], None, {}, [], {}
    pending_suspected, invalid = False, False

    def flush():
        nonlocal pending, pending_lines, pending_suspected, invalid, field_sources
        if pending and not invalid:
            record = _record(section, pending, pending_lines, suspected=pending_suspected, field_sources=field_sources)
            if record:
                output.append(record)
        pending, pending_lines, pending_suspected, invalid, field_sources = {}, [], False, False, {}

    for line in lines:
        if len(output) >= MAX_ISSUES:
            break
        text = line["text"]
        split = _cells(text)
        if split:
            cells, separator = split
            roles = [_ROLE.get(_norm(cell)) for cell in cells]
            known = [role for role in roles if role]
            if "issue" in known and len(known) >= 2 and len(set(known)) == len(known):
                flush()
                header = {**line, "roles": roles, "separator": separator, "identity": _table_key(line)}
                continue
            if header and separator == header["separator"] and _table_key(line) == header["identity"]:
                if all(re.fullmatch(r":?-{2,}:?", cell.replace(" ", "")) for cell in cells):
                    continue
                if len(cells) == len(header["roles"]):
                    fields = {role: cells[index] for index, role in enumerate(header["roles"]) if role}
                    record = _record(section, fields, [line], header)
                    if record:
                        output.append(record)
                    continue
        header = None
        if not text.strip():
            flush()
            continue
        matches = list(_LABEL.finditer(text))
        if not matches or text[:matches[0].start()].strip(" \t-•0123456789.)"):
            flush()
            continue
        if not line["complete"]:
            pending, pending_lines, invalid, field_sources = {}, [], True, {}
            continue
        for index, match in enumerate(matches):
            role = _ROLE[_norm(match[1])]
            if role == "issue":
                flush()
            if not pending and role != "issue":
                continue
            value = text[match.end():matches[index + 1].start() if index + 1 < len(matches) else len(text)].strip(" \t;|")
            if role in pending:
                invalid = True
                limitations.append("ambiguous_repeated_labels_excluded")
            pending[role] = value
            field_sources.setdefault(role, []).append({"location": line["location"], "source_ref": deepcopy(line["source_ref"]),
                                                       "text_start": line["start"] + match.end(),
                                                       "text_end": line["start"] + (matches[index + 1].start() if index + 1 < len(matches) else len(text))})
            if line not in pending_lines:
                pending_lines.append(line)
            pending_suspected |= role == "cause" and bool(_UNCERTAIN.search(match[1]))
    flush()
    return output


def _narrative_records(section: dict, lines: list[dict]) -> list[dict]:
    """A narrow English grammar, never cross-paragraph causal inference.

    Both attribution and an explicit addressed/mitigated-by statement must
    occur consecutively in one original source block. Only explicit labelled
    evidence/outcome/status or an exact negative-effect sentence may follow.
    """
    paragraphs, paragraph = [], []
    for line in lines:
        if paragraph and (line["block"] != paragraph[-1]["block"] or not line["text"].strip()):
            paragraphs.append(paragraph)
            paragraph = []
        if line["text"].strip():
            paragraph.append(line)
    if paragraph:
        paragraphs.append(paragraph)
    records = []
    for paragraph in paragraphs:
        text = "\n".join(line["text"] for line in paragraph)
        if len(text) > 1800 or any(not line["complete"] for line in paragraph):
            continue
        match = _NARRATIVE.fullmatch(text)
        if not match or _NARRATIVE_HYPOTHETICAL.search(match["issue"]):
            continue
        # A second independent issue/cause/action chain is outside this grammar.
        if re.search(r"\b(?:issue|problem|challenge)\b", match["cause"] + " " + match["action"], re.I):
            continue
        fields = {key: match[key].strip() for key in ("issue", "cause", "action")}
        ranges = {key: match.span(key) for key in fields}
        if match["negative"]:
            begin, end = match.start("action_predicate"), match.end("action")
            fields["action"], ranges["action"] = text[begin:end].strip(), (begin, end)
        tail = match["tail"]
        tail_start = match.start("tail")
        failed = _FAILED_OUTCOME.fullmatch(tail)
        labelled = list(_LABEL.finditer(tail))
        if failed:
            fields["outcome"] = tail.strip()
            ranges["outcome"] = (tail_start, len(text))
        elif tail.strip():
            if not labelled or tail[:labelled[0].start()].strip():
                continue
            valid = True
            for index, label in enumerate(labelled):
                role = _ROLE[_norm(label[1])]
                if role not in {"evidence", "outcome", "status"} or role in fields:
                    valid = False
                    break
                begin = tail_start + label.end()
                end = tail_start + (labelled[index + 1].start() if index + 1 < len(labelled) else len(tail))
                fields[role] = text[begin:end].strip(" \t\r\n;|")
                ranges[role] = (begin, end)
            if not valid:
                continue
        field_sources = {}
        for role, (begin, end) in ranges.items():
            offset, spans = 0, []
            for line in paragraph:
                line_end = offset + len(line["text"])
                if max(begin, offset) < min(end, line_end):
                    spans.append({"location": line["location"], "source_ref": deepcopy(line["source_ref"]),
                                  "text_start": line["start"] + max(begin - offset, 0),
                                  "text_end": line["start"] + min(end - offset, len(line["text"]))})
                offset = line_end + 1
            field_sources[role] = spans
        record = _record(section, fields, paragraph, suspected="suspect" in match["attribution"].casefold(), field_sources=field_sources)
        if record:
            negative_effect = bool(match["negative"] or failed or _NEGATIVE.search(fields.get("outcome", ""))
                                   or re.search(r"\b(?:not\s+(?:addressed|mitigated|resolved)|failed\s+to\s+mitigate)\b", text, re.I))
            record["action_effect"] = "not_demonstrated" if negative_effect else "unverified"
            if negative_effect:
                record["status"] = "unverified"
            record["evidence_ref"].update(format="same_block_narrative", association_basis="explicit_same_block_attribution_and_action")
            records.append(record)
            if len(records) >= MAX_ISSUES:
                break
    return records


def extract_resolution_insights(sections: list[dict]) -> dict:
    """Return explicitly associated strategies and evidence, never resolution.

    Only table rows and contiguous labelled fields following an explicit Issue
    anchor inside the same section are associated. Labels may cross extraction
    units or paragraphs; each field retains its original provenance. A new
    Issue, heading, blank or unlabelled intervening prose breaks pairing.
    A narrow same-source-block English attribution + addressed/mitigated-by
    grammar additionally supports explicit consecutive narrative sentences.
    ``evidence_reported`` means a finding was stated, not independently verified;
    ``proof_status`` always remains ``unverified``. Links are source citations.
    """
    if not isinstance(sections, list):
        raise ValueError("sections must be a list")
    issues, limitations = [], []
    budget = {"characters": 0, "lines": 0}
    if len(sections) > MAX_SECTIONS:
        limitations.append("section_bound_reached")
    for section in sections[:MAX_SECTIONS]:
        if not isinstance(section, dict):
            limitations.append("invalid_section_ignored")
            continue
        if section.get("kind") in {"toc", "heading", "cross_reference"} or section.get("evidence_status") in {"toc_only", "heading_only", "cross_reference_only", "heading_or_reference_only", "not_identified"}:
            continue
        if section.get("limited"):
            limitations.append("partial_extraction_scope")
        lines = _lines(section, budget, limitations)
        extracted = _extract_section(section, lines, limitations) + _narrative_records(section, lines)
        for record in sorted(extracted, key=lambda item: item["evidence_ref"]["text_start"]):
            issues.append(record)
            if len(issues) >= MAX_ISSUES:
                limitations.append("issue_bound_reached")
                break
        if len(issues) >= MAX_ISSUES or budget["characters"] >= MAX_CHARACTERS or budget["lines"] >= MAX_LINES:
            break
    return {"issues": issues, "limitations": list(dict.fromkeys(limitations)), "references": deepcopy(_REFERENCES)}
