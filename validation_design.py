"""PNG navigation art and a compact shell around source-derived validation data."""
from base64 import b64encode
from functools import lru_cache
from html import escape
from pathlib import Path
from validation_excel_visuals import STYLE as REGRESSION_STYLE

ATLAS = Path(__file__).resolve().parent / "assets" / "validation" / "validation-atlas-v1.png"
POSITIONS = {"linearity": (0, 0), "accuracy": (50, 0), "precision": (100, 0),
             "robustness": (0, 100), "lod": (50, 100), "loq": (100, 100)}


def _t(lang, ko, en):
    return ko if lang == "ko" else en


@lru_cache(maxsize=1)
def _atlas_uri():
    blob = ATLAS.read_bytes()
    if not blob.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Validation artwork must be a PNG")
    return "data:image/png;base64," + b64encode(blob).decode("ascii")


def icon_html(kind, size=48):
    if kind not in POSITIONS:
        return ""
    size = max(16, min(128, int(size)))
    x, y = POSITIONS[kind]
    return (f'<span class="vpng-icon vpng-icon--{kind}" aria-hidden="true" '
            f'style="--vpng-size:{size}px;--vpng-x:{x}%;--vpng-y:{y}%"></span>')


def design_style():
    return REGRESSION_STYLE + '''<style>
.vpng-icon{display:inline-block;flex:0 0 auto;width:var(--vpng-size,48px);height:var(--vpng-size,48px);background-image:url("'''+_atlas_uri()+'''");background-size:300% 200%;background-position:var(--vpng-x,0%) var(--vpng-y,0%);background-repeat:no-repeat;vertical-align:middle}
.vcc-workspace-header{min-height:60px!important;padding:7px 15px!important;margin:0 0 9px!important;border-radius:13px!important}.vcc-workspace-header .vcc-brand{font-size:1.08rem!important}.vcc-workspace-header .vcc-nora__stage{width:50px!important}.vcc-workspace-header .vcc-nora__caption{display:none}.vcc-workspace-header .vcc-workspace-companion{max-width:65px!important}.st-key-vcc_workflow{margin-bottom:7px!important}.st-key-vcc_workflow [data-testid="stHorizontalBlock"]{display:flex!important;flex-wrap:nowrap!important;overflow-x:auto;gap:6px!important;padding-bottom:3px}.st-key-vcc_workflow [data-testid="stColumn"]{width:auto!important;min-width:100px!important;flex:1 0 100px!important}.st-key-vcc_workflow .stButton button{min-height:36px!important;padding:6px 9px!important;border-radius:9px!important}.st-key-vcc_workflow .stButton button p{font-size:.72rem!important;white-space:nowrap!important}
.vperf-summary small,.vperf-head small,.vperf-metric small,.vperf-legend,.vperf-foot{color:#5e776e!important}.vcd-file,.vcd-kicker,.vcd-count small{color:#637a71!important}
.vcd{color:#284d50;font-family:inherit}.vcd-head{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:5px 0 16px;margin:0 0 5px;border-bottom:1px solid #e5ede9}.vcd-head-main{display:flex;align-items:center;gap:11px;min-width:0}.vcd-kicker{font-size:.61rem;color:#789088;letter-spacing:.12em;line-height:1.4}.vcd h3{font-size:1.25rem!important;font-weight:650!important;line-height:1.35!important;margin:3px 0 0!important;color:#294f51}.vcd-file{display:block;font-size:.66rem;color:#83968e;max-width:600px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;margin-top:6px}.vcd-count{display:flex;align-items:baseline;gap:5px;white-space:nowrap}.vcd-count b{font-size:1.55rem;line-height:1.1;color:#367f75;font-weight:600}.vcd-count small{font-size:.66rem;color:#83978e}.vcd-route{display:flex;align-items:center;gap:9px;margin:17px 0 13px;color:#698a80;font-size:.69rem}.vcd-route-item{display:flex;align-items:center;gap:6px}.vcd-route i{height:1px;min-width:16px;max-width:65px;flex:1;background:#dce8e1;position:relative}.vcd-route i:after{content:"";position:absolute;top:-2px;left:0;width:5px;height:5px;border-radius:50%;background:#71a693}.vcd-intro{padding:15px 19px 12px;border:1px solid #e0eae5;background:linear-gradient(110deg,#f0f8f4,#f8f8fc);border-radius:17px;margin:7px 0 14px}.vcd-intro .vcd-head{border:0;margin:0;padding:0}.vcd-intro h3{font-size:1.05rem!important}.vcd-intro p{font-size:.73rem;color:#7d9188;margin:7px 0 0;line-height:1.6}.vcd-scope{font-size:.66rem;color:#83958e;margin-top:8px}.vcd-intro .vcd-route{margin-bottom:2px}.vcd[data-animate=true] .vcd-head-main{animation:vcd-enter .45s ease-out 1 both}
@keyframes vcd-enter{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:none}}
@keyframes vcd-connect{0%{left:0;opacity:0}25%{opacity:1}100%{left:100%;opacity:0}}
@media(prefers-reduced-motion:no-preference){.vcd[data-animate=true] .vcd-route i:after{animation:vcd-connect 1.15s ease-out 1 both;animation-delay:var(--delay,0ms)}}
.vcd[data-animate=false] *,.vperf[data-animate=false] .vpng-icon{animation:none!important;transition:none!important}
@media(prefers-reduced-motion:reduce){.vcd *,.vpng-icon{animation:none!important;transition:none!important}}
.vex-metrics{border:0!important;border-bottom:1px solid #e7eeeb!important;gap:0!important;padding:0 0 10px!important;margin:4px 0 9px!important}.vex-metric{border:0!important;border-radius:0!important;background:transparent!important;padding:3px 13px!important}.vex-metric:first-child{padding-left:0!important}.vex-metric+.vex-metric{border-left:1px solid #e7eeeb!important}.vex-metric b{font-size:1.12rem!important;font-weight:600!important}.vex-metric small{font-size:.66rem!important;color:#82968d!important}.vex-chart{border:0!important;border-radius:12px!important;padding:3px 2px 8px!important;margin:4px auto 5px!important;max-width:920px}.vex-chart img.vex-chart-asset{max-height:335px;object-fit:contain}.vex-source-flow{margin:7px 0!important}.vex-source-flow span{border:0!important;background:transparent!important;padding:3px 0!important}.vex-source-status{margin:4px 0!important}.vex-review .vex-intro{display:none}
@media(max-width:650px){.vcd-head{align-items:flex-start}.vcd h3{font-size:1.1rem!important}.vcd-file{max-width:220px}.vcd-count{display:block;text-align:right}.vcd-count b{font-size:1.3rem}.vcd-count small{display:block;font-size:.6rem}.vcd-intro{padding:13px}.vcd-route{gap:5px;font-size:.63rem}.vcd-route .vpng-icon{--vpng-size:30px!important}.vex-metric{padding:5px 9px!important}.vex-metric:nth-child(3){padding-left:0!important;border-left:0!important}.vex-chart img.vex-chart-asset{max-height:270px}}
</style>'''


