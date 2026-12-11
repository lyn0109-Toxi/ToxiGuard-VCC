"""The existing NORA companion, rendered locally with optional CSS motion.

Original transparent PNG poses and the six-frame greeting atlas are reused
unchanged from the user's NORA workspace. This module displays workflow state;
it does not infer data, assess a document or indicate regulatory approval.
"""
from base64 import b64encode
from functools import lru_cache
from html import escape
from pathlib import Path


_ASSETS = Path(__file__).resolve().parent / 'assets' / 'nora'
_STATES = {
    'idle': ('nora-idle.png', '검토 동반자', 'Review companion', '문서에서 데이터로', 'From documents to data'),
    'reading': ('nora-talk.png', '문서 탐색 중', 'Reading the document', '데이터와 근거를 연결하고 있어요', 'Connecting data with its sources'),
    'review': ('nora-point.png', '근거와 함께 검토', 'Review with evidence', '값과 출처를 함께 확인하세요', 'Inspect each value with its source'),
    'ready': ('nora-wave.png', '자료 탐색', 'Explore the data', '정리한 자료를 살펴보세요', 'Explore the organised source data'),
}


NORA_STYLE = """<style>
.vcc-nora{--nora-ink:#224c63;--nora-muted:#607d8c;--nora-blue:#72bbf1;--nora-mint:#8cdbc9;position:relative;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;min-width:0;isolation:isolate;}
.vcc-nora *{box-sizing:border-box;}
.vcc-nora__stage{position:relative;display:grid;place-items:center;width:min(100%,264px);aspect-ratio:1;flex:none;}
.vcc-nora__aura{position:absolute;inset:12%;border-radius:50%;background:radial-gradient(circle,#addffc66 0%,#ccefe72b 52%,transparent 73%);z-index:-1;}
.vcc-nora__orbit{position:absolute;inset:15% 5%;border:1px solid #88c9df75;border-radius:50%;transform:rotate(-23deg);z-index:-1;}
.vcc-nora__orbit:before{content:"";position:absolute;left:13%;top:14%;width:7px;height:7px;border-radius:50%;background:#7bb9e6;box-shadow:0 0 0 4px #a6d9f328;}
.vcc-nora__floor{position:absolute;width:53%;height:8%;bottom:7%;border-radius:50%;background:radial-gradient(ellipse,#1d648126,transparent 72%);z-index:-1;}
.vcc-nora__pose,.vcc-nora__greeting{display:block;width:100%;height:100%;object-fit:contain;transform-origin:50% 76%;filter:drop-shadow(0 7px 8px #235b7212);}
.vcc-nora__greeting{background-repeat:no-repeat;background-size:300% 200%;background-position:100% 100%;}
.vcc-nora__scan{position:absolute;inset:22% 18%;border-radius:30% 30% 40% 40%;overflow:hidden;pointer-events:none;opacity:0;}
.vcc-nora__scan:after{content:"";position:absolute;left:8%;right:8%;height:1px;background:linear-gradient(90deg,transparent,#9df4e3,transparent);box-shadow:0 0 9px #a4f2e8;}
.vcc-nora__caption{text-align:center;max-width:270px;min-width:0;}
.vcc-nora__caption small{display:block;font-size:.68rem;letter-spacing:.12em;font-weight:700;color:var(--nora-muted);line-height:1.5;}
.vcc-nora__caption p{font-size:.83rem;line-height:1.55;color:var(--nora-ink);margin:5px 0 0;overflow-wrap:anywhere;}
.vcc-nora__state{display:inline-flex;align-items:center;gap:6px;border:1px solid #cbdfe5;background:#f9fcfc;border-radius:99px;padding:4px 9px;font-size:.68rem;color:#4c7282;line-height:1.45;margin-top:7px;}
.vcc-nora__dot{width:5px;height:5px;border-radius:50%;background:#6caad0;flex:none;}
.vcc-nora[data-state=reading] .vcc-nora__dot{background:#57b3a2;}
.vcc-nora--compact{flex-direction:row;justify-content:flex-start;gap:10px;}
.vcc-nora--compact .vcc-nora__stage{width:76px;}
.vcc-nora--compact .vcc-nora__caption{text-align:left;max-width:240px;}
.vcc-nora--compact .vcc-nora__caption p{font-size:.76rem;margin-top:2px;}
.vcc-nora--compact .vcc-nora__caption small{font-size:.62rem;}
.vcc-nora--compact .vcc-nora__state{margin-top:5px;font-size:.62rem;padding:3px 7px;}
.vcc-nora--compact .vcc-nora__orbit{inset:17% 10%;}
.vcc-nora--compact .vcc-nora__orbit:before{width:4px;height:4px;box-shadow:none;}
.vcc-nora--status{padding:8px 12px;border:1px solid #dce9ec;border-radius:16px;background:linear-gradient(110deg,#f0f8fcaa,#f6fbf8bb);}
.vcc-nora--status .vcc-nora__stage{width:66px;}
@keyframes vcc-nora-float{0%,100%{transform:translateY(0) rotate(-.6deg)}50%{transform:translateY(-5px) rotate(.6deg)}}
@keyframes vcc-nora-nod{0%,100%{transform:rotate(-1deg)}50%{transform:rotate(1.5deg) translateY(-2px)}}
@keyframes vcc-nora-greeting{0%{background-position:0% 0%}16.6667%{background-position:50% 0%}33.3333%{background-position:100% 0%}50%{background-position:0% 100%}66.6667%{background-position:50% 100%}83.3333%,100%{background-position:100% 100%}}
@keyframes vcc-nora-orbit{0%,100%{transform:rotate(-23deg)}50%{transform:rotate(-8deg)}}
@keyframes vcc-nora-scan{0%,100%{transform:translateY(-5px);opacity:0}20%,80%{opacity:.8}90%{transform:translateY(130px);opacity:0}}
@keyframes vcc-nora-dot{0%,100%{opacity:.55}50%{opacity:1}}
@media(prefers-reduced-motion:no-preference){
 .vcc-nora:not(.vcc-nora--still) .vcc-nora__pose{animation:vcc-nora-float 6.2s ease-in-out 2 both;}
 .vcc-nora:not(.vcc-nora--still) .vcc-nora__greeting{animation:vcc-nora-float 6.2s ease-in-out 2 both,vcc-nora-greeting 1.65s steps(1,end) .4s 2 both;}
 .vcc-nora:not(.vcc-nora--still) .vcc-nora__orbit{animation:vcc-nora-orbit 8s ease-in-out 2 both;}
 .vcc-nora[data-state=reading]:not(.vcc-nora--still) .vcc-nora__pose{animation:vcc-nora-nod 2.8s ease-in-out 3 both;}
 .vcc-nora[data-state=reading]:not(.vcc-nora--still) .vcc-nora__scan{opacity:1;}
 .vcc-nora[data-state=reading]:not(.vcc-nora--still) .vcc-nora__scan:after{animation:vcc-nora-scan 2.6s ease-in-out 3 both;}
 .vcc-nora[data-state=reading]:not(.vcc-nora--still) .vcc-nora__dot{animation:vcc-nora-dot 1.8s ease-in-out 4 both;}
}
@media(max-width:650px){.vcc-nora__stage{width:min(100%,212px)}.vcc-nora--compact .vcc-nora__stage{width:64px}.vcc-nora--status .vcc-nora__stage{width:56px}.vcc-nora--compact{gap:7px}.vcc-nora__caption p{font-size:.78rem}.vcc-nora--status{padding:7px 10px}}
@media(prefers-reduced-motion:reduce){.vcc-nora *,.vcc-nora *:before,.vcc-nora *:after{animation:none!important;transition:none!important;}.vcc-nora__scan{display:none;}}
.vcc-nora--still *,.vcc-nora--still *:before,.vcc-nora--still *:after{animation:none!important;transition:none!important;}
.vcc-nora--still .vcc-nora__scan{display:none;}
</style>"""


