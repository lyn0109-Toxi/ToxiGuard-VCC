"""Streamlit boundary for a user-enabled, browser-held copy of the D-7 register."""
from pathlib import Path
from secrets import token_hex

import streamlit as st

import request_risk as risk

SESSION = "vcc_d7_backup_session"
SOURCE = Path(__file__).parent / "assets" / "request_backup.mjs"


def payload(rows, lang, session):
    """Only the register columns may enter the browser backup, never source files."""
    scope = ("demo" if risk.is_demo(rows) else "work") if rows else ""
    records = [{k: r[k] for k in risk.COLUMNS} for r in rows]
    return dict(scope=scope, lang=lang, session=session, count=len(rows),
                csv=risk.history_csv(records).decode("utf-8-sig") if rows else "")


def restore(event, rows, session, now):
    """Treat a browser restore as an untrusted CSV upload into an empty session."""
    if (rows or not isinstance(event, dict) or set(event) != {"scope","csv","session"}
            or event["session"] != session or event["scope"] not in ("demo", "work")
            or not isinstance(event["csv"], str) or len(event["csv"]) > 4_000_000):
        raise ValueError("Unexpected restore")
    records = risk.load_history(event["csv"].encode("utf-8"), now)
    if not records or risk.is_demo(records) != (event["scope"] == "demo"):
        raise ValueError("Wrong register")
    return records


def _component_event(data):
    renderer = st.components.v2.component(
        "vcc_d7_browser_copy", html='<section data-backup></section>',
        js=SOURCE.read_text(encoding="utf-8"))
    # A persistent default named "restore" masks Streamlit's one-shot trigger.
    result = renderer(data=data, key="vcc_d7_backup",
                      on_restore_change=lambda: None, width="stretch", height="content")
    return result.restore


def render(rows, lang, now):
    session = st.session_state.setdefault(SESSION, token_hex(16))
    event = _component_event(payload(rows, lang, session))
    if event is not None:
        try:
            return restore(event, rows, session, now)
        except ValueError:
            st.error("세션에 이력이 있거나 저장본을 검증할 수 없습니다. 기존 기록을 보존했습니다."
                     if lang == "ko" else
                     "This session already has records or the backup failed validation. Nothing changed.")
    return None
