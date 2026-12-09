"""Shared visual language and finite, reduced-motion-aware presentation effects."""
from base64 import b64encode
from html import escape


SHELL_STYLE = """
<style>
:root {
  --vcc-ink:#18313f; --vcc-muted:#607581; --vcc-line:#dce6e9;
  --vcc-accent:#087e79; --vcc-surface:#fff; --vcc-canvas:#f5f8f9;
  --vcc-ease:cubic-bezier(.2,.75,.25,1);
}
[data-testid="stAppViewContainer"] {background:var(--vcc-canvas);}
[data-testid="stHeader"] {background:rgba(245,248,249,.94);}
[data-testid="stSidebar"] {background:#edf3f5; border-right:1px solid var(--vcc-line);}
.block-container {max-width:1320px; padding:3.6rem 2.5rem 3rem;}
h1,h2,h3,h4 {letter-spacing:-.035em; word-break:keep-all;}
[data-testid="stWidgetLabel"] p {font-size:.85rem; font-weight:550; color:#3b5563;}
[data-testid="stTextInput"] input,[data-testid="stNumberInput"] input {font-variant-numeric:tabular-nums;}
[data-testid="stTextInputRootElement"],[data-testid="stNumberInputContainer"] {border-radius:9px;}
[data-testid="stMetric"] {padding:16px 18px; border:1px solid var(--vcc-line); border-radius:13px; background:#fff;}
[data-testid="stMetricLabel"] p {font-size:.8rem; white-space:normal; color:var(--vcc-muted);}
[data-testid="stMetricValue"] {font-size:1.7rem; font-weight:650; color:var(--vcc-ink); font-variant-numeric:tabular-nums;}
[data-testid="stExpander"] {border-color:var(--vcc-line); border-radius:12px; background:#fff; overflow:hidden;}
[data-testid="stExpander"] summary {padding:.8rem 1rem;}
[data-testid="stForm"] {border-color:var(--vcc-line); border-radius:14px; background:#fff;}
[data-testid="stVerticalBlockBorderWrapper"] {border-color:var(--vcc-line); border-radius:12px;}
[data-testid="stTabs"] [role="tablist"] {gap:7px; overflow-x:auto; border-bottom:1px solid var(--vcc-line);}
[data-testid="stTabs"] [role="tab"] {height:auto; min-height:44px; padding:10px 14px; border-radius:9px 9px 0 0; white-space:nowrap; flex-shrink:0; font-size:.88rem;}
[data-testid="stTabs"] [role="tab"][aria-selected="true"] {color:#086f6b; background:#e6f3f0; font-weight:650;}
[data-testid="stDataFrame"] {border-radius:11px; overflow:hidden; border:1px solid var(--vcc-line);}
.stButton button,.stDownloadButton button,[data-testid="stFormSubmitButton"] button {border-radius:9px; min-height:42px;}
.stButton button:focus-visible,.stDownloadButton button:focus-visible {outline:3px solid #098680; outline-offset:3px;}
.vcc-brand {display:flex; align-items:center; gap:11px; font-size:1.12rem; font-weight:750; color:var(--vcc-ink); letter-spacing:-.035em;}
.vcc-brand-mark {display:grid; place-items:center; width:37px; height:37px; border-radius:11px; background:linear-gradient(140deg,#173747,#09867d); box-shadow:0 5px 12px #123b4220; flex:none;}
.vcc-brand-mark::after {content:""; width:15px; height:8px; border-left:2px solid #d9fff3; border-bottom:2px solid #d9fff3; transform:rotate(-45deg) translate(1px,-1px);}
.vcc-workspace-header {display:flex; align-items:center; justify-content:space-between; gap:20px; padding:3px 0 20px; margin-bottom:18px; border-bottom:1px solid var(--vcc-line);}
.vcc-workspace-header .vcc-brand {font-size:1.38rem;}
.vcc-workspace-header h1 {font-size:inherit; font-weight:inherit; color:inherit; letter-spacing:inherit; line-height:1.3; margin:0; padding:0;}
.vcc-brand-copy small {display:block; margin-top:3px; font-size:.72rem; font-weight:450; color:var(--vcc-muted); letter-spacing:.015em;}
.vcc-workspace-note {font-size:.8rem; color:var(--vcc-muted); display:flex; align-items:center; gap:8px;}
.vcc-workspace-note::before {content:""; width:16px; height:1px; background:#83a9ad;}
.vcc-guidance {border:1px solid #d6e7e4; border-left:3px solid #13867b; padding:14px 18px; margin:5px 0 18px; border-radius:0 12px 12px 0; background:#f0f8f6; color:var(--vcc-ink);}
.vcc-guidance strong {display:block; font-size:.94rem; margin-bottom:5px;}
.vcc-guidance span {font-size:.86rem; color:#4a6871; line-height:1.65;}
.tg-review-stat,.tg-review-action,.tg-review-scores,.tg-module-card,.tg-launcher-card {box-shadow:0 3px 12px #17354205; border-color:var(--vcc-line);}
.tg-section-intro {box-shadow:none; border-color:var(--vcc-line); background:linear-gradient(110deg,#edf6f4,#fff 75%);}
@keyframes vcc-reveal {from {opacity:0; transform:translateY(10px);} to {opacity:1; transform:translateY(0);}}
@media(prefers-reduced-motion:no-preference) {
 .vcc-workspace-header {animation:vcc-reveal 420ms var(--vcc-ease) both;}
 .stButton button,.stDownloadButton button,[data-testid="stFormSubmitButton"] button {transition:background 160ms ease,border-color 160ms ease,box-shadow 180ms ease,transform 180ms var(--vcc-ease);}
 .stButton button:not(:disabled):hover,.stDownloadButton button:not(:disabled):hover {transform:translateY(-1px); box-shadow:0 4px 12px #17354212;}
 .stButton button:active {transform:translateY(0);}
 .tg-review-stat {animation:vcc-reveal 450ms var(--vcc-ease) both;}
 .tg-review-stat:nth-child(2) {animation-delay:65ms;}
 .tg-review-stat:nth-child(3) {animation-delay:130ms;}
}
@media(max-width:760px) {
 .block-container {padding:3.5rem 1.1rem 2rem;}
 .vcc-workspace-header {padding-bottom:15px; margin-bottom:14px;}
 .vcc-workspace-header .vcc-brand {font-size:1.15rem;}
 .vcc-workspace-note {display:none;}
 [data-testid="stMetric"] {padding:12px 13px;}
 [data-testid="stMetricValue"] {font-size:1.4rem;}
}
@media(prefers-reduced-motion:reduce) {
 .vcc-workspace-header,.tg-review-stat,.tg-review-track > span {animation:none!important;}
 .tg-module-card,.tg-module-card:hover,.tg-nav-item,.tg-nav-item:hover {animation:none!important; transition:none!important; transform:none!important;}
 .stButton button,.stDownloadButton button,[data-testid="stFormSubmitButton"] button {transition:none!important; transform:none!important;}
}
</style>
"""


