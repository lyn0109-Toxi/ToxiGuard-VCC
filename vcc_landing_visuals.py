"""Local NORA and an illustrative source-to-evidence scene for the start page.

The scene shows workflow structure. Its unnumbered marks do not represent
uploaded documents, measured values, review completion or approval status.
"""
from base64 import b64encode
from html import escape

BUILD = 'landing-evidence-scene-2026-12-14.1'

SCENE_STYLE = '''<style>
.vcc-start-scene{position:relative;isolation:isolate;width:100%;max-width:540px;margin:0;min-width:0;color:#23584f}
.vcc-start-art{display:block;width:100%;height:auto;aspect-ratio:540/358;overflow:visible}.vcc-start-art--mobile{display:none}
.vcc-start-nora{position:absolute;left:12%;top:47%;width:32%;max-width:168px;z-index:2;pointer-events:none}
.vcc-start-nora .vcc-nora .vcc-nora__stage{width:100%;max-width:none}
.vcc-start-nora .vcc-nora__caption{display:none}.vcc-start-nora .vcc-nora__orbit{opacity:.45}
.vcc-start-nora .vcc-nora__aura{background:radial-gradient(circle,#c0e9ef75 0%,#e1f3e62b 55%,transparent 73%)}
.vcc-start-caption{position:absolute;right:4%;bottom:0;font-size:10px;line-height:1.5;letter-spacing:.035em;color:#64897a;text-align:right;max-width:62%}
.vcc-start-scene[data-animate=false] *,.vcc-start-scene[data-animate=false] *::before,.vcc-start-scene[data-animate=false] *::after{animation:none!important;transition:none!important}
@media(max-width:900px){.vcc-start-scene{max-width:500px}.vcc-start-caption{font-size:9px}}
@media(max-width:600px){.vcc-start-scene{max-width:440px}.vcc-start-art--desktop{display:none}.vcc-start-art--mobile{display:block;aspect-ratio:360/300}.vcc-start-nora{width:34%;left:0;top:48%;max-width:142px}.vcc-start-caption{font-size:9px;bottom:0;right:3%}}
@media(prefers-reduced-motion:reduce){.vcc-start-scene *,.vcc-start-scene *::before,.vcc-start-scene *::after{animation:none!important;transition:none!important}}
@media print{.vcc-start-scene *{animation:none!important}}
</style>'''


