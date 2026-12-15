"""Concise, source-linked summaries in the user's seven review categories.

These are extraction summaries, not medical conclusions. Conditions mentioned
in text are never silently assigned to a batch result or a specification.
"""
from copy import deepcopy
import re
from ctd_dissolution_evidence import reported_similarity_factors

CATEGORIES = (
    ("product", "제품정보", "Product information", ("원료", "완제"), ("Substance", "Product")),
    ("quality", "품질관리", "Quality control", ("기준", "기시법"), ("Specifications", "Analytical procedures")),
    ("equivalence", "의약품동등성", "Drug equivalence", ("생동", "비교용출"), ("Bioequivalence", "Comparative dissolution")),
    ("stability", "안정성", "Stability", ("장기", "가속", "가혹"), ("Long-term", "Accelerated", "Stress")),
    ("nonclinical", "전임상", "Nonclinical", ("독성",), ("Toxicology",)),
    ("safety", "부작용 및 주의사항", "Adverse effects and precautions", ("부작용", "주의사항"), ("Adverse effects", "Precautions")),
    ("other", "기타", "Other", ("제조·포장·보완 근거",), ("Manufacturing, packaging and follow-up evidence",)),
)
_PATTERNS = {
    "product": r"composition|components?|ingredients?|drug substance|drug product|원약분량|원료약품|주성분|첨가제|조성|처방|원료의약품|완제의약품",
    "quality": r"specification|analytical (?:method|procedure)|acceptance criteri|dissolution|규격|기시법|시험방법|시험법|허용기준|품질관리|용출(?!물)|\bDiss[_\s\d]",
    "equivalence": r"bioequivalence|comparative (?:bioavailability|dissolution)|comparison[^\n]{0,35}\bdissolution\b|dissolution\s+(?:profile\s+between|factor\s*2)|생물학적\s*동등|생동|비교\s*용출",
    "stability": r"stability|shelf[- ]life|안정성|장기\s*보존|가속\s*시험|가혹\s*시험",
    "nonclinical": r"nonclinical|preclinical|toxic(?:ity|ology)|NOAEL|비임상|전임상|독성|최대무독성",
    "safety": r"adverse (?:reactions?|events?)|warnings?|contraindication|precautions?|부작용|이상반응|이상사례|금기|주의사항|경고",
    "other": r"manufactur|container|packaging|resolution|보완|제조|공정|포장|용기|해결",
}
_SUBGROUPS = {
    "product": (("원료", "Substance", r"3\.2\.S(?:\.|\b)|drug substance|원료의약품"), ("완제", "Product", r"3\.2\.P(?:\.|\b)|drug product|완제|조성|처방|원약분량")),
    "quality": (("기준", "Specifications", r"specification|acceptance criteri|규격|기준"), ("기시법", "Analytical procedures", r"analytical (?:method|procedure)|기시법|시험방법|시험법|HPLC")),
    "equivalence": (("생동", "Bioequivalence", r"bioequivalence|생물학적\s*동등|생동"), ("비교용출", "Comparative dissolution", r"comparative dissolution|comparison[^\n]{0,35}\bdissolution\b|dissolution\s+(?:profile\s+between|factor\s*2)|비교\s*용출")),
    "stability": (("장기", "Long-term", r"long[- ]?term|장기"), ("가속", "Accelerated", r"accelerated|가속"), ("가혹", "Stress", r"stress|forced degradation|가혹|강제분해")),
    "nonclinical": (("독성", "Toxicology", r"toxic|NOAEL|독성"),),
    "safety": (("부작용", "Adverse effects", r"adverse|부작용|이상반응|이상사례"), ("주의사항", "Precautions", r"warnings?|contraindication|precautions?|금기|주의사항|경고")),
    "other": (("제조", "Manufacturing", r"manufactur|제조|공정"), ("포장", "Packaging", r"container|packag|용기|포장"), ("보완", "Follow-up", r"resolution|보완|해결")),
}
_ATOMS = re.compile(r"(?:pH\s*[:=]?\s*\d+(?:\.\d+)?|SLS\s*\d+(?:\.\d+)?\s*g\s*/\s*L|[−-]?\d+(?:\.\d+)?(?:\s*±\s*\d+(?:\.\d+)?)?\s*(?:℃|°\s*C)|(?:RH\s*\d+(?:\s*±\s*\d+)?\s*%|\d+(?:\s*±\s*\d+)?\s*%\s*RH)|\d+(?:\.\d+)?\s*(?:rpm|mL|ml|min|개월|months?))", re.I)


