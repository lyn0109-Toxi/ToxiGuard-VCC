"""Shared evidence span and negation handling for CTD rules and text triage."""
import re
import unicodedata

# Suppress common denials and resolved findings before showing a match.
_DENIAL = re.compile(
    r"\bno (?:\w+ ){0,5}(?:are|were|is|was|remain) (?:still )?(?:missing|omitted|pending|open|outstanding)\b"
    r"|\b(?:not|never) (?:been |still |be |yet been )?(?:omitted|left out|deferred|postponed|incomplete|unresolved|open|ongoing|in progress|rise|rose|climb)\b"
    r"|\b(?:not applicable|not required|now (?:attached|available|provided)|(?:have|has) (?:now |since )?been (?:attached|submitted|provided|completed|closed))\b"
    r"|(?:제외되|상승하|미루|높아지|빠지|연기되|연기하|보류되|보류하|요구되)지\s*않|진행\s*중(?:이|은)?\s*아니"
    r"|\bmissing (?:a |an |the )?(?:comma|space|full stop|hyphen|period|punctuation)\b"
    r"|\b(?:validation report|certificate) (?:is |remains )?pending (?:approval|signature)\b"
    r"|\bneither (?:omitted|deferred|missing|pending|open|delayed|unavailable|incomplete|ongoing|unresolved) "
    r"nor (?:omitted|deferred|missing|pending|open|delayed|unavailable|incomplete|ongoing|unresolved)\b"
    r"|\b(?:describe[sd]?|explain[sd]?|outlines?) how to\b"
    r"|(?:조사|검토|진행)\s*중인\s*경우|미완료(?:된)?\s*(?:시험법|분석법|시험방법)?\s*검증(?:\s*(?:항목|사항|절차))?(?:이|은|는|가)?\s*없"
    r"|(?:받지|수령하지|찾지|규명하지|확인하지|제출하지|조사를\s*하지)\s*못(?:한\s*경우|하(?:면|는\s*경우)|했다면)"
    r"|(?:증가|상승|감소)(?:하는지|할지)?\s*여부|남아\s*있지\s*않"
    r"|(?:검증|밸리데이션)(?:이|은)?\s*남(?:은|아\s*있는)\s*경우"
    r"|\b(?:if|unless|whether)\b.{0,100}\b(?:not (?:yet )?(?:been )?(?:received|determined|provided|included)|yet to (?:send|submit))\b"
    r"|미완료\s*(?:상태)?(?:가|는)?\s*아니"
    r"|사실이\s*아니|(?:누락|미완료|조사|진행\s*중|제출|제공)(?:된|인|하는|하는지|된다는)?\s*(?:경우|여부|이라면|라면|되면|한다면)"
    r"|\b(?:if|unless|whether|hypothetical|example only)\b.{0,120}\b(?:omitted|missing|open|ongoing|incomplete|delayed|pending|unavailable|not submitted)\b"
    r"|\b(?:policy|guidance|instructions?) (?:describes?|for|on|to)\b|[?？]$"
    r"|\b(?:no (?:supporting |validation |stability |raw )?(?:data|reports?|evidence|findings?) (?:is|are|were|was|remain) (?:missing|pending|unavailable)"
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
            # A same-subject follow-up belongs to the previous clause. Do not
            # swallow a different document or investigation completed afterwards.
            tail = text[match.end():min(line.end(),match.end()+80)]
            if (re.search(r"(?:성적서|보고서|자료|기록|첨부|제출)", text[start:match.start()])
                    and re.fullmatch(r"[,，]?\s+", match.group())
                    and re.match(r"(?:(?:오늘|현재|이후|이미|지금은|어제)\s*)?(?:제출|첨부)(?:을|를)?\s*완료(?:했|하였|되었|함)", tail)):
                continue
            if text[start:match.start()].strip():
                yield start, text[start:match.start()]
            start = match.end()
        if text[start:line.end()].strip():
            yield start, text[start:line.end()]


def denied(text):
    line = " ".join(unicodedata.normalize("NFC", text).split())
    return bool(_DENIAL.search(line) or re.search(
        r"(?:으나|지만)[,，]?\s*(?:(?:오늘|현재|이후|이미|지금은|어제)\s*)?(?:제출|첨부)(?:을|를)?\s*완료(?:했|하였|되었|함)", line))