def _svg(lang='ko', *, animate=True, replay_token=0, compact=False):
    ko=lang=='ko'
    labels={
        'source':'문서' if ko else 'DOCUMENT',
        'compare':'원료 · 완제 비교' if ko else 'API / PRODUCT',
        'api':'원료' if ko else 'API',
        'dp':'완제' if ko else 'DP',
        'assay':'함량' if ko else 'Assay',
        'dissolution':'용출' if ko else 'Dissolution',
        'impurity':'불순물' if ko else 'Impurities',
        'evidence':'근거 위치' if ko else 'SOURCE LOCATION',
        'trace':'문서 · 섹션 · 페이지' if ko else 'Document · section · page',
    }
    e=lambda value:escape(str(value),quote=True)
    motion='true' if animate else 'false'
    # A self-contained SVG image retains the drawing under Streamlit's HTML
    # sanitiser. The image is regenerated with replay_token, so an explicit
    # replay restarts the finite sequence without manipulating review data.
    style='''<style>
text{font-family:system-ui,-apple-system,"Apple SD Gothic Neo",sans-serif;fill:#426b60;font-weight:500}
.scene-heading{font-size:16px;font-weight:650;letter-spacing:-.35px}.scene-kicker{font-size:10px;letter-spacing:1.25px;fill:#6e9281}
.scene-label{font-size:12px;fill:#5a796e}.scene-tiny{font-size:10px;fill:#7b958b}
.scene-route-base{fill:none;stroke:#d2e5d8;stroke-width:2}.scene-route{fill:none;stroke:#75b79c;stroke-width:2;stroke-linecap:round;stroke-dasharray:420;stroke-dashoffset:0}
.scene-node{transform-box:fill-box;transform-origin:center}.scene-row{transform-box:fill-box;transform-origin:center left}
@keyframes vcc-scene-in{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
@keyframes vcc-scene-route{from{stroke-dashoffset:420;opacity:.2}to{stroke-dashoffset:0;opacity:1}}
@keyframes vcc-scene-mark{from{opacity:.1;transform:scaleX(.3)}to{opacity:1;transform:scaleX(1)}}
@media(prefers-reduced-motion:no-preference){
svg[data-animate=true] .scene-document{animation:vcc-scene-in 500ms 80ms cubic-bezier(.2,.75,.25,1) backwards}
svg[data-animate=true] .scene-board{animation:vcc-scene-in 600ms 330ms cubic-bezier(.2,.75,.25,1) backwards}
svg[data-animate=true] .scene-route{animation:vcc-scene-route 1500ms 160ms ease-out backwards}
svg[data-animate=true] .scene-row{animation:vcc-scene-mark 550ms var(--delay,700ms) ease-out backwards}
svg[data-animate=true] .scene-evidence{animation:vcc-scene-in 600ms 1150ms cubic-bezier(.2,.75,.25,1) backwards}
}
svg[data-animate=false] *{animation:none!important;transition:none!important}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
</style>'''
    background='''<defs><linearGradient id="scene-mint" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#e5f4e9"/><stop offset="1" stop-color="#f1f7ef"/></linearGradient>
<linearGradient id="scene-paper" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#fff"/><stop offset="1" stop-color="#fbfdf9"/></linearGradient></defs>
<ellipse cx="286" cy="184" rx="231" ry="151" fill="url(#scene-mint)" opacity=".75"/>
<circle cx="281" cy="174" r="142" fill="none" stroke="#d4e8d7" stroke-width="1" stroke-dasharray="2 7"/>
<circle cx="510" cy="77" r="4" fill="#d3e5d5"/><circle cx="39" cy="281" r="3" fill="#c1dccb"/>
<path d="M500 267h9m-4.5-4.5v9M100 28h9m-4.5-4.5v9" stroke="#c5dccb" stroke-width="1.4" stroke-linecap="round"/>
'''
    document=f'''<g class="scene-node scene-document">
<rect x="44" y="61" width="133" height="166" rx="17" fill="#e8f1e8" stroke="#d1e1d2" transform="rotate(-9 110 144)"/>
<rect x="39" y="55" width="133" height="166" rx="17" fill="#f1f6ee" stroke="#d5e4d3" transform="rotate(-4 106 138)"/>
<rect x="33" y="48" width="133" height="166" rx="17" fill="url(#scene-paper)" stroke="#c9dfcd"/>
<rect x="49" y="65" width="34" height="25" rx="7" fill="#e5f2e7"/>
<path d="M59 70h10l5 5v11H59zM69 70v6h5" stroke="#5c9d7f" fill="none" stroke-width="1.25" stroke-linejoin="round"/>
<text x="94" y="81" class="scene-label">{e(labels['source'])}</text>
<text x="49" y="116" class="scene-heading">CTD · CTA</text><text x="49" y="134" class="scene-tiny">IB · PDF · DOCX</text>
<path d="M49 154h80M49 166h91M49 178h64" stroke="#d7e4d7" stroke-width="5" stroke-linecap="round"/>
<circle cx="53" cy="198" r="3" fill="#8ab9a0"/><path d="M63 198h54" stroke="#e1ebe0" stroke-width="4" stroke-linecap="round"/>
</g>'''
    routes=''.join(f'<path class="scene-route-base" d="{p}"/><path class="scene-route" d="{p}"/>' for p in ('M166 128H204Q216 128 216 113V105H234','M355 250V267Q355 284 374 284H390'))
    board=f'''<g class="scene-node scene-board">
<rect x="232" y="40" width="280" height="210" rx="21" fill="#d4e5d766" transform="translate(0 7)"/>
<rect x="232" y="35" width="280" height="210" rx="21" fill="#fff" stroke="#c6dece"/>
<path d="M249 55h12m-12 6h7" stroke="#69a688" stroke-width="2" stroke-linecap="round"/>
<text x="272" y="61" class="scene-heading">{e(labels['compare'])}</text>
<rect x="337" y="80" width="70" height="24" rx="7" fill="#e9f4ec"/><rect x="416" y="80" width="70" height="24" rx="7" fill="#eef0f7"/>
<text x="372" y="96" text-anchor="middle" class="scene-label">{e(labels['api'])}</text><text x="451" y="96" text-anchor="middle" class="scene-label">{e(labels['dp'])}</text>
'''
    for i,(name,delay) in enumerate((('assay',620),('dissolution',780),('impurity',940))):
        y=129+i*41
        board+=f'''<g class="scene-row" style="--delay:{delay}ms"><text x="250" y="{y+1}" class="scene-label">{e(labels[name])}</text>
<path d="M340 {y-4}h64M419 {y-4}h64" stroke="#eef3ec" stroke-width="10" stroke-linecap="round"/>
<path d="M340 {y-4}h{36+i*4}" stroke="#a8d1b8" stroke-width="6" stroke-linecap="round"/>
<path d="M419 {y-4}h{41-i*4}" stroke="#bdc7df" stroke-width="6" stroke-linecap="round"/>
<circle cx="{376+i*4}" cy="{y-4}" r="4" fill="#609b7a" stroke="#fff" stroke-width="1.4"/>
<circle cx="{460-i*4}" cy="{y-4}" r="4" fill="#8c99bc" stroke="#fff" stroke-width="1.4"/>
<path d="M249 {y+18}h239" stroke="#eef3ec"/></g>'''
    board+='</g>'
    evidence=f'''<g class="scene-node scene-evidence">
<rect x="281" y="279" width="233" height="58" rx="16" fill="#fffdf7" stroke="#dfddc9"/>
<rect x="296" y="294" width="28" height="28" rx="8" fill="#f2eddd"/>
<path d="M304 302h10v12h-10zM307 306h4M307 310h4" fill="none" stroke="#a9935e" stroke-width="1.4" stroke-linecap="round"/>
<text x="336" y="303" class="scene-label">{e(labels['evidence'])}</text><text x="336" y="320" class="scene-tiny">{e(labels['trace'])}</text>
<path d="M490 300v16m-4-12 4-4 4 4m-8 8 4 4 4-4" fill="none" stroke="#b4b393" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round"/>
</g>'''
    width,height=540,358
    if compact:
        width,height=360,300
        background='<ellipse cx="200" cy="138" rx="159" ry="124" fill="#e6f2e7" opacity=".65"/><circle cx="334" cy="202" r="3" fill="#c8dfcd"/>'
        document=f'''<g class="scene-node scene-document"><rect x="13" y="40" width="89" height="132" rx="13" fill="#e8f1e8" stroke="#d2e1d2" transform="rotate(-5 58 106)"/><rect x="10" y="35" width="89" height="132" rx="13" fill="#fff" stroke="#c8dfcc"/>
<path d="M23 53h12l5 5v14H23zM35 53v6h5" fill="none" stroke="#6eaa8a" stroke-width="1.3"/>
<text x="22" y="93" class="scene-heading">CTD</text><text x="22" y="109" class="scene-label">CTA · IB</text>
<path d="M24 127h52M24 139h40M24 151h49" stroke="#d8e5d7" stroke-width="4" stroke-linecap="round"/></g>'''
        routes=''.join(f'<path class="scene-route-base" d="{p}"/><path class="scene-route" d="{p}"/>' for p in ('M99 97H127','M236 204V222'))
        board=f'''<g class="scene-node scene-board"><rect x="126" y="21" width="223" height="185" rx="17" fill="#d7e6d766" transform="translate(0 5)"/><rect x="126" y="17" width="223" height="185" rx="17" fill="#fff" stroke="#c9dfce"/>
<text x="142" y="42" class="scene-heading">{e(labels['compare'])}</text>
<rect x="212" y="55" width="56" height="21" rx="6" fill="#e8f4eb"/><rect x="279" y="55" width="54" height="21" rx="6" fill="#eef0f7"/>
<text x="240" y="70" text-anchor="middle" class="scene-label">{e(labels['api'])}</text><text x="306" y="70" text-anchor="middle" class="scene-label">{e(labels['dp'])}</text>'''
        for i,(name,delay) in enumerate((('assay',620),('dissolution',780),('impurity',940))):
            y=99+i*37
            board+=f'''<g class="scene-row" style="--delay:{delay}ms"><text x="142" y="{y+1}" class="scene-label">{e(labels[name])}</text><path d="M215 {y-4}h49M282 {y-4}h48" stroke="#edf3eb" stroke-width="9" stroke-linecap="round"/><path d="M215 {y-4}h{26+i*4}" stroke="#a8d1b8" stroke-width="5" stroke-linecap="round"/><path d="M282 {y-4}h{31-i*4}" stroke="#bdc7df" stroke-width="5" stroke-linecap="round"/><circle cx="{241+i*4}" cy="{y-4}" r="3.5" fill="#629b7c" stroke="#fff"/><circle cx="{313-i*4}" cy="{y-4}" r="3.5" fill="#8c99bc" stroke="#fff"/><path d="M142 {y+17}h190" stroke="#eef3ec"/></g>'''
        board+='</g>'
        evidence=f'''<g class="scene-node scene-evidence"><rect x="151" y="222" width="197" height="52" rx="14" fill="#fffdf7" stroke="#dddec9"/><rect x="164" y="236" width="25" height="25" rx="7" fill="#f0ebd9"/><path d="M172 242h9v13h-9zM175 246h3M175 250h3" fill="none" stroke="#a79259" stroke-width="1.2"/><text x="199" y="244" class="scene-label">{e(labels['evidence'])}</text><text x="199" y="260" class="scene-tiny">{e(labels['trace'])}</text></g>'''
    title='문서에서 원료·완제 비교와 근거 위치까지 연결하는 업무 흐름' if ko else 'Illustrative workflow from documents through API and product comparison to source locations'
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="'+str(width)+'" height="'+str(height)+'" viewBox="0 0 '+str(width)+' '+str(height)+'" role="img" aria-label="'+e(title)+'" data-animate="'+motion+'" data-replay="'+str(replay_token)+'"><title>'+e(title)+'</title>'+style+background+routes+document+board+evidence+'</svg>')


