"""Shared visual language and finite, reduced-motion-aware presentation effects."""
from base64 import b64encode
from html import escape


def line_icon(path, *, color='#168a7b', viewbox='0 0 24 24', class_name=''):
    """Data images keep vector icons visible through Streamlit sanitisation."""
    svg=('<svg xmlns="http://www.w3.org/2000/svg" viewBox="'+escape(viewbox,quote=True)+'">'
         '<path d="'+escape(path,quote=True)+'" fill="none" stroke="'+escape(color,quote=True)+'" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>')
    return '<img class="'+escape(class_name,quote=True)+'" src="data:image/svg+xml;base64,'+b64encode(svg.encode()).decode()+'" alt=""/>'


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
.vcc-sidebar-brand .vcc-brand-fullname {display:block; margin-top:3px; font-size:.72rem; font-weight:500; line-height:1.5; color:#456d62; letter-spacing:0; white-space:normal;}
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
.vcc-hero {display:grid; grid-template-columns:1.05fr 1fr; align-items:center; gap:22px; position:relative; overflow:hidden; padding:clamp(24px,3vw,34px); border:1px solid #254d5d; border-radius:18px; background:#153e4b;}
.vcc-hero-eyebrow {display:flex; align-items:center; gap:9px; color:#b9e0da; font-size:.72rem; font-weight:550; letter-spacing:.1em; margin-bottom:16px;}
.vcc-hero-eyebrow::before {content:""; width:22px; height:2px; background:#6ee0c2;}
.vcc-hero h1 {font-size:clamp(1.8rem,3vw,2.7rem); color:#fff; font-weight:650; letter-spacing:-.05em; line-height:1.3; margin:0 0 16px; padding:0; white-space:pre-line; word-break:keep-all;}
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
.st-key-vcc_landing_actions {margin:18px 0 0;}
.st-key-vcc_landing_actions [data-testid="stHorizontalBlock"] {display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:14px; align-items:stretch;}
.st-key-vcc_landing_actions [data-testid="stColumn"] {width:100%!important; min-width:0!important;}
.st-key-vcc_landing_actions .stButton button {width:100%; min-height:74px; display:flex; justify-content:center; gap:10px; padding:16px 12px; border:1px solid #d6e3e7; border-radius:12px; color:#244957; background:#fff; text-align:center;}
.st-key-vcc_landing_actions .stButton button[data-testid="stBaseButton-primary"] {color:#fff; border-color:#11796f; background:#11796f;}
.st-key-vcc_landing_actions .stButton button[data-testid="stBaseButton-primary"] [data-testid="stIconMaterial"] {color:#fff;}
.st-key-vcc_landing_actions [data-testid="stCaptionContainer"] p {font-size:.77rem;color:#526d76;text-align:center;line-height:1.6;}
.st-key-vcc_landing_actions .stButton button [data-testid="stIconMaterial"] {font-size:26px; color:#27867d;}
.st-key-vcc_landing_actions .stButton button p {color:inherit; font-size:.87rem; font-weight:650; line-height:1.45; white-space:normal; word-break:keep-all; margin:0;}
.st-key-vcc_landing_actions .stButton button:hover {border-color:#137b71;}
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
 .st-key-vcc_landing_actions .stButton button:hover {transform:translateY(-2px);}
 .vcc-example > div {animation:vcc-reveal 550ms 200ms var(--vcc-ease) backwards;}
 .vcc-example > div:nth-child(2) {animation-delay:280ms;}
 .vcc-example > div:nth-child(3) {animation-delay:360ms;}
}
@media(max-width:850px) {
 .vcc-hero {grid-template-columns:1.12fr 1fr; gap:10px; padding:30px;}
 .vcc-hero h1 {font-size:2rem;}
 .vcc-hero p {font-size:.86rem;}
 .st-key-vcc_landing_actions [data-testid="stHorizontalBlock"] {grid-template-columns:repeat(3,minmax(0,1fr));}
}
@media(max-width:600px) {
 .st-key-vcc_landing_actions [data-testid="stHorizontalBlock"] {grid-template-columns:1fr;gap:8px;}
 .st-key-vcc_landing_actions .stButton button {min-height:58px;}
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
    from nora_character import nora_companion_html
    companion = nora_companion_html(lang=lang, state='review', compact=True, caption=note)
    return ('<header class="vcc-workspace-header"><div class="vcc-brand">'
            '<span class="vcc-brand-mark" aria-hidden="true"></span><div class="vcc-brand-copy">'
            '<h1>ToxiGuard VCC</h1><small>Validation &amp; CMC Review</small></div></div>'
            f'<div class="vcc-workspace-companion">{companion}</div></header>')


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


VISUAL_REFRESH_STYLE = """<style>
:root{--vcc-ink:#173d46;--vcc-muted:#58717a;--vcc-accent:#168a7b;--vcc-line:#dce9e4;--vcc-canvas:#f7faf8;--vcc-violet:#8878b6;--vcc-amber:#c9924e}
[data-testid="stAppViewContainer"]{background:radial-gradient(ellipse at 12% 0%,#eaf5ef 0,transparent 48%),var(--vcc-canvas);color:var(--vcc-ink)}
[data-testid="stHeader"]{background:rgba(247,250,248,.94);backdrop-filter:blur(14px)}
[data-testid="stSidebar"]{background:#f0f6f2;border-right:1px solid #dce8e1}
.block-container{max-width:1420px;padding:3.1rem 2.6rem 3rem}
h1,h2,h3,h4{color:var(--vcc-ink);font-weight:650;letter-spacing:-.04em}
[data-testid="stCaptionContainer"] p{line-height:1.65;color:#5e747c}
[data-testid="stMetric"]{background:linear-gradient(145deg,#fff,#f8fcf9);border:1px solid #dce9e3;border-radius:18px;padding:18px 21px;box-shadow:0 7px 24px #173d4605}
[data-testid="stMetricValue"]{font-size:2rem;letter-spacing:-.045em;line-height:1.2;font-weight:650}
[data-testid="stExpander"]{border-radius:15px;border-color:#dce8e2;background:#ffffffb8;box-shadow:0 2px 10px #173d4603}
[data-testid="stExpander"] summary{font-size:.84rem;min-height:49px;color:#46656d}
[data-testid="stForm"]{border-radius:17px;border-color:#dce9e4;background:#fff}
[data-testid="stTabs"] [role="tablist"]{border-bottom:0;gap:7px;padding:5px;background:#edf4ef;border:1px solid #dfeae4;border-radius:14px;margin-bottom:10px}
[data-testid="stTabs"] [role="tab"]{border-radius:10px;font-size:.82rem;min-height:40px;padding:9px 13px}
[data-testid="stTabs"] [role="tab"][aria-selected="true"]{background:#fff;color:#176c60;box-shadow:0 2px 8px #183d4610}
[data-testid="stTabs"] [data-baseweb="tab-highlight"]{display:none}
[data-testid="stDataFrame"]{border-radius:15px;border-color:#dce8e3;box-shadow:0 3px 14px #173d4603}
.stButton button,.stDownloadButton button,[data-testid="stFormSubmitButton"] button{border-radius:12px;border-color:#d5e4dc;font-weight:550}
.stButton button[data-testid="stBaseButton-primary"],[data-testid="stFormSubmitButton"] button[data-testid="stBaseButton-primaryFormSubmit"]{background:#187b6d;border-color:#187b6d;color:#fff;box-shadow:0 4px 12px #187b6d18}
.stButton button:not(:disabled):hover,.stDownloadButton button:not(:disabled):hover{border-color:#75b5a3;background-color:#eef8f2;color:#175b50}
.stButton button[data-testid="stBaseButton-primary"]:hover{background:#126c60;color:#fff}
.vcc-brand-mark{background:linear-gradient(140deg,#1c6864,#2c9d85);box-shadow:0 5px 12px #123b4214}
.vcc-workspace-header{border-bottom:0;background:#ffffffb8;border:1px solid #dfebe4;border-radius:18px;padding:12px 20px;margin:3px 0 20px;min-height:83px;box-shadow:0 6px 22px #173d4604}
.vcc-workspace-header .vcc-brand{font-size:1.22rem}.vcc-workspace-companion{max-width:290px;min-width:0}.vcc-workspace-companion .nora-companion{margin:0}
.vcc-sidebar-brand{display:flex;align-items:center;gap:10px;color:#173d46;font-size:1.05rem;font-weight:750;letter-spacing:-.035em;padding:6px 0 15px}.vcc-sidebar-brand small{display:block;font-size:.64rem;font-weight:500;color:#66847f;letter-spacing:.13em;margin-top:3px}
.vcc-hero{grid-template-columns:1.1fr 1fr;border:1px solid #d4e5da;border-radius:26px;padding:30px 36px;background:radial-gradient(ellipse at 95% 15%,#d8f1e6,transparent 54%),linear-gradient(120deg,#fff,#f2f8f3);box-shadow:0 12px 36px #174c3a06;min-height:330px;gap:30px}
.vcc-hero h1{font-size:clamp(2rem,3.1vw,3.1rem);line-height:1.2;color:#173d46;letter-spacing:-.055em;max-width:15ch;margin:0 0 16px}
.vcc-hero p{color:#5a7479;font-size:.92rem;line-height:1.75;max-width:38ch}
.vcc-hero-eyebrow{color:#438476;font-size:.65rem;letter-spacing:.13em;font-weight:650;margin-bottom:18px}
.vcc-hero-eyebrow::before{background:#68b99e;width:20px}
.vcc-hero-visual{min-height:260px;position:relative;display:flex;align-items:center;justify-content:center;width:100%}
.vcc-nora-scene{position:relative;width:100%;max-width:420px;min-height:270px;display:grid;place-items:center;isolation:isolate}
.vcc-nora-scene::before{content:"";position:absolute;z-index:-1;width:235px;height:235px;border:1px dashed #a7d5c3;border-radius:50%;background:radial-gradient(circle,#f6fcf9 45%,#e2f3eb 46%,transparent 72%)}
.vcc-nora-scene .nora-companion{position:relative;z-index:1}
.vcc-nora-scene .vcc-nora{position:relative;z-index:1}.vcc-nora-scene .vcc-nora .vcc-nora__stage{width:250px}.vcc-nora-scene .vcc-nora__caption{display:none}
.vcc-workspace-companion .vcc-nora--compact .vcc-nora__stage{width:56px}.vcc-workspace-companion .vcc-nora__state{display:none}.vcc-workspace-companion .vcc-nora__caption p{max-width:170px;font-size:.72rem}
.vcc-scene-chip{position:absolute;z-index:2;display:flex;align-items:center;gap:8px;padding:10px 13px;border:1px solid #d9e8de;border-radius:13px;background:#fffffff2;box-shadow:0 7px 18px #17453608;color:#426b70;font-size:.72rem;font-weight:600;white-space:nowrap}
.vcc-scene-chip svg{width:22px;height:22px;fill:none;stroke:#308c78;stroke-width:1.5;stroke-linecap:round;stroke-linejoin:round}
.vcc-scene-chip img{width:22px;height:22px;flex:none}
.vcc-scene-chip.chip-source{left:0;top:32px}.vcc-scene-chip.chip-compare{right:0;top:103px}.vcc-scene-chip.chip-evidence{left:17px;bottom:21px}
.vcc-scene-chip.chip-compare svg{stroke:#8878b6}.vcc-scene-chip.chip-evidence svg{stroke:#ba8a4c}
.st-key-vcc_landing_actions{margin:18px 0 4px}
.st-key-vcc_landing_actions .stButton button{min-height:78px;border-radius:16px;padding:16px 18px;justify-content:flex-start;box-shadow:0 5px 18px #173d4603}
.st-key-vcc_landing_actions .stButton button [data-testid="stIconMaterial"]{font-size:30px}
.st-key-vcc_landing_actions .stButton button[data-testid="stBaseButton-primary"]{background:linear-gradient(125deg,#1b7a6d,#248c76);border-color:#1b7a6d;box-shadow:0 6px 18px #1b7a6d16;color:#fff}
.st-key-vcc_landing_actions [data-testid="stCaptionContainer"] p{text-align:left;padding:0 4px;font-size:.74rem}
.vcc-flow{margin:12px 0!important;gap:12px;--vcc-flow-gap:12px}
.vcc-flow li{border:1px solid #dfeae3;border-radius:999px;background:#ffffff90;font-size:.75rem;padding:8px 10px}
.vcc-flow li::after{display:none}.vcc-flow-number{background:#e6f3eb;border:0;color:#348270;width:24px;height:24px}
.vcc-session-board{padding:21px 24px 17px;border:1px solid #dce8e2;border-radius:20px;background:#fff;margin:20px 0}
.vcc-session-heading{display:flex;align-items:center;justify-content:space-between;gap:15px;margin-bottom:18px}.vcc-session-heading h3{font-size:.96rem;margin:0;padding:0;line-height:1.5}.vcc-session-product{font-size:.74rem;padding:5px 10px;color:#307b68;background:#eaf5ef;border-radius:999px;overflow-wrap:anywhere;max-width:50%}
.vcc-session-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}.vcc-session-tile{display:flex;align-items:center;gap:15px;border-radius:13px;background:#f5faf6;padding:17px;min-width:0}
.vcc-session-tile:nth-child(2){background:#f1f7fc}.vcc-session-tile:nth-child(3){background:#f5f2fa}.vcc-session-tile:nth-child(4){background:#fcf7ef}
.vcc-session-icon{width:36px;height:36px;flex:none;color:#418b76}.vcc-session-tile:nth-child(2) .vcc-session-icon{color:#6d9dbb}.vcc-session-tile:nth-child(3) .vcc-session-icon{color:#9281b2}.vcc-session-tile:nth-child(4) .vcc-session-icon{color:#ba965e}
.vcc-session-icon svg{width:100%;height:100%;fill:none;stroke:currentColor;stroke-width:1.5;stroke-linecap:round;stroke-linejoin:round}
.vcc-session-icon img{width:100%;height:100%;display:block}
.vcc-session-tile strong{display:block;color:#214b52;font-size:1.85rem;font-weight:650;line-height:1.1;letter-spacing:-.045em;font-variant-numeric:tabular-nums}.vcc-session-tile small{display:block;color:#68817f;font-size:.68rem;margin-top:7px}
.vcc-session-note{font-size:.68rem;color:#68817f;margin:14px 0 0!important;line-height:1.6}
@keyframes vcc-chip-in{from{opacity:0;transform:translateY(8px) scale(.96)}to{opacity:1;transform:translateY(0) scale(1)}}
@media(prefers-reduced-motion:no-preference){.vcc-scene-chip{animation:vcc-chip-in .65s .2s var(--vcc-ease) both}.vcc-scene-chip:nth-of-type(2){animation-delay:.4s}.vcc-scene-chip:nth-of-type(3){animation-delay:.6s}.vcc-session-tile{animation:vcc-reveal .45s var(--tile-delay,0ms) var(--vcc-ease) both}}
@media(max-width:900px){.block-container{padding:3rem 1.3rem 2rem}.vcc-hero{padding:28px;gap:16px}.vcc-hero h1{font-size:2.25rem}.vcc-scene-chip{font-size:.66rem;padding:8px 10px}.vcc-session-tile{gap:10px;padding:14px}.vcc-session-icon{width:30px;height:30px}.vcc-workspace-companion{max-width:210px}}
@media(max-width:600px){.block-container{padding:3rem 1rem 2rem}.vcc-hero{grid-template-columns:1fr;padding:25px 24px 15px;gap:5px;border-radius:22px}.vcc-hero h1{font-size:2.2rem;max-width:none}.vcc-hero p{font-size:.84rem}.vcc-hero-visual{display:flex!important;min-height:225px;max-width:360px}.vcc-nora-scene{min-height:225px;max-width:320px}.vcc-nora-scene::before{width:195px;height:195px}.vcc-scene-chip.chip-source{top:18px}.vcc-scene-chip.chip-evidence{bottom:12px}.vcc-scene-chip.chip-compare{top:95px}.vcc-session-board{padding:18px}.vcc-session-grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:9px}.vcc-session-tile strong{font-size:1.65rem}.vcc-session-heading{align-items:flex-start}.vcc-workspace-header{padding:11px 14px;gap:12px}.vcc-workspace-header .vcc-brand{font-size:1rem}.vcc-workspace-companion{max-width:90px}.vcc-workspace-companion figcaption{display:none}.vcc-brand-copy small{font-size:.6rem}.st-key-vcc_landing_actions .stButton button{min-height:58px}.vcc-flow li{font-size:.66rem;gap:5px;padding:7px 4px}.vcc-flow-number{width:20px;height:20px;font-size:.6rem}}
@media(max-width:600px){.vcc-nora-scene .vcc-nora .vcc-nora__stage{width:210px}.vcc-workspace-companion .vcc-nora__caption{display:none}.vcc-workspace-companion{min-width:56px}}
@media(prefers-reduced-motion:reduce){.vcc-scene-chip,.vcc-session-tile{animation:none!important;transition:none!important}}
</style>"""

SHELL_STYLE += VISUAL_REFRESH_STYLE
LANDING_STYLE += VISUAL_REFRESH_STYLE

# The landing illustration remains visible at narrow widths and uses the same
# local NORA poses as the other workspaces. No project data enters this layer.
from vcc_landing_visuals import SCENE_STYLE
LANDING_STYLE += SCENE_STYLE + '''<style>
.vcc-hero{grid-template-columns:minmax(0,.9fr) minmax(0,1.15fr);min-height:348px;gap:24px;padding:28px 32px;background:radial-gradient(ellipse at 94% 20%,#e2f1e3 0,transparent 60%),linear-gradient(115deg,#fffdf8,#f2f8ee);border-color:#d8e5d2}
.vcc-hero h1{max-width:14ch;font-size:clamp(1.9rem,2.7vw,2.8rem);line-height:1.2}
.vcc-hero p{max-width:34ch;font-size:.88rem;line-height:1.8}
.vcc-hero-visual{min-height:280px}
@media(max-width:1000px){.vcc-hero{grid-template-columns:minmax(0,.88fr) minmax(0,1.12fr);padding:24px;gap:12px}.vcc-hero h1{font-size:2.15rem}.vcc-hero p{font-size:.82rem}.vcc-hero-visual{min-height:240px}}
@media(max-width:760px){.block-container{padding-top:4.5rem}.vcc-hero{grid-template-columns:1fr;padding:25px 24px 13px;gap:12px}.vcc-hero h1{max-width:18ch;font-size:2rem}.vcc-hero p{max-width:46ch}.vcc-hero-visual{display:flex!important;max-width:500px;min-height:0;margin:auto}}
@media(max-width:480px){.vcc-hero{padding:23px 20px 13px;border-radius:20px}.vcc-hero h1{font-size:1.85rem;max-width:17ch}.vcc-hero-visual{display:flex!important}.vcc-hero-eyebrow{font-size:.58rem;letter-spacing:.08em}}
</style>'''


def motion_style(enabled=True):
    if enabled:
        return '<style>:root{--vcc-motion-enabled:1}</style>'
    # Includes SVG animation inside data images via the NORA static variant;
    # this rule also stops scoped HTML/SVG motions throughout the workbench.
    return '<style>[data-testid="stAppViewContainer"] *,[data-testid="stAppViewContainer"] *::before,[data-testid="stAppViewContainer"] *::after{animation:none!important;transition:none!important;scroll-behavior:auto!important}</style>'
