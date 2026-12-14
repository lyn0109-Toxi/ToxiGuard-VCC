"""Read-only finished-product test coverage, separated from planning candidates.

The presence of a test or a procedure summary is documentary coverage, never a
complete validated method or a product's approved release specification. Every
source method remains separate, including its units, basis and original fields.
"""
from __future__ import annotations

from copy import deepcopy
import re
from unicodedata import normalize

from analytical_intake import Q6A_URL
from analytical_workspace import CATALOG


TABLET_REVIEW_CANDIDATES = (
    "appearance", "identity", "assay", "related_substances", "dissolution",
    "uniformity", "disintegration", "water", "microbiology",
)

_CONVENTIONAL_TABLETS = frozenset({
    "tablet", "tablets", "filmcoatedtablet", "filmcoatedtablets",
    "bilayertablet", "bilayertablets", "정제", "일반정", "필름코팅정",
    "필름코팅정제", "이중정",
})
_STATUS_ORDER = {"test_reported": 0, "criterion_only": 1, "method_available": 2}


def _form(value) -> str:
    if not isinstance(value, str):
        return ""
    return re.sub(r"[\s_\-–]+", "", normalize("NFKC", value).casefold())


def _text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _status(method: dict) -> str:
    fields = method.get("fields", {})
    fields = fields if isinstance(fields, dict) else {}
    if any(_text(fields.get(key)) for key in ("procedure", "preparation", "sst")):
        return "method_available"
    if _text(fields.get("specification")):
        return "criterion_only"
    return "test_reported"


def build_dp_test_coverage(references, *, form="Tablet", lang="ko") -> list[dict]:
    """Return source-scoped rows and separate conventional-tablet candidates.

    ``references`` is a sequence of normalized reference profiles. Only exact
    finished-product profiles with a nonempty ID are considered. Duplicate IDs
    use their first profile; conflicting versions must have distinct source IDs.
    Unknown test keys and malformed method objects cannot expand the menu.

    ``form`` is the caller's stated product form. A missing or nonconventional
    form retains documentary tests but adds no tablet planning candidates. Any
    explicitly nonconventional source form also prevents tablet planning. The
    Q6A link identifies a planning reference, not a required test or a criterion.
    No workspace, source profile, method or review state is changed.
    """
    if lang not in {"ko", "en"}:
        raise ValueError("Use ko or en")
    if not isinstance(references, (list, tuple)):
        return []
    profiles = []
    seen = set()
    for reference in references:
        if not isinstance(reference, dict) or reference.get("material_type") != "finished_product":
            continue
        rid = reference.get("id")
        if not isinstance(rid, str) or not rid.strip() or rid in seen:
            continue
        seen.add(rid)
        profiles.append(reference)
    if not profiles:
        return []

    allow_planning = _form(form) in _CONVENTIONAL_TABLETS
    for reference in profiles:
        source_form = reference.get("form")
        if _text(source_form) and _form(source_form) not in _CONVENTIONAL_TABLETS:
            allow_planning = False

    methods_by_test = {}
    for reference in profiles:
        tests = reference.get("tests", {})
        if not isinstance(tests, dict):
            continue
        for key, method in tests.items():
            if key not in CATALOG or not isinstance(method, dict):
                continue
            methods_by_test.setdefault(key, []).append({
                "reference_id": reference["id"],
                "reference_name": reference.get("name", "") if isinstance(reference.get("name", ""), str) else "",
                "method": deepcopy(method),
            })

    wanted = set(methods_by_test)
    if allow_planning:
        wanted.update(TABLET_REVIEW_CANDIDATES)
    # Keep the review candidates together, then retain other documented tests
    # in the canonical bounded catalog order. No unknown key is flattened.
    order = (*TABLET_REVIEW_CANDIDATES, *(key for key in CATALOG if key not in TABLET_REVIEW_CANDIDATES))
    rows = []
    for key in order:
        if key not in wanted:
            continue
        methods = methods_by_test.get(key, [])
        planning = not methods
        evidence_status = (max((_status(entry["method"]) for entry in methods), key=_STATUS_ORDER.get)
                           if methods else "planning_only")
        rows.append({
            "key": key,
            "label": CATALOG[key][1 if lang == "ko" else 0],
            "source_ids": [entry["reference_id"] for entry in methods],
            "source_methods": methods,
            "evidence_status": evidence_status,
            "planning": planning,
            "guidance_url": Q6A_URL if planning else "",
        })
    return rows
