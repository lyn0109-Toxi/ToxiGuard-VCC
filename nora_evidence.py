"""Read-only candidate locators. No limit, validation result or clinical inference is transferred."""
from __future__ import annotations

from html import escape
import re
import unicodedata


def _key(value):
    return " ".join(unicodedata.normalize("NFKC", str(value or "")).split()).casefold()


def _known(value):
    return _key(value) not in {"", "unknown", "ambiguous", "unspecified", "n/a", "미상", "미확인", "미지정"}


def _same(a, b):
    return _known(a) and _key(a) == _key(b)


def _method_sheets(records, product, names, test, method):
    """Locate a worksheet, without assigning its verification status or units to a trend."""
    out = []
    if not _known(method) or not _known(test):
        return out
    for record in records:
        result = record["result"]
        if result.get("status") != "ok" or result.get("truncated"):
            continue
        seen = set()
        product_found = False
        titles, headings = [], []
        for unit in result.get("units", []):
            ref = unit.get("source_ref", {})
            if ref.get("format") != "xlsx" or unit.get("truncated") or not unit.get("complete", True):
                continue
            cells = ref.get("cells", [])
            fields = unit["text"].split("\t")
            if len(fields) != len(cells):
                continue
            for address, raw in zip(cells,fields):
                if address in ref.get("formula_cells", ()):
                    continue
                text = _key(raw)
                if text in names:
                    seen.add(text)
                if ref.get("row", 100) <= 5 and _same(re.split(r"\s+[/|·]\s+",text)[0], product):
                    product_found = True
                if not _same(ref.get("sheet"),test):
                    continue
                if ref.get("row", 100) <= 5 and re.match(re.escape(_key(method)) + r"\s+[/|·]\s+" +
                                                        re.escape(_key(test)) + r"(?:\s|$)",text):
                    titles.append((ref["sheet"],address))
                # A criterion such as "Max repeatability RSD" isn't the precision section.
                if re.match(r"^(?:\d+[.)]?\s+)?(?:precision\b|repeatability\b|정밀성|반복성)", text):
                    headings.append(address)
        if product_found and seen == set(names) and len(titles) == 1:
            sheet, address = titles[0]
            out.append(dict(document=record["name"], document_id=record["file_id"], method=method, sheet=sheet,
                            cell=headings[0] if headings else address, title_cell=address, precision=bool(headings)))
    return out


def evidence_candidates(doc, group, pair, protocols, imports, workspace, records=()):
    """Only retrieve source locations. A matching label alone cannot establish applicability."""
    links = dict(status="verify_applicability", specification=[], cta=[], validation=[], reference=[], method_sheets=[])
    if doc.get("limited"):
        return links
    products = {_key(p) for p in doc.get("products", []) if _known(p)}
    if _known(group.get("product_name")):
        products.add(_key(group["product_name"]))
    test = str(group.get("test") or "").split(" · ")[-1]
    method = group.get("method")
    unit = group.get("unit")
    names = pair["names"]
    specs = [s for s in doc.get("specs", []) if _same(s["entity"], group.get("entity")) and _same(s["test"], test)]
    for spec in specs:
        if _same(spec.get("method"), method):
            links["specification"].append({"test":spec["test"], "method":method, "source":spec["source"]})
            if len(links["specification"]) >= 5:
                break
    if len(products) != 1 or group.get("entity") != "product":
        return links
    product, = products
    # A unique CTD procedure identifier can locate a validation sheet even
    # when the stability table omitted the procedure. It cannot establish use.
    if len(specs) == 1 and _known(specs[0].get("method")):
        code = specs[0]["method"].split()[-1]
        if (len(code) >= 4 and re.search(r"\d", code) and re.fullmatch(r"[\w.-]+", code)
                and (not method or _same(method,code) or _same(method,specs[0]["method"]))):
            links["method_sheets"] = _method_sheets(records,product,[_key(n) for n in names],test,code)
            if links["method_sheets"] and not links["specification"]:
                links["specification"].append({"test":test,"method":specs[0]["method"],"source":specs[0]["source"]})
    for plan in protocols:
        if plan.get("partial") or plan.get("multiple_versions"):
            continue
        rows = plan.get("fields", {}).get("product", {}).get("values", [])
        statement = plan.get("excerpts", {}).get("batch")
        if not statement or len(rows) != 1 or not _same(rows[0]["text"], product):
            continue
        # A single paragraph may list a candidate, a held batch and a reference.
        # Check each sentence and retain only explicit batch mentions.
        for text in re.split(r"(?<=[.!?。])\s+", statement["text"]):
            if re.search(r"previous|historical|prior study|이전|과거|제외|미사용|사용하지|보류|\b(?:no|not|excluded|on hold)\b", text, re.I):
                continue
            if not re.search(r"batch|lot|candidate|시험제|배치|로트|후보",text,re.I):
                continue
            batches = [n for n in names if _known(n) and len(n) >= 3 and
                       re.search(r"(?<![\w.-])" + re.escape(n) + r"(?![\w-]|\.\w)", text, re.I)]
            if batches:
                links["cta"].append(dict(document=plan["name"], document_id=plan["document_id"],
                                         batches=batches, text=text, source=statement["source"]))
    strength = group.get("strength")
    if not all(_known(v) for v in (strength, method, unit, group.get("basis"), group.get("condition"))):
        return links
    if re.match(r"^(?:impurity\b|related substances?\b|유연물질|불순물)",test,re.I):
        profile = "related_substances"
    elif _key(test) in ("함량","assay"):
        profile = "assay"
    else:
        return links
    product_ref = workspace.get("product", {})
    source = workspace.get("tests", {}).get(profile, {})
    dose = product_ref.get("strength")
    if isinstance(dose, (int,float)):
        dose = f"{dose:g}"
    if (not workspace.get("example") and profile in workspace.get("selected", [])
            and product_ref.get("material_type") == "finished_product"
            and _same(product_ref.get("name"), product) and _same(str(dose or "") + " " + product_ref.get("strength_unit",""), strength)
            and _same(source.get("version"), method) and _known(source.get("source")) and _known(source.get("location"))):
        links["reference"].append({k:source[k] for k in ("source","version","location")})
    active = imports.get(profile, {})
    packet = active.get("packet", {})
    ctx = packet.get("context", {})
    if (active.get("stale") or packet.get("stale") or packet.get("profile_key") != profile
            or not _same(ctx.get("product"), product) or not _same(ctx.get("strength"), strength)
            or ctx.get("batch") not in names):
        return links
    if any(_known(ctx.get(k)) and not _same(ctx[k],group.get(k)) for k in ("condition","method","basis","analyte")):
        return links
    for row, trace in zip(packet.get("rows", []), packet.get("provenance", [])):
        cell = trace.get("source_cells", {}).get("Result", {})
        if (not _same(row.get("Item"), test) or not _same(row.get("Unit"), unit)
                or cell.get("kind") == "formula" or row.get("Result") is None or not cell.get("coordinate")):
            continue
        src = packet["source"]
        links["validation"].append(dict(document=src["filename"], sheet=src["sheet"],
                                        cell=cell["coordinate"], batch=ctx["batch"], import_id=packet.get("import_id")))
        if len(links["validation"]) >= 6:
            break
    return links


