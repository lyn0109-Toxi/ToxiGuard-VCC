"""Shared evidence span and negation handling for CTD rules and text triage."""
import re
import unicodedata

# Suppress common denials and resolved findings before showing a match.
_DENIAL = re.compile(
    r"\b(?:no (?:supporting |validation |stability |raw )?(?:data|reports?|evidence|findings?) (?:is|are|were|was|remain) (?:missing|pending|unavailable)"
    r"|(?:but|and) (?:it )?(?:is|was|has been) (?:now |since )?(?:available|submitted|provided|resolved|closed|completed)"
    r"|no (?:evidence of |significant |further )?(?:increase|decrease|missing|pending|unresolved|deviations?|change|trend|action|OOS|incomplete)"
    r"|(?:not|never) (?:significantly )?(?:increase[ds]?|decrease[ds]?|decline[ds]?|approach(?:ed)?|missing|delayed|pending|overdue|observed|required|applicable)"
    r"|(?:has been|was|is) (?:closed|resolved|completed)|no longer)\b"
    r"|(?:증가|감소|누락|해당|근접|지연|실패|벗어나|일탈)(?:하|되|되었|하였)?지\s*않"
    r"|(?:미완료|미제출|일탈|누락|미해결|증가|감소|지연)(?:된)?\s*(?:항목|사례|사항|자료|경향|추세)?\s*(?:은|는|이|가)?\s*없"
    r"|필요(?:하)?지\s*않|불필요"
    r"|(?:조사|검증|재밸리데이션|조치)(?:를|가|는)?\s*(?:완료|종결)(?:했다|하였다|되었|됐다|함)",
    re.I,
)



# Retain a completion applying to the same subject ("missing but is now available").
# Do not split a decimal, a CTD section number or a noun phrase such as "accuracy and precision".
_BOUNDARY = re.compile(
    r"(?<=[.!?。])\s+|[;；]\s*"
    r"|(?:,\s*|(?<!\s)\s+)(?:but|however|whereas|yet|while|and)\b,?\s+"
    r"(?!(?:it\s+)?(?:is|was|has|had|are|were|have|now|then|not)\b)"
    r"(?=(?:the|a|an|no|our|their|validation|stability|method|impurit\w*|assay|raw|supporting|revalidation|deviation|corrective)\b)"
    r"|(?<=지만)[,，]?\s+|(?<=으나)[,，]?\s+|(?<=됐으나)[,，]?\s+"
    r"|(?<=었고)[,，]?\s+|(?<=으며)[,，]?\s+|[,，]\s*(?:그러나|하지만|반면)\s+",
    re.I,
)


def statements(text):
    """Yield exact slices with offsets relative to the original extracted unit."""
    for line in re.finditer(r"[^\r\n]+", text):
        start = line.start()
        for match in _BOUNDARY.finditer(text, start, line.end()):
            if text[start:match.start()].strip():
                yield start, text[start:match.start()]
            start = match.end()
        if text[start:line.end()].strip():
            yield start, text[start:line.end()]


def denied(text):
    return bool(_DENIAL.search(" ".join(unicodedata.normalize("NFC", text).split())))