def workbook_header_html(review, lang="ko", *, animate=True):
    filename = str(review.get("source", {}).get("filename", ""))
    sheets = len(review.get("sheets", []))
    total = len(review.get("source_sheets", [])) or sheets
    series = review.get("series_count", 0)
    return ('<section class="vcd" data-animate="'+str(bool(animate)).lower()+'"><header class="vcd-head">'
        '<div class="vcd-head-main">'+icon_html("linearity", 56)+'<div><span class="vcd-kicker">VALIDATION WORKSPACE</span>'
        '<h3>'+_t(lang,"시험 결과 한눈에","Validation at a glance")+'</h3><span class="vcd-file" title="'+escape(filename,quote=True)+'">'+escape(filename)+'</span></div></div>'
        '<div class="vcd-count"><b>'+str(sheets)+'<span style="font-size:.8rem;color:#6a8178;font-weight:400"> / '+str(total)+'</span></b><small>'+_t(lang,"시트 연결","worksheets connected")+'<br>'+str(series)+_t(lang," 회귀 세트"," regression sets")+'</small></div></header></section>')


def upload_intro_html(lang="ko", *, animate=True):
    steps = (("precision",_t(lang,"엑셀 원자료","Workbook")), ("accuracy",_t(lang,"시험별 그래프","Test graphics")), ("robustness",_t(lang,"근거 확인","Source evidence")))
    route = ''.join(('<i aria-hidden="true" style="--delay:'+str(i*180)+'ms"></i>' if i else '')+
        '<span class="vcd-route-item">'+icon_html(kind,36)+escape(label)+'</span>' for i,(kind,label) in enumerate(steps))
    return ('<section class="vcd vcd-intro" data-animate="'+str(bool(animate)).lower()+'"><div class="vcd-head"><div class="vcd-head-main">'+icon_html("linearity",60)+'<div>'
        '<span class="vcd-kicker">EXCEL VALIDATION</span><h3>'+_t(lang,"엑셀을 넣고, 그래프로 확인하세요","Add your workbook. Explore the results.")+'</h3>'
        '<p>'+_t(lang,"정확성 · 정밀성 · 완건성 · LOD · LOQ","Accuracy · Precision · Robustness · LOD · LOQ")+'</p></div></div></div>'
        '<div class="vcd-route" aria-label="'+_t(lang,"엑셀에서 근거까지","Workbook to source evidence")+'">'+route+'</div></section>')


__all__ = ["ATLAS", "POSITIONS", "design_style", "icon_html", "workbook_header_html", "upload_intro_html"]