@lru_cache(maxsize=5)
def _asset_uri(name):
    """Only packaged static assets are cached, never document/session content."""
    if name not in {state[0] for state in _STATES.values()} | {'nora-greeting-atlas-v1.png'}:
        raise ValueError('Unknown NORA asset')
    return 'data:image/png;base64,' + b64encode((_ASSETS / name).read_bytes()).decode('ascii')


def nora_companion_html(lang='ko', state='idle', compact=False, caption=None, *, animate=True):
    """Return local, escaped HTML; ``ready`` describes navigation, not approval."""
    state = state if state in _STATES else 'idle'
    pose, ko, en, copy_ko, copy_en = _STATES[state]
    label = ko if lang == 'ko' else en
    text = (copy_ko if lang == 'ko' else copy_en) if caption is None else str(caption)
    classes = 'vcc-nora' + (' vcc-nora--compact' if compact else '') + ('' if animate else ' vcc-nora--still')
    if state == 'idle' and not compact and animate:
        graphic = '<span class="vcc-nora__greeting" role="img" aria-label="NORA" style="background-image:url('+_asset_uri('nora-greeting-atlas-v1.png')+')"></span>'
    else:
        graphic = '<img class="vcc-nora__pose" src="'+_asset_uri(pose)+'" alt="NORA" width="264" height="264" draggable="false"/>'
    return (NORA_STYLE+'<aside class="'+classes+'" data-state="'+state+'" aria-label="NORA · '+escape(label,quote=True)+'">'
            '<div class="vcc-nora__stage"><span class="vcc-nora__aura" aria-hidden="true"></span>'
            '<span class="vcc-nora__orbit" aria-hidden="true"></span><span class="vcc-nora__floor" aria-hidden="true"></span>'
            +graphic+'<span class="vcc-nora__scan" aria-hidden="true"></span></div>'
            '<div class="vcc-nora__caption"><small>NORA / VCC</small><p>'+escape(text,quote=True)+'</p>'
            '<span class="vcc-nora__state"><span class="vcc-nora__dot" aria-hidden="true"></span>'+escape(label)+'</span></div></aside>')


def nora_status_html(lang='ko', state='idle', caption=None, *, animate=True):
    """Small companion panel suitable for a sidebar or processing placeholder."""
    html = nora_companion_html(lang, state, compact=True, caption=caption, animate=animate)
    return html.replace('class="vcc-nora vcc-nora--compact', 'class="vcc-nora vcc-nora--status vcc-nora--compact', 1)
