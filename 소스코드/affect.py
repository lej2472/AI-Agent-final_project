"""명시된 감정 표현을 분류하고 단서가 모호하면 판정을 유보한다."""
import re

from config import STYLES
from rag_tools import grams

EXAMPLES = (
    "정말 불안해요", "걱정돼요", "너무 초조해요", "마감 때문에 긴장돼요",
    "마감이 가까워서 너무 불안해요", "제출이 안 됐을까 봐 걱정입니다",
)
CUE = re.compile(r"불안|걱정|초조|긴장")
NEGATION = re.compile(r"(?:불안|걱정|초조|긴장)[가-힣 ]{0,12}(?:않|없|안\s*되)|그다지|안\s*(?:불안|초조|긴장)")


def classify(message):
    clauses = [part.strip() for part in re.split(r"[.!?。！？\n]", message) if part.strip()]
    signals = [part for part in clauses if CUE.search(part)]
    if not signals:
        return "중립", ""
    if NEGATION.search(message):
        return "불확실", ""
    examples = [set(grams(text)) for text in EXAMPLES]
    scored = []
    for signal in signals:
        signal_tokens = set(grams(signal))
        score = max(len(signal_tokens & sample) / len(sample) for sample in examples)
        scored.append((score, signal))
    score, evidence = max(scored)
    return ("불안", evidence) if score >= 0.35 else ("불확실", "")


def analyze_affect(message, model=None):
    emotion, evidence = classify(message)
    if model and evidence:
        result = model.invoke([
            ("system", "다음 텍스트에서 사용자가 직접 드러낸 명확한 불안만 ANXIOUS로 분류. "
             "부정된 감정, 다른 사람 감정, 불명확하면 UNCERTAIN. 정해진 단어 하나만 출력."),
            ("human", evidence),
        ])
        if str(result.content).strip().upper() != "ANXIOUS":
            emotion, evidence = "불확실", ""
    return {"emotion": emotion, "uncertain": emotion == "불확실",
            "emotion_evidence": evidence, "style": STYLES[emotion]}
