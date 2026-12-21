"""Development regressions versus additional synthetic probes. Never fit on user files."""
from collections import Counter
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from document_risk import EXAMPLES
from scripts.validate_document_risk import screen, record

# Small, fixed challenge set, kept separate from the synthetic training examples.
REGRESSION = (
    ("en", "validation", "The validation report is still missing from the dossier."),
    ("en", "stability", "Impurity levels increased during the storage period."),
    ("en", "investigation", "The deviation investigation remains open for this batch."),
    ("en", "evidence", "The raw data are currently unavailable for this batch."),
    ("en", None, "No supporting data are missing from the report."),
    ("en", None, "The deviation investigation was closed on Friday."),
    ("en", None, "The method validation report is available in Appendix B."),
    ("en", None, "The assay did not decrease during the stability study."),
    ("ko", "validation", "변경된 시험방법의 밸리데이션이 아직 미완료 상태입니다."),
    ("ko", "stability", "장기 보관 중 용출률이 지속적으로 감소하고 있다."),
    ("ko", "investigation", "일탈 원인 조사가 현재 진행 중이다."),
    ("ko", "evidence", "해당 배치의 안정성 자료가 누락되었습니다."),
    ("ko", None, "미제출 자료가 없습니다."),
    ("ko", None, "추가 일탈 조사는 종결되었습니다."),
    ("ko", None, "변경된 시험방법의 밸리데이션을 완료했다."),
    ("ko", None, "장기 보관 중 용출률이 감소하지 않았다."),
    ("en", "evidence", "The deviation investigation is closed, but the raw data are unavailable for this lot."),
    ("ko", "evidence", "조사는 종결되었지만 해당 배치의 안정성 자료가 누락되었습니다."),
    ("en", "validation", "The revised test procedure still lacks a validation report."),
    ("ko", "evidence", "안정성 자료를 아직 제출하지 못했다."),
    ("en", "evidence", "The analytical records have yet to be supplied."),
    ("ko", "investigation", "일탈의 근본 원인을 아직 규명하지 못했다."),
)


# Do not tune thresholds against this set. Report misses as well as correct classifications.
CHALLENGE = (
    ("ko", "validation", "이 시험법은 변경되었지만 재밸리데이션이 아직 완료되지 않았다."),
    ("ko", "investigation", "일탈 조사가 아직 종결되지 않은 상태입니다."),
    ("ko", "stability", "장기 안정성 시험에서 유연물질이 점차 증가하는 양상이다."),
    ("ko", "evidence", "보관 중인 원자료가 아직 확보되지 않았다."),
    ("ko", "evidence", "배치 성적서 첨부를 다음 개정판으로 미뤘다."),
    ("ko", "investigation", "일탈 조사는 여전히 진행 중이며 최종 결론을 기다리고 있다."),
    ("ko", None, "일탈 조사 종결 이후에 시정 조치를 마쳤습니다."),
    ("ko", None, "제출 자료가 누락되지 않았음을 확인했다."),
    ("ko", None, "장기 안정성 시험에서 불순물은 증가하지 않았다."),
    ("ko", None, "검토 결과 정밀성 시험은 사전에 정한 기준을 충족했다."),
    ("en", "validation", "Precision failed to meet the specified acceptance criteria."),
    ("en", "investigation", "An investigation into the deviation remains open."),
    ("en", "stability", "Assay gradually decreased over time in this stability study."),
    ("en", "evidence", "Revalidation is complete, but supporting data are still missing."),
    ("en", "evidence", "The signed batch certificate was omitted from this package."),
    ("en", "validation", "Validation of the revised method is still incomplete."),
    ("en", None, "The OOS investigation has been closed with a signed report."),
    ("en", None, "There is no evidence of increasing impurity levels during storage."),
    ("en", None, "All raw data are available for review in the annex."),
    ("en", None, "The validation report has been approved for this revised method."),
)


def assess(cases):
    training = {text.casefold() for phrases in EXAMPLES.values() for text in phrases}
    by_language = {}
    for lang, expected, sentence in cases:
        if sentence.strip(".").casefold() in training:
            raise AssertionError("Evaluation duplicates a training sentence")
        result = screen(record(sentence))
        if not result["ml_available"]:
            raise AssertionError("ML unavailable")
        counts = by_language.setdefault(lang, Counter())
        counts["examples"] += 1
        observed = set()
        for signal in result["signals"]:
            if signal["method"] != "ml":
                continue
            observed.add(signal["category"])
            for source in signal["sources"]:
                start = source["offset"]
                if sentence[start:start+len(source["excerpt"])] != source["excerpt"]:
                    raise AssertionError("Untraceable excerpt")
        target = {expected} if expected else set()
        counts["tp"] += len(observed & target)
        counts["fn"] += len(target - observed)
        counts["fp"] += len(observed - target)
        counts["exact"] += observed == target
        if observed != target:
            print(lang, expected, sorted(observed), sentence)
    for lang, c in by_language.items():
        print(lang, dict(c), "precision", round(c["tp"]/max(1,c["tp"]+c["fp"]),3),
              "recall", round(c["tp"]/max(1,c["tp"]+c["fn"]),3))
    return by_language


class EvidenceTriageTest(unittest.TestCase):
    def test_synthetic_regressions(self):
        for counts in assess(REGRESSION).values():
            self.assertEqual(counts["exact"], counts["examples"])


if __name__ == "__main__":
    if "--challenge" in sys.argv:
        assess(CHALLENGE)
    else:
        unittest.main()