def _t(lang, ko, en):
    return ko if lang == "ko" else en


def _plain(value, limit=160):
    value = str(value or "").strip()
    return (value if len(value)<=limit else value[:limit-1]+"…") if not any(ord(c) < 32 and c not in "\t\n" for c in value) else ""


def _source(section, item=None):
    item = item or section
    return {"document_id": section.get("document_id", ""), "document_name": section.get("document_name", ""),
            "section_id": section.get("id", ""), "section_code": section.get("code", ""),
            "location": item.get("location", section.get("location", "")),
            "source_ref": deepcopy(item.get("source_ref", section.get("source_ref", {})))}


def _rows(section):
    sources = section.get("source_units") or section.get("line_sources") or []
    for row in sources[:2000]:
        if row.get("truncated") or row.get("complete") is False:
            continue
        lines = row.get("text", "").splitlines()
        for index, line in enumerate(lines):
            if line.strip():
                item = {**row, "text": line}
                if len(lines) > 1:
                    item["source_ref"] = {**row.get("source_ref", {}), "line_in_unit": index+1}
                yield item


def _identity(quality, key):
    return list(dict.fromkeys(_plain(item.get("value"), 120) for item in quality.get("identity", {}).get(key, []) if item.get("value")))[:4]


def build_document_overview(report, metrics, intelligence, lang="ko", *, document_data=None, clinical_documents=None):
    quality = intelligence.get("quality", {})
    composition = quality.get("composition", [])
    sections = [s for s in report.get("sections", []) if s.get("kind") != "toc"
                and s.get("evidence_status") not in {"toc_only", "heading_only", "cross_reference_only"}]
    product = _identity(quality, "product")
    ingredient = _identity(quality, "ingredient")
    title = " / ".join(product) or _t(lang, "업로드 문서 요약", "Uploaded document overview")
    intro = (_t(lang, "주성분: ", "Active ingredient: ") + " / ".join(ingredient)) if ingredient else _t(lang, "주성분 역할은 원문 근거에서 추가 확인이 필요합니다.", "Active-ingredient roles need further source confirmation.")
    by_id = {s.get("id"): s for s in sections}
    factors = reported_similarity_factors(sections)
    factor_sections = {factor['section_id'] for factor in factors}
    passport_sections = {m.get("section_id") for m in metrics
                         if m.get("record_kind") == "timepoint_observation"
                         and m.get("table_layout") == "pdf_stability_passport"}
    categories = []
    for key, ko, en, subko, suben in CATEGORIES:
        matched = []
        for section in sections:
            text = " ".join((section.get("code", ""), section.get("title", ""), section.get("text", "")[:40000],
                             " ".join(str(r.get("source_ref", {}).get("sheet", "")) for r in list(_rows(section))[:10])))
            if (re.search(_PATTERNS[key], text, re.I)
                or (key == "stability" and section.get("id") in passport_sections)
                or (key == "equivalence" and section.get("id") in factor_sections)):
                matched.append(section)
        sources = [_source(s) for s in matched]
        combined = "\n".join(s.get("title", "") + "\n" + s.get("text", "")[:40000] for s in matched)
        subgroups = [_t(lang, kr, english) for kr, english, pattern in _SUBGROUPS[key] if re.search(pattern, combined, re.I)]
        facts, records = [], []
        evidence_level = "related_content"
        quality_background = bool(matched) and all(
            re.match(r'^(?:3\.2|2\.3)\.',s.get('code',''))
            and not re.match(r'^3\.2\.(?:S\.7|P\.8)(?:\.|$)',s.get('code',''))
            for s in matched)
        if key == "product":
            seen = set()
            for item in composition:
                token = (item.get("component"), item.get("amount"), item.get("function"), item.get("strength"), item.get("evidence_status"))
                if token in seen:
                    continue
                seen.add(token)
                role = _plain(item.get("function"), 45) or _t(lang, "역할 미기재", "Role unstated")
                strength = _plain(item.get("strength"), 40)
                text = _plain(item.get("component"), 100) + " · " + _plain(item.get("amount"), 100)
                if strength:
                    text += _t(lang, " [", " [") + strength + _t(lang, " 제품]", " presentation]")
                text += " · " + role
                if item.get("evidence_status") == "formula_cache":
                    text += _t(lang, " · 수식 저장값", " · formula cache")
                records.append({"text": text, **{k: deepcopy(item.get(k, "")) for k in ("document_id", "document_name", "section_id", "location", "source_ref")}})
            facts = [r["text"] for r in records[:3]]
            if records:
                summary = _t(lang, "조성에서 ", "Composition includes ") + "; ".join(facts) + (f" 외 {len(records)-3}개 표기." if lang == "ko" and len(records)>3 else ".")
                if any(r.get('composition_context')=='manufacturing_formula' for r in composition):
                    summary += _t(lang," 제조공정 투입량을 포함하며 최종 잔존량·성분 역할은 별도 확인이 필요합니다."," Includes manufacturing inputs; final presence and component roles need separate confirmation.")
            else:
                summary = _t(lang, "제품·원료 관련 내용을 찾았으나 성분별 조성은 아직 구조화하지 못했습니다.", "Product/substance content was found, but component amounts are not structured yet.")
            identity_documents = {item.get('document_id') for field in ('product', 'ingredient')
                                  for item in quality.get('identity', {}).get(field, []) if item.get('document_id')}
            related_origins = [relation for relation in (document_data or {}).get('origin_relationships', [])
                               if relation.get('kind') == 'origin' and relation.get('document_id') in identity_documents]
            if related_origins:
                origin = related_origins[0]
                name = _plain(origin.get('entity'), 80) + (' (' + _plain(origin.get('abbr'), 20) + ')' if origin.get('abbr') else '')
                summary += _t(lang, ' 관련 성분 기원: ', ' Related-substance origin: ') + name + ' ← ' + _plain(origin.get('origin'), 80)
                summary += _t(lang, '로 기재되어 있으며, 투입 API의 제조·배치 출처와 구분합니다.', '; this remains separate from the input API manufacturing or batch source.')
                records.append({'text': name + ' ← ' + _plain(origin.get('origin'), 80),
                                **{field: deepcopy(origin.get(field, '')) for field in ('document_id', 'document_name', 'location', 'source_ref')},
                                'section_id': '', 'section_code': ''})
        elif key == "quality":
            controls = quality.get("controls", [])
            tests = list(dict.fromkeys(_plain(r.get("test"), 70) for r in controls if r.get("test")))
            facts = tests[:6]
            sources.extend(_source(by_id[r["section_id"]], r) for r in controls if r.get("section_id") in by_id)
            groups=[]
            for entity, kr, english in (("substance","원료","Substance"),("product","완제","Product")):
                names=list(dict.fromkeys(_plain(r.get('test'),45) for r in controls if r.get('entity')==entity and r.get('test')))[:4]
                if names:groups.append(_t(lang,kr,english)+": "+" · ".join(names))
            if tests:
                summary = "; ".join(groups) if groups else _t(lang,"주요 관리항목: ","Main controls: ")+" · ".join(facts)
                criterion=next((r for r in controls if r.get('criterion') and re.match(r'^(?:assay|함량|정량)(?:\b|시험)',r.get('test',''),re.I)),None)
                criterion=criterion or next((r for r in controls if r.get('criterion')),None)
                if criterion:
                    summary += _t(lang,". 기재 기준 예: ",". Example stated criterion: ")+_plain(criterion.get('test'),40)+" · "+_plain(criterion['criterion'],90)
                summary+='.'
                if criterion:
                    examples=[r for r in controls if r.get('record_scope')=='development_batch_comparison'
                              and r.get('test')==criterion.get('test') and r.get('criterion')==criterion.get('criterion')
                              and r.get('document_id')==criterion.get('document_id') and r.get('section_id')==criterion.get('section_id')
                              and r.get('batch') and r.get('result') not in (None,'')][:3]
                    if examples:
                        summary += _t(lang,' 개발 배치 기재값: ','Reported development batches: ')+'; '.join(_plain(r['batch'],25)+' '+_plain(r['result'],35) for r in examples)+'.'
            else:
                summary = _t(lang, "기준·시험법 관련 서술이 있으나 정형 관리항목은 미식별입니다.", "Criteria/procedure content is present; structured controls remain unidentified.")
            seen_conditions=set()
            for section in sections:
                heading=section.get('title','')
                for row in _rows(section):
                    context=row.get('text','')+' '+str(row.get('source_ref',{}).get('sheet',''))
                    if not re.search(r'dissolution|용출(?!물)|\bDiss[_\s\d]',context+' '+heading,re.I):
                        continue
                    for value in _ATOMS.findall(row.get('text','')):
                        value=re.sub(r'\s+',' ',value).strip()
                        if value not in seen_conditions:
                            seen_conditions.add(value);records.append({'text':value,**_source(section,row)})
            if records:
                summary+=_t(lang,' 용출 관련 조건·조제량 표기: ',' Dissolution-related condition/preparation mentions: ')+'; '.join(r['text'] for r in records[:6])+'.'
        elif key in {"equivalence", "stability"}:
            seen = set()
            for section in matched:
                for row in _rows(section):
                    ref = row.get("source_ref", {})
                    heading = section.get("title", "") + " " + section.get("code", "")
                    context = row.get("text", "") + " " + str(ref.get("sheet", ""))
                    explicit_heading = bool(re.search(_PATTERNS[key], heading, re.I))
                    if key == "stability":
                        explicit_heading |= bool(re.match(r"3\.2\.(?:S\.7|P\.8)(?:\.|$)", section.get("code", "")))
                    if not explicit_heading and not re.search(_PATTERNS[key], context, re.I):
                        continue
                    for found in _ATOMS.findall(row.get("text", "")):
                        value = re.sub(r"\s+", " ", found).strip()
                        if value in seen:
                            continue
                        if key == "stability" and not re.search(r"℃|°|RH|개월|month", value, re.I):
                            continue
                        seen.add(value)
                        records.append({"text": value, **_source(section, row)})
            facts = [r["text"] for r in records[:6]]
            summary = (" · ".join(subgroups) or _t(lang, ko, en)) + _t(lang, " 관련 자료를 다룹니다.", " related evidence is discussed.")
            if facts:
                summary += _t(lang, " 조건 표기: ", " Stated conditions: ") + "; ".join(facts) + "."
            if key=='stability':
                eligible={s.get('id') for s in matched if s.get('id') in passport_sections or re.search(_PATTERNS[key],s.get('title',''),re.I) or re.match(r'3\.2\.(?:S\.7|P\.8)(?:\.|$)',s.get('code',''))}
                observation=next((m for m in metrics if m.get('section_id') in eligible and m.get('record_kind')=='timepoint_observation' and m.get('result') not in (None,'')),None)
                if observation:
                    evidence_level = 'structured_observations'
                    sample=_plain(observation.get('test'),50)+" · "+_plain(observation.get('result'),55)+" ("+" · ".join(_plain(observation.get(f),40) for f in ('batch','timepoint') if observation.get(f))+")"
                    summary += _t(lang,' 기재 결과 예: ',' Example reported result: ')+sample+'.'
                    if observation.get('source_ref', {}).get('ocr') or observation.get('verification_required'):
                        summary += _t(lang,' 스캔 인식값으로 원문 대조가 필요합니다.',' OCR values require source verification.')
                    records.append({'text':sample,**_source(by_id[observation['section_id']],observation)})
                elif quality_background:
                    evidence_level = 'quality_narrative'
                    summary = _t(lang,'품질·제제개발 문서에 안정성 관련 서술이 있습니다. 장기·가속·가혹 시험의 배치·시점별 실측 결과는 아직 구조화되지 않았습니다.',
                                 'Quality/development content mentions stability. Batch/time-point results for long-term, accelerated or stress studies are not structured here.')
            elif factors:
                evidence_level = 'reported_similarity_factors'
                records = factors + records
                values = list(dict.fromkeys(factor['raw_value'] for factor in factors))
                facts = ['f2 = '+value for value in values] + facts
                summary = _t(lang,'비교용출 관련 문서 기재 f2: ','Reported dissolution similarity factors: ')+', '.join(values)+'.'
                summary += _t(lang,' 계산 조건·시험 개수·변동성과 저자의 판정 근거는 별도 확인이 필요합니다. 생동시험 결과로 전환하지 않습니다.',
                              'Confirm calculation conditions, unit counts, variability and the author’s rationale. These are not in-vivo bioequivalence results.')
            if key != 'equivalence' or not factors:
                summary += _t(lang, " 조건 언급을 개별 배치 결과나 동등성·사용기간 결론으로 확정하지 않았습니다.", "Condition mentions do not establish batch linkage, equivalence or shelf life.")
        elif key == "nonclinical":
            studies = intelligence.get("nonclinical", {}).get("studies", [])
            types = list(dict.fromkeys(_plain(s.get("study_type"), 80) for s in studies if s.get("study_type")))
            facts = types[:4]
            summary = (_t(lang, "독성 자료: ", "Toxicology content: ") + " · ".join(facts) + ".") if facts else _t(lang, "전임상·독성 관련 서술을 찾았습니다. 시험 종류와 실제 결과의 구조화 여부를 확인하세요.", "Nonclinical/toxicology content was located. Inspect study types and whether results are structured.")
            if quality_background:
                evidence_level = 'quality_narrative'
                summary = _t(lang,'품질·제제개발 문서 내 약리·독성 관련 설명입니다. 이 설명만으로 제품의 전임상 시험 결과를 확보했다고 보지 않습니다.',
                             'Pharmacology/toxicology is discussed within quality/development content. This alone does not establish product-specific nonclinical study results.')
        elif key == "safety":
            facts = subgroups
            summary = " · ".join(subgroups) + _t(lang, " 관련 서술이 있습니다. 임상 부작용, 비임상 소견 및 일반적 주의 문구의 적용 범위는 별도 확인이 필요합니다.", " related statements were found. Clinical events, nonclinical findings and general precautions require separate context review.")
        else:
            issues = intelligence.get("resolution", {}).get("issues", [])
            facts = subgroups
            summary = (" · ".join(subgroups) + _t(lang, " 관련 내용이 포함되어 있습니다.", " related content is included."))
            if issues:
                summary += _t(lang, " 보완·대응 근거를 별도 검토할 수 있습니다.", "Follow-up/response evidence is available for separate review.")
        if not matched and not records and not facts:
            summary = _t(lang, "읽은 범위에서 관련 근거를 식별하지 못했습니다. 문서 미제출을 뜻하지 않습니다.", "No related evidence was identified in the analysed input; this does not establish non-submission.")
        linked=[]
        for record in records:
            if record.get("section_id") in by_id:
                linked.append(_source(by_id[record["section_id"]], record))
        sources=linked+sources
        unique_sources = []
        seen = set()
        for source in sources:
            token = (source["document_id"], source["section_id"], source["location"])
            if token not in seen:
                seen.add(token);unique_sources.append(source)
        categories.append({"key":key, "title":_t(lang,ko,en), "subgroups":list(subko if lang=="ko" else suben),
                           "identified_subgroups":subgroups, "summary":summary, "facts":facts, "records":records[:500],
                           "evidence_level":evidence_level,
                           "sources":unique_sources[:200], "status":"identified" if matched or records or facts else "not_identified"})
    from document_summary_model import build_summary_details
    detail_bundle=build_summary_details(report,metrics,intelligence,lang,document_data=document_data,clinical_documents=clinical_documents)
    for category in categories:
        dense=detail_bundle['categories'][category['key']]
        category.update(dense)
        if category['key']=='stability':
            # Do not retain the earlier isolated duration atoms alongside the
            # scoped facts (e.g. an API retest period shown as DP stability).
            category['records']=deepcopy(dense['details'])
        if dense['details']:
            scopes={'substance':_t(lang,'원료','Substance'),'product':_t(lang,'완제','Product'),'unassigned':_t(lang,'범위 미확인','Entity unconfirmed')}
            category['concrete_summary']='; '.join(scopes[f['entity']]+' · '+f['text'] for f in dense['highlights'][:4])
            if category['key'] in {'quality','nonclinical','safety','other'}:
                category['summary']=category['concrete_summary']
            elif category['key']=='stability':
                category['summary']=_t(lang,'안정성 관련 자료 · ','Stability content · ')+category['concrete_summary']
                category['summary']+=_t(lang,'. 기재 조건·기간과 배치별 관측·예측은 구분합니다.','. Stated settings/periods stay separate from batch observations or predictions.')
                if any(f['verification_required'] for f in dense['highlights']):
                    category['summary']+=_t(lang,' 스캔 인식값은 원문 대조가 필요합니다.',' OCR values require source verification.')
            elif category['key']=='product' and not composition:
                category['summary']=category['concrete_summary']+_t(lang,'. 성분의 역할·정량 조성·대상품 적용성은 별도 확인합니다.','. Confirm ingredient roles, quantitative composition and product applicability separately.')
            # Keep compatibility navigation useful: previously quality, safety,
            # toxicology and manufacturing had an empty record list despite
            # already extracted structured facts.
            known={(r.get('document_id'),r.get('section_id'),r.get('location'),r.get('text')) for r in category['records']}
            for fact in dense['details']:
                token=(fact['document_id'],fact['section_id'],fact['location'],fact['text'])
                if token not in known and len(category['records'])<500:category['records'].append(deepcopy(fact));known.add(token)
            for fact in dense['highlights']:
                if not any(s.get('section_id')==fact['section_id'] and s.get('location')==fact['location'] and s.get('document_id')==fact['document_id'] for s in category['sources']):
                    category['sources'].append({key:deepcopy(fact[key]) for key in ('document_id','document_name','section_id','section_code','location','source_ref')})
            category['status']='identified'
        else:category['concrete_summary']=''
    if not product:
        names=list(dict.fromkeys(f['display_value'] for f in detail_bundle['categories']['product']['details'] if f['kind']=='product_name'))
        if names:title=' / '.join(names[:3])
    return {"title":title,"intro":intro,"categories":categories,"method":"source_linked_category_summary","review_status":"unconfirmed",
            "summary_build":detail_bundle['build'],"section_summaries":detail_bundle['section_summaries'],"coverage":{'fact_count':detail_bundle['fact_count'],'available_fact_count':detail_bundle['available_fact_count'],'omitted_fact_count':detail_bundle['omitted_fact_count'],'limited':detail_bundle['limited'],'basis':'read_scope_not_submission_completeness'}}


def overview_memo(overview):
    lines=[overview['title'],overview['intro'],'']
    for item in overview['categories']:
        lines += [item['title'],item['summary']]
        for fact in item.get('details',[]):
            source=' · '.join(str(fact.get(k,'')) for k in ('document_name','section_code','location') if fact.get(k))
            value=fact['value'] if not fact.get('value_omitted') else fact['display_value']
            lines.append('- '+fact['label']+' · '+value+' ['+fact['entity']+' · '+fact['statement_state']+' · '+source+']')
        for missing in item.get('missing_fields',[]):
            lines.append('- '+missing['label']+' · '+missing['scope_note'])
        lines.append('')
    return '\n'.join(lines)