LANDING_STYLE = """
<style>
.vcc-hero {display:grid; grid-template-columns:1.05fr 1fr; align-items:center; gap:22px; position:relative; isolation:isolate; overflow:hidden; padding:clamp(26px,3vw,38px); border:1px solid #254d5d; border-radius:23px; background:radial-gradient(ellipse at 95% 0%,#23686190,transparent 58%),linear-gradient(125deg,#122b3c,#153e4b); box-shadow:0 18px 42px #16344112;}
.vcc-hero::before {content:""; position:absolute; inset:0; z-index:-1; opacity:.13; background-image:radial-gradient(#a9d4ce 1px,transparent 1px); background-size:22px 22px; mask-image:linear-gradient(100deg,transparent,#000);}
.vcc-hero-eyebrow {display:flex; align-items:center; gap:9px; color:#a4d8d0; font-size:.68rem; font-weight:650; letter-spacing:.16em; margin-bottom:20px;}
.vcc-hero-eyebrow::before {content:""; width:22px; height:2px; background:#6ee0c2;}
.vcc-hero h1 {font-size:clamp(2rem,3.5vw,3.35rem); color:#fff; font-weight:650; letter-spacing:-.055em; line-height:1.2; margin:0 0 18px; padding:0; white-space:pre-line; word-break:keep-all;}
.vcc-hero p {font-size:.96rem; color:#c7dce0; line-height:1.8; margin:0; max-width:39ch; word-break:keep-all;}
.vcc-hero-visual {width:100%; min-width:0; display:flex; flex-direction:column; align-items:center; gap:9px;}
.vcc-map {width:100%; height:auto; overflow:visible; max-width:390px;}
.vcc-map-caption {color:#9dc7c7; font-size:.7rem; letter-spacing:.025em;}
.st-key-vcc_landing_entry {margin-top:18px;}
.st-key-vcc_reference_lookup {padding:15px 18px; border:1px solid #d7e5e7; border-radius:14px; background:#fff; box-shadow:0 3px 10px #17354203;}
.st-key-vcc_reference_lookup [data-testid="stHorizontalBlock"] {display:grid; grid-template-columns:minmax(0,1fr) auto; align-items:end; gap:12px;}
.st-key-vcc_reference_lookup [data-testid="stColumn"] {width:100%!important; min-width:0!important;}
.st-key-landing_extract_button button {min-height:72px; padding:14px; width:100%; background:#edf4f7; border-color:#d1e0e6; color:#244b5c;}
.vcc-flow {--vcc-flow-gap:30px; display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:var(--vcc-flow-gap); padding:0; margin:0; list-style:none;}
[data-testid="stMarkdownContainer"] ol.vcc-flow {padding:0; margin:22px 0 10px;}
.vcc-flow li {display:flex; align-items:center; justify-content:center; position:relative; gap:10px; margin:0; padding:10px 8px; color:#4c6672; font-size:.84rem; font-weight:550; min-width:0;}
.vcc-flow-number {display:grid; place-items:center; width:26px; height:26px; flex:none; border:1px solid #c9dedd; border-radius:50%; font-size:.7rem; color:#197b73; background:#eaf5f1; font-variant-numeric:tabular-nums;}
.vcc-flow li:not(:last-child)::after {content:""; width:calc(var(--vcc-flow-gap) + 20px); height:1px; position:absolute; left:calc(100% - 10px); top:50%; background:#bad4d4; transform-origin:left;}
.st-key-vcc_landing_actions [data-testid="stHorizontalBlock"] {display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:12px; align-items:stretch;}
.st-key-vcc_landing_actions [data-testid="stColumn"] {width:100%!important; min-width:0!important;}
.st-key-vcc_landing_actions .stButton button {width:100%; min-height:108px; display:flex; flex-direction:column; justify-content:center; gap:12px; padding:18px 10px; border:1px solid #d6e3e7; border-radius:14px; color:#244957; background:#fff; box-shadow:0 3px 10px #17354204; text-align:center;}
.st-key-vcc_landing_actions .stButton button[data-testid="stBaseButton-primary"] {color:#0c625e; border-color:#aad2c9; background:linear-gradient(140deg,#e6f5ee,#f9fdfb);}
.st-key-vcc_landing_actions .stButton button [data-testid="stIconMaterial"] {font-size:26px; color:#27867d;}
.st-key-vcc_landing_actions .stButton button p {color:inherit; font-size:.87rem; font-weight:650; line-height:1.45; white-space:normal; word-break:keep-all; margin:0;}
.st-key-vcc_landing_actions .stButton button:hover {border-color:#5caaa0; box-shadow:0 9px 20px #17354212;}
.st-key-vcc_landing_actions .stButton button:focus-visible {outline:3px solid #0b847a; outline-offset:3px;}
.vcc-section-label {display:flex; align-items:center; gap:9px; margin:25px 0 13px; color:#526c76; font-size:.72rem; font-weight:650; letter-spacing:.07em;}
.vcc-section-label::before {content:""; width:18px; height:1px; background:#91b7b8;}
.vcc-example {display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:12px; margin:0;}
[data-testid="stHtml"] dl.vcc-example {padding:0;}
.vcc-example > div {border:1px solid #dce6e9; border-radius:13px; padding:17px 18px; background:#fff; color:#365363;}
.vcc-example dt {display:flex; align-items:center; gap:9px; font-size:.8rem; font-weight:650; color:#46626b;}
.vcc-example-icon {display:grid; place-items:center; width:25px; height:25px; flex:none; border-radius:7px; background:#eaf4f1; color:#237c70; font-size:.85rem;}
.vcc-example > div:first-child .vcc-example-icon {color:#8f6321; background:#fbf0dd;}
.vcc-example dd {font-size:.88rem; margin:10px 0 0; line-height:1.65; word-break:keep-all;}
.st-key-vcc_trace_entry {margin-top:20px; padding:17px 20px; border:1px solid #cfe2df; border-radius:14px; background:linear-gradient(110deg,#eaf5f1,#f8fbfb);}
.vcc-trace-intro strong {display:block; color:#1b4c51; font-size:.96rem; margin-bottom:4px;}
.vcc-trace-intro p {margin:0; color:#527079; font-size:.84rem; line-height:1.65;}
@keyframes vcc-flow-connect {from {transform:scaleX(0);} to {transform:scaleX(1);}}
@media(prefers-reduced-motion:no-preference) {
 .vcc-hero {animation:vcc-reveal 550ms var(--vcc-ease) both;}
 .vcc-flow li {animation:vcc-reveal 450ms var(--delay,100ms) var(--vcc-ease) backwards;}
 .vcc-flow li:not(:last-child)::after {animation:vcc-flow-connect 650ms 300ms var(--vcc-ease) backwards;}
 .st-key-vcc_landing_actions .stButton button {animation:vcc-reveal 500ms var(--delay,150ms) var(--vcc-ease) backwards;}
 .st-key-vcc_landing_actions [data-testid="stColumn"]:nth-child(2) {--delay:220ms;}
 .st-key-vcc_landing_actions [data-testid="stColumn"]:nth-child(3) {--delay:290ms;}
 .st-key-vcc_landing_actions [data-testid="stColumn"]:nth-child(4) {--delay:360ms;}
 .st-key-vcc_landing_actions .stButton button:hover {transform:translateY(-4px);}
 .vcc-example > div {animation:vcc-reveal 550ms 200ms var(--vcc-ease) backwards;}
 .vcc-example > div:nth-child(2) {animation-delay:280ms;}
 .vcc-example > div:nth-child(3) {animation-delay:360ms;}
}
@media(max-width:850px) {
 .vcc-hero {grid-template-columns:1.12fr 1fr; gap:10px; padding:30px;}
 .vcc-hero h1 {font-size:2rem;}
 .vcc-hero p {font-size:.86rem;}
 .st-key-vcc_landing_actions [data-testid="stHorizontalBlock"] {grid-template-columns:repeat(2,minmax(0,1fr));}
}
@media(max-width:600px) {
 .vcc-hero {grid-template-columns:1fr; padding:25px 23px 20px; gap:20px; border-radius:18px;}
 .vcc-hero h1 {font-size:2.05rem;}
 .vcc-hero p {max-width:none;}
 .vcc-hero-eyebrow {margin-bottom:15px; font-size:.6rem;}
 .vcc-hero-visual {max-width:360px; margin:auto;}
 .st-key-vcc_reference_lookup [data-testid="stHorizontalBlock"] {grid-template-columns:1fr; gap:8px;}
 .st-key-landing_extract_button button {min-height:44px;}
 .vcc-flow {--vcc-flow-gap:8px;}
 .vcc-flow li {font-size:.74rem; gap:5px; padding:9px 0;}
 .vcc-flow li:not(:last-child)::after {width:8px; left:100%;}
 .vcc-flow-number {width:22px; height:22px; font-size:.64rem;}
 .vcc-example {grid-template-columns:1fr; gap:8px;}
 .vcc-example > div {padding:13px 16px;}
 .vcc-example dd {margin-top:6px;}
 .st-key-vcc_trace_entry {padding:15px;}
}
@media(max-width:480px) {
 .vcc-hero-visual {display:none;}
}
@media(prefers-reduced-motion:reduce) {
 .vcc-hero,.vcc-flow li,.vcc-flow li::after,
 .st-key-vcc_landing_actions .stButton button,.vcc-example > div {animation:none!important; transition:none!important;}
 .st-key-vcc_landing_actions .stButton button:hover {transform:none!important;}
}
</style>
"""