def landing_scene_html(lang='ko', *, animate=True, replay_token=0):
    """Return an unnumbered workflow scene; replay never touches session data."""
    if lang not in {'ko','en'}:
        raise ValueError('Use ko/en language')
    if type(replay_token) is not int or replay_token<0:
        raise ValueError('Replay token must be a nonnegative integer')
    from nora_character import nora_companion_html
    svg=_svg(lang,animate=bool(animate),replay_token=replay_token)
    uri='data:image/svg+xml;base64,'+b64encode(svg.encode()).decode()
    mobile=_svg(lang,animate=bool(animate),replay_token=replay_token,compact=True)
    mobile_uri='data:image/svg+xml;base64,'+b64encode(mobile.encode()).decode()
    ko=lang=='ko'
    description='문서 · 원료/완제 비교 · 근거 위치의 연결 그래픽' if ko else 'Documents, API/product comparison and source-location workflow graphic'
    caption='문서 → 비교 → 근거 · 업무 흐름 그래픽' if ko else 'Source → compare → trace · workflow illustration'
    companion=nora_companion_html(lang,'idle',caption='',animate=bool(animate))
    return (SCENE_STYLE+'<figure class="vcc-start-scene" data-animate="'+str(bool(animate)).lower()+'" data-replay="'+str(replay_token)+'">'
            '<img class="vcc-start-art vcc-start-art--desktop" src="'+uri+'" width="540" height="358" alt="'+escape(description,quote=True)+'"/>'
            '<img class="vcc-start-art vcc-start-art--mobile" src="'+mobile_uri+'" width="360" height="300" alt="'+escape(description,quote=True)+'"/>'
            '<div class="vcc-start-nora">'+companion+'</div><figcaption class="vcc-start-caption">'+escape(caption)+'</figcaption></figure>')


__all__=['BUILD','SCENE_STYLE','landing_scene_html']
