"""A compact, navigable explanation of each VCC workspace."""
from html import escape

import streamlit as st

# Describes capabilities, never test execution, regulatory status or approvals.
FEATURES = {
    "ctd":("documents","문서 검증·위험 사전 경고","Document review and early warnings","CTD·기시법·IB 파일","추출한 본문과 표에서 ML 문구 후보와 수치·식별 정보 차이 확인","원문 위치·영향·확인 질문과 JSON"),
    "extract":("documents","문서 분석","Document analysis","PDF·DOCX·XLSX·TXT","식별 정보·표·주제를 요약하고 원문 위치 확인","추출 결과·원문 텍스트"),
    "intake":("documents","고객 문서 접수","Document intake","받은 파일과 적용 섹션","접수 상태·누락 자료·담당자·기한 정리","추가자료 요청 목록"),
    "documents":("documents","문서 작업공간","Document workspace","접수 원문과 검토한 값","원문 위치·확인값·검토자 연결","출처가 연결된 검토 기록"),
    "reference":("quality","기시법·기준 비교","Method / criteria references","성분·제품명과 원료/완제 범위","약전·공개 자료의 판본·적용 범위 확인","근거가 표시된 기본 설정 후보"),
    "reference_review":("quality","기시법 세부 검토","Detailed method review","조회한 기준과 분석 조건","시험항목·방법·계산·주의점 대조","세부 검토와 확인할 근거"),
    "spec":("quality","기준 설정 근거","Specification rationale","시험항목·규격·시험법","수치의 설정 근거와 보완 질문 검토","항목별 검토 의견"),
    "dmf":("quality","원료·완제 연결","API-to-product bridge","공급자 자료와 신청자 확인 근거","DMF 정보가 완제 품질 근거로 연결되는지 확인","연결 상태와 후속 조치"),
    "method":("analysis","분석법 작업공간","Analytical workspace","제품·시험법·표준액·검액 조제","희석 단계·농도·회수율을 독립 계산","방법 기록·계산 근거·Excel"),
    "validation":("analysis","계산·밸리데이션","Calculation / validation","직접 입력 또는 Excel 셀 블록","측정값·공란·수식 캐시를 구분해 검토","결과표·셀 출처·검토 메모"),
    "studio":("investigation","검토 스튜디오","Review studio","연결된 로컬 사례의 관찰된 차이","근거 → 가설 → 검증 → 영향 → 기록","조사 상태와 확인할 다음 근거"),
    "trace":("investigation","근거·변경 추적","Evidence / change trace","출처·방법 판본·실행·주장","변경·상충·적용 범위를 연결해 확인","근거 그래프와 추적 기록"),
    "evidence":("investigation","CTD 근거 맵","CTD evidence map","CTD 항목별 출처·담당자","근거·질문·보완사항을 연결","항목별 다음 행동"),
    "dashboard":("investigation","근거 현황","Evidence overview","현재 입력한 문서·검토 상태","미해결 항목과 필요한 근거 확인","검토 우선순위와 질문"),
    "response":("delivery","RA 검토 메모","RA review memo","현재 입력값과 검토 의견","출처·담당자·CTD 보완 위치 정리","내려받을 검토 초안"),
    "case":("delivery","연계 사례","Linked case","앱에 제공된 사례 정보","입력에서 검토 메모까지 업무 흐름 확인","사례별 검토 관점"),
    "sokcheong_review":("delivery","연결 문서 사례 검토","Connected document case","서버에 연결된 비공개 사례","기시법 항목·기준·MV 근거 검토","항목별 원문 확인 결과"),
    "launcher":("delivery","연결 앱","Connected apps","이어갈 업무 선택","연결된 앱의 목적과 대상 확인","연결 정보·실행 명령 확인"),
}
GROUPS={"documents":("문서·비교","Documents / comparison"),"quality":("기준·품질","Criteria / quality"),
        "analysis":("분석·계산","Analysis / calculation"),"investigation":("근거·원인","Evidence / investigation"),"delivery":("결과·사례","Delivery / cases")}
EN_FLOW={"documents":("Source documents","Identify, organise and compare evidence","Summaries, source links and exports"),
         "quality":("Product / ingredient and scope","Review criteria, versions and applicability","Reference candidates and follow-up questions"),
         "analysis":("Preparations or Excel cells","Review calculations, blanks and formula snapshots","Results, provenance and a review memo"),
         "investigation":("Sources, methods and discrepancies","Link evidence, hypotheses and checks","Review state and the next evidence needed"),
         "delivery":("Current review or a connected case","Inspect sources, scope and unresolved items","A review draft or the next workspace")}


def render(lang, go_to_page):
    ko=lang=="ko"
    group=st.radio("업무 흐름" if ko else "Workflow",list(GROUPS),format_func=lambda key:GROUPS[key][0 if ko else 1],horizontal=True,key="vcc_guide_group")
    options=[key for key,item in FEATURES.items() if item[0]==group]
    feature=st.selectbox("소개할 기능" if ko else "Feature to introduce",options,format_func=lambda key:FEATURES[key][1 if ko else 2],key="vcc_guide_feature_"+group)
    item=FEATURES[feature]
    labels=("무엇을 넣나요","어떻게 검토하나요","무엇이 남나요") if ko else ("INPUT","REVIEW","OUTPUT")
    values=item[3:] if ko else EN_FLOW[group]
    if feature == "ctd" and not ko:
        values=("CTD, methods and other source documents", "Screen extracted text with ML and compare limits and identity details",
                "Source locations, possible impacts, follow-up questions and JSON")
    st.html('''<style>
.vcc-guide-flow{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:18px;margin:15px 0}.vcc-guide-step{position:relative;border-top:2px solid #c6ddda;padding:15px 0;min-width:0}.vcc-guide-step small{display:block;color:#426e66;font-size:.76rem;margin-bottom:9px}.vcc-guide-step p{color:#345e6b;font-size:.87rem;line-height:1.85;margin:0;overflow-wrap:anywhere}.vcc-guide-step:not(:last-child)::after{content:'→';position:absolute;right:-12px;top:46%;color:#526d76}
@keyframes vcc-guide-reveal{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:translateY(0)}}
@media(prefers-reduced-motion:no-preference){.vcc-guide-step{animation:vcc-guide-reveal .4s ease-out both}.vcc-guide-step:nth-child(2){animation-delay:.08s}.vcc-guide-step:nth-child(3){animation-delay:.16s}}
@media(max-width:700px){.vcc-guide-flow{grid-template-columns:1fr}.vcc-guide-step::after{display:none}}
</style><div class="vcc-guide-flow">'''+''.join(f'<article class="vcc-guide-step"><small>{i:02d} · {escape(label)}</small><p>{escape(value)}</p></article>' for i,(label,value) in enumerate(zip(labels,values),1))+'</div>')
    if feature in {"studio","sokcheong_review"}:
        st.caption("로컬 사례 연결이 필요한 기능입니다. 공개 앱에는 업무자료가 기본 포함되지 않습니다." if ko else "Requires a configured local case. Private business files are not bundled into the public app.")
    st.button("이 기능 사용하기" if ko else "Open this feature",key="vcc_guide_open",icon=":material/arrow_forward:",type="primary",on_click=go_to_page,args=(feature,))