NAV_STYLE = """
<style>
.st-key-vcc_workflow {margin:0 0 16px;}
.st-key-vcc_workflow [data-testid="stHorizontalBlock"] {display:grid; grid-template-columns:repeat(7,minmax(0,1fr)); gap:8px; align-items:stretch;}
.st-key-vcc_workflow [data-testid="stColumn"] {width:100%!important; min-width:0!important;}
.st-key-vcc_workflow .stButton button {width:100%; min-height:66px; height:100%; padding:12px 9px; position:relative; border:1px solid #d8e4e8; border-radius:11px; background:#fff; color:#47616d; box-shadow:0 2px 5px #18354203;}
.st-key-vcc_workflow .stButton button p {font-size:.8rem; font-weight:550; line-height:1.35; color:inherit; word-break:keep-all; white-space:normal; margin:0;}
.st-key-vcc_workflow .stButton button [data-testid="stIconMaterial"] {font-size:22px; color:#547e84;}
.st-key-vcc_workflow .stButton button:hover {border-color:#8bbcb5; background:#f3faf7; color:#176e65;}
.st-key-vcc_workflow button[data-testid="stBaseButton-primary"] {background:linear-gradient(140deg,#dff1e9,#eef8f4); border-color:#82bbb0; color:#105f59; box-shadow:inset 0 -2px #21867b;}
.st-key-vcc_workflow button[data-testid="stBaseButton-primary"] [data-testid="stIconMaterial"] {color:#0d7d70;}
.st-key-vcc_workflow button:focus-visible {outline:3px solid #087e79; outline-offset:2px;}
@media(prefers-reduced-motion:no-preference) {
 .st-key-vcc_workflow button[data-testid="stBaseButton-primary"] {animation:vcc-reveal 330ms var(--vcc-ease) both;}
 .st-key-vcc_workflow .stButton button [data-testid="stIconMaterial"] {transition:transform 200ms var(--vcc-ease);}
 .st-key-vcc_workflow .stButton button:hover [data-testid="stIconMaterial"] {transform:translateY(-2px);}
}
@media(max-width:1200px) {.st-key-vcc_workflow [data-testid="stHorizontalBlock"] {grid-template-columns:repeat(3,minmax(0,1fr));}}
@media(max-width:600px) {
 .st-key-vcc_workflow [data-testid="stHorizontalBlock"] {gap:7px;}
 .st-key-vcc_workflow .stButton button {min-height:61px; padding:10px 6px;}
 .st-key-vcc_workflow .stButton button p {font-size:.73rem;}
 .st-key-vcc_workflow .stButton button [data-testid="stIconMaterial"] {font-size:19px;}
}
@media(prefers-reduced-motion:reduce) {
 .st-key-vcc_workflow button,.st-key-vcc_workflow button [data-testid="stIconMaterial"] {animation:none!important; transition:none!important; transform:none!important;}
}
</style>
"""


