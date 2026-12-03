"""가상 강의 환경과 감정별 응대 설정."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
POLICY_PATH = ROOT / "data" / "course_policy.json"
RECORD_PATH = ROOT / "data" / "submissions.json"
DEMO_NOW = "2026-12-03T20:00:00+09:00"
NEUTRAL = "A03 과제 제출됐나요? 지금 다시 제출할 수 있나요?"
ANXIOUS = f"{NEUTRAL} 마감이 가까워서 너무 불안해요."
STYLES = {
    "중립": "조회 결과와 규정부터 간결하게 안내",
    "불안": "걱정 표현을 인정하고 확인 순서를 짧게 안내",
    "불확실": "감정을 단정하지 않고 확인된 사실부터 안내",
}
