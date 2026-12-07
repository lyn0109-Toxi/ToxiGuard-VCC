"""Find drug-ingredient identities through NLM's exact RxNorm API.

API documentation:
https://lhncbc.nlm.nih.gov/RxNav/APIs/api-RxNorm.findRxcuiByString.html
https://lhncbc.nlm.nih.gov/RxNav/APIs/api-RxNorm.getRxConceptProperties.html
"""

import json
import re
from time import monotonic
from unicodedata import normalize
from urllib.parse import urlencode
from urllib.request import urlopen

from fda_reference_catalog import Localized, ProductReference, ReferenceSource


_RXNORM = "https://rxnav.nlm.nih.gov/REST"
_MAX_BODY = 64 * 1024
_MAX_CONCEPTS = 6
_ID = re.compile(r"[1-9][0-9]{0,9}")
_INGREDIENT_TYPES = {
    "IN": Localized("RxNorm 성분", "RxNorm ingredient"),
    "PIN": Localized("RxNorm 정밀 성분", "RxNorm precise ingredient"),
}
# FDA UNII 362O9ITL9D identifies acetaminophen and paracetamol as synonyms.
# Include their Korean spellings without dropping any ingredient qualifiers.
_ACETAMINOPHEN_NAMES = ("acetaminophen", "paracetamol", "아세트아미노펜", "파라세타몰")


def _read_json(url: str, deadline: float) -> dict:
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise TimeoutError("RxNorm lookup reached its time limit.")
    with urlopen(url, timeout=min(2.5, remaining)) as response:
        data = response.read(_MAX_BODY + 1)
    if monotonic() >= deadline:
        raise TimeoutError("RxNorm lookup reached its time limit.")
    if len(data) > _MAX_BODY:
        raise ValueError("RxNorm response exceeded its size limit.")
    payload = json.loads(data)
    if not isinstance(payload, dict):
        raise ValueError("Invalid RxNorm JSON response.")
    return payload


def search_rxnorm_ingredients(query: str) -> tuple[ProductReference, ...]:
    """Return exact ingredient concepts, raising if the upstream lookup fails."""
    query = " ".join(normalize("NFKC", query).split())
    if not 2 <= len(query) <= 150 or not any(char.isalpha() for char in query):
        return ()
    acetaminophen = query.casefold() in _ACETAMINOPHEN_NAMES
    term = "acetaminophen" if acetaminophen else query
    # NLM documents search=0 as exact, with allsrc=0 restricted to RxNorm.
    params = urlencode({"name": term, "search": 0, "allsrc": 0})
    deadline = monotonic() + 6
    result = _read_json(f"{_RXNORM}/rxcui.json?{params}", deadline).get("idGroup")
    if not isinstance(result, dict):
        raise ValueError("RxNorm did not return an identifier group.")
    ids = result.get("rxnormId", [])
    if not isinstance(ids, list) or any(not isinstance(value, str) or not _ID.fullmatch(value) for value in ids):
        raise ValueError("RxNorm returned invalid concept identifiers.")
    ids = tuple(dict.fromkeys(ids))
    if len(ids) > _MAX_CONCEPTS:
        raise ValueError("RxNorm returned too many exact matches.")

    records = []
    for rxcui in ids:
        url = f"{_RXNORM}/rxcui/{rxcui}/properties.json"
        properties = _read_json(url, deadline).get("properties")
        if not isinstance(properties, dict) or properties.get("rxcui") != rxcui:
            raise ValueError("RxNorm did not return matching concept properties.")
        tty = properties.get("tty")
        name = properties.get("name")
        if not isinstance(tty, str) or not isinstance(name, str) or not name.strip():
            raise ValueError("RxNorm returned incomplete concept properties.")
        if tty not in _INGREDIENT_TYPES or properties.get("suppress", "N") != "N":
            continue
        name = name.strip()
        label = Localized("아세트아미노펜" if acetaminophen and name.casefold() == "acetaminophen" else name, name)
        identifier = f"RxCUI {rxcui}"
        aliases = (*_ACETAMINOPHEN_NAMES, query) if acetaminophen else (query,)
        records.append(
            ProductReference(
                key=f"us-rxnorm-ingredient-{rxcui}", name=label, ingredients=(label,), strength="",
                dosage_form=_INGREDIENT_TYPES[tty], jurisdiction="US", kind="api",
                aliases=tuple(dict.fromkeys(aliases)), identifier=identifier,
                identity_source=ReferenceSource(
                    Localized("미국 국립의학도서관 RxNorm", "U.S. National Library of Medicine RxNorm"),
                    url, identifier,
                ),
                applicability=Localized(
                    "성분 식별 정보입니다. 품목 허가, DMF, 공급 및 품질 규격은 별도 출처에서 확인하세요.",
                    "Ingredient identity only. Check separate sources for authorization, DMFs, supply, and quality specifications.",
                ),
            )
        )
    return tuple(records)
