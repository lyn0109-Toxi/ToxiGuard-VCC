"""Public project information and feedback links; no message is sent here."""
from html import escape
import os
import re

import streamlit as st

from feedback import render_feedback

DEVELOPER_PROFILE_URL = 'https://github.com/lyn0109-Toxi'
PROJECT_URL = 'https://github.com/lyn0109-Toxi/ToxiGuard-VCC'
STYLE = '''<style>
.vcc-sidebar-section{font-size:10px;font-weight:650;letter-spacing:.1em;color:#7a9185;margin:15px 0 8px}
.vcc-developer{margin:6px 0 8px;padding:13px 14px;border:1px solid #d7e5d9;border-radius:12px;background:linear-gradient(130deg,#f9fcf7,#eaf3ec);color:#234b43}
.vcc-developer strong{display:block;font-size:13px;line-height:1.6;font-weight:650;overflow-wrap:anywhere}
.vcc-developer span{display:block;color:#6e8879;font-size:11px;line-height:1.6;overflow-wrap:anywhere}
.st-key-vcc_sidebar_support [data-testid="stLinkButton"] a{border-radius:9px;min-height:38px;font-size:12px;background:#f8fcf7;border-color:#d2e2d4;color:#326b59}
.st-key-vcc_sidebar_support [data-testid="stLinkButton"] a:focus-visible{outline:3px solid #509482;outline-offset:2px}
.st-key-vcc_sidebar_support [data-testid="stCaptionContainer"] p{font-size:10px;line-height:1.5}
</style>'''


def _public_setting(key, default=''):
    value=os.environ.get(key,'').strip()
    if not value:
        try:value=str(st.secrets.get(key,'')).strip()
        except (FileNotFoundError,KeyError):value=''
    return (value or default)[:160]


def developer_info():
    """Only explicitly public settings are read; no contact is guessed."""
    name=_public_setting('VCC_DEVELOPER_NAME','Young Lee')
    org=_public_setting('VCC_DEVELOPER_ORG','Founder in ToxiGuard-Platform Noea')
    email=_public_setting('VCC_DEVELOPER_EMAIL','lyn0109@gmail.com')
    if not re.fullmatch(r'[A-Za-z0-9.!#$%&\'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\.[A-Za-z]{2,}',email):email=''
    return {'name':name,'organization':org,'email':email,'profile_url':DEVELOPER_PROFILE_URL,'project_url':PROJECT_URL}


def developer_card_html(info,lang='ko'):
    name=escape(str(info.get('name','')),quote=True)
    org=escape(str(info.get('organization','')),quote=True)
    lines=('<span>'+org+'</span>') if org else '<span>'+('문서·분석법·근거 검토' if lang=='ko' else 'Documents · methods · evidence')+'</span>'
    if info.get('email'):lines+='<span>'+escape(info['email'],quote=True)+'</span>'
    return '<section class="vcc-developer" aria-label="'+('개발자 정보' if lang=='ko' else 'Developer information')+'"><strong>'+name+'</strong>'+lines+'</section>'


def render_support(lang='ko'):
    with st.container(key='vcc_sidebar_support'):
        st.html(STYLE)
        st.html('<div class="vcc-sidebar-section">'+('피드백' if lang=='ko' else 'FEEDBACK')+'</div>')
        render_feedback(lang,compact=True)
        info=developer_info()
        st.html('<div class="vcc-sidebar-section">'+('개발자 정보' if lang=='ko' else 'DEVELOPER')+'</div>'+developer_card_html(info,lang))
        st.link_button('개발자 GitHub' if lang=='ko' else 'Developer on GitHub',info['profile_url'],icon=':material/code:',width='stretch')
        with st.expander('프로젝트 정보' if lang=='ko' else 'Project information',expanded=False):
            st.caption('ToxiGuard VCC · Validation & CMC Review')
            st.link_button('소스·업데이트' if lang=='ko' else 'Source and updates',info['project_url'],icon=':material/open_in_new:',width='stretch')