def workspace_header(lang: str) -> str:
    note = "원문에서 판단 근거까지" if lang == "ko" else "From source to review evidence"
    return ('<header class="vcc-workspace-header"><div class="vcc-brand">'
            '<span class="vcc-brand-mark" aria-hidden="true"></span><div class="vcc-brand-copy">'
            '<h1>ToxiGuard VCC</h1><small>Validation &amp; CMC Review</small></div></div>'
            f'<div class="vcc-workspace-note">{escape(note)}</div></header>')


def hero_visual(lang: str) -> str:
    """An illustrative relationship map, never a fabricated project status."""
    ko = lang == "ko"
    labels = (("문서 원문", "Source document"), ("방법 이력", "Method history"),
              ("배치·시험", "Batch & test"), ("확인값", "Checked value"),
              ("검토 메모", "Review memo"))
    positions = ((16, 30, 100), (254, 20, 200), (16, 190, 350), (254, 180, 450), (133, 110, 600))
    paths = ('M146 62H198Q218 62 218 90V130', 'M254 52H230Q218 52 218 90V130',
             'M146 222H190Q218 222 218 195V156', 'M254 212H235Q218 212 218 186V156')
    lines = ''.join(f'<path class="vcc-map-line" d="{path}"/>' for path in paths)
    routes = ''.join(f'<path class="vcc-map-route" d="{path}" style="animation-delay:{180+i*120}ms"/>' for i, path in enumerate(paths))
    nodes = []
    for index, ((kr, en), (x, y, delay)) in enumerate(zip(labels, positions)):
        central = index == 4
        width = 164 if central else 146
        fill, stroke = ("#215d60", "#7bcab5") if central else ("#1b4051", "#3b6874")
        label = kr if ko else en
        detail = ("연결된 근거" if ko else "Connected evidence") if central else ("SOURCE" if index == 0 else "VERSION" if index == 1 else "CONTEXT" if index == 2 else "REVIEW")
        nodes.append(f'<g class="vcc-map-node" style="--delay:{delay}ms"><rect x="{x}" y="{y}" width="{width}" height="64" rx="12" fill="{fill}" stroke="{stroke}"/>'
                     f'<circle cx="{x+19}" cy="{y+21}" r="4" fill="{"#9ee8c9" if central else "#74b5b1"}"/>'
                     f'<text x="{x+32}" y="{y+25}" class="vcc-map-label">{escape(label)}</text>'
                     f'<text x="{x+18}" y="{y+45}" class="vcc-map-sub">{escape(detail)}</text></g>')
    caption = "근거가 연결되는 과정 · 예시" if ko else "How evidence connects · illustration"
    # Streamlit sanitizes inline SVG. An image URI preserves the vector artwork
    # and its finite CSS animations without scripts or a third-party asset host.
    svg_style = '''<style>
    text {font-family:system-ui,-apple-system,"Apple SD Gothic Neo",sans-serif;}
    .vcc-map-label {font-size:12px;fill:#e7f4f2;font-weight:550;}
    .vcc-map-sub {font-size:9px;fill:#9bbfbe;}
    .vcc-map-line {stroke:#5e9e9d;stroke-width:1.3;fill:none;}
    .vcc-map-route {stroke:#7ae0c2;stroke-width:2;fill:none;stroke-dasharray:440;}
    .vcc-map-node {transform-box:fill-box;transform-origin:center;}
    @keyframes draw {from {stroke-dashoffset:440;opacity:.25;}to {stroke-dashoffset:0;opacity:1;}}
    @keyframes settle {from {opacity:0;transform:translateY(8px) scale(.96);}to {opacity:1;transform:translateY(0) scale(1);}}
    @media(prefers-reduced-motion:no-preference) {
      .vcc-map-route {animation:draw 1500ms 200ms cubic-bezier(.2,.75,.25,1) backwards;}
      .vcc-map-node {animation:settle 550ms var(--delay,100ms) cubic-bezier(.2,.75,.25,1) backwards;}
    }
    </style>'''
    svg = (f'<svg viewBox="0 0 420 275" xmlns="http://www.w3.org/2000/svg" width="420" height="275">'
           f'{svg_style}{lines}{routes}{"".join(nodes)}</svg>')
    uri = "data:image/svg+xml;base64," + b64encode(svg.encode("utf-8")).decode("ascii")
    return f'<img class="vcc-map" src="{uri}" width="420" height="275" alt=""><span class="vcc-map-caption">{caption}</span>'