def review_panel(review, lang, locator):
    """Use the same escaped panel on the reading desk and in the quality HTML."""
    def t(ko, en):
        return ko if lang=="ko" else en

    def esc(value):
        return escape(str(value))

    links = review.get("candidates", {})
    pair = review["comparison"]
    i = pair["months"].index(review["focus"])
    items = []
    for name, series, loc in zip(pair["names"], pair["values"], review["locations"]):
        items.append(("CTD · " + name, f'{series[i]} {review["unit"]} · ' + locator(loc)))
    for item in links.get("specification", []):
        items.append((t("CTD 규격", "CTD specification"), item["method"] + " · " + locator(item["source"])))
    for item in links.get("reference", []):
        items.append((t("시험방법 출처", "Method source"), " · ".join(str(item[k]) for k in ("source","version","location"))))
    for item in links.get("method_sheets", []):
        name = t("정밀성 원문 후보","Precision source candidate") if item["precision"] else t("시험법 시트 후보","Method sheet candidate")
        items.append((name + " · " + item["method"],f'{item["document"]} · {item["sheet"]}!{item["cell"]}'))
    for item in links.get("validation", []):
        items.append(("Validation · " + item["batch"], f'{item["document"]} · {item["sheet"]}!{item["cell"]}'))
    for item in links.get("cta", []):
        items.append(("CTA · " + item["document"], locator(item["source"]) + " · " + item["text"]))
    lines = "".join("<li><b>"+esc(name)+"</b>　"+esc(value)+"</li>" for name, value in items)
    reminders = []
    if links.get("method_sheets"):
        reminders.append(t("규격표의 시험법 번호로 찾은 위치입니다. 안정성 시험에 같은 판본을 사용했는지 확인하세요.",
                           "The method ID comes from the specification. Confirm which version was used in the stability study."))
    elif not links.get("validation"):
        reminders.append(t("해당 분석법 버전의 정밀성 시트와 원기록을 확인하세요.",
                           "Locate the precision sheet and original records for this method version."))
    if not links.get("cta"):
        reminders.append(t("시험계획서에 해당 배치가 명시됐는지 확인하세요.",
                           "Check whether the protocol explicitly names the batch."))
    if not links.get("reference"):
        reminders.append(t("기준 출처와 시험방법 판본을 대조하세요.", "Verify the criterion source and method version."))
    return ('<div class="q-c"><b>Nora · '+t("선택 시점의 근거 확인","Evidence at the selected month")+'</b><ul>'+lines+
            '</ul>'+t("다른 자료는 대조 후보입니다. 시험항목·버전·단위·산출 기준·보관조건을 검토하세요. ",
                      "Cross-document matches require review. Verify the analyte, version, unit, reporting basis and storage conditions. ")+
            " ".join(reminders)+'</div>')
