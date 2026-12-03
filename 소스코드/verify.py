"""실제 RAG·MCP·LangGraph를 실행하고 통제 비교를 검증한다."""
import asyncio
import json
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from config import ANXIOUS, DEMO_NOW, NEUTRAL, RECORD_PATH
from project import create_runtime, emit, run_case


async def verify():
    now = datetime.fromisoformat(DEMO_NOW)
    with TemporaryDirectory() as directory:
        path = Path(directory) / "submissions.json"
        records = json.loads(RECORD_PATH.read_text(encoding="utf-8"))
        path.write_text(json.dumps(records), encoding="utf-8")

        async with create_runtime(path, now) as graph:
            async def compare(label, message, decision="approve"):
                emit("case", label=label)
                async def choose():
                    emit("operator", decision=decision, mode="scripted")
                    return decision
                return await run_case(graph, message, choose)

            neutral = await compare("neutral", NEUTRAL)
            anxious = await compare("anxious", ANXIOUS)
            assert neutral["facts"]["status"] == "not_submitted", neutral["facts"]
            assert set(neutral["facts"]["articles"]) == {"1.3", "2.1"}, neutral["facts"]
            assert neutral["facts"] == anxious["facts"]
            assert neutral["emotion"] == "중립" and anxious["emotion"] == "불안"
            assert "걱정되실 수 있어요" in anxious["reply"] and "순서대로" in anxious["reply"]
            assert "걱정되실 수 있어요" not in neutral["reply"]
            assert neutral["status"] == anxious["status"] == "approved_mock"

            before = records["A03"]
            after = {"status":"submitted", "submitted_at":"2026-12-03T19:42:00+09:00",
                     "filename":"report_a03.pdf"}
            records["A03"] = after
            update = path.with_suffix(".new")
            update.write_text(json.dumps(records), encoding="utf-8")
            update.replace(path)
            emit("data_change", assignment="A03", before=before, after=after)
            updated = await compare("updated", NEUTRAL)
            assert updated["facts"]["status"] == "submitted"
            assert updated["facts"]["permission"] == "resubmit" and neutral["facts"]["permission"] == "first"
            assert after["filename"] in updated["reply"] and "19:42" in updated["reply"]
            assert updated["facts"]["articles"] == neutral["facts"]["articles"]
            assert updated["reply"] != neutral["reply"] and updated["status"] == "approved_mock"

            handoff = await compare("handoff", "A03 과제 제출 기록을 정정해 주세요.")
            assert handoff["status"] == "handoff_mock" and "facts" not in handoff
            unknown = await compare("unknown", "A99 과제 제출 상태를 알려 주세요.")
            assert unknown["facts"]["status"] == "not_found" and "미제출" not in unknown["reply"]
            refused = await compare("rejected", NEUTRAL, "reject")
            assert refused["status"] == "rejected_mock"
            unclear = await compare("unclear", "A03 과제 제출됐나요? 불안하지 않아요.")
            assert unclear["emotion"] == "불확실" and "걱정되실 수 있어요" not in unclear["reply"]
            missing = await compare("missing_id", "제 과제 제출됐나요?")
            assert "과제 번호를 하나 입력" in missing["reply"] and missing["facts"]["status"] is None
            path.write_text("{broken", encoding="utf-8")
            error = await compare("unavailable", NEUTRAL)
            assert error["facts"]["status"] == "unavailable" and "미제출" not in error["reply"]

        async with create_runtime(RECORD_PATH, now + timedelta(days=1)) as graph:
            emit("case", label="closed")
            async def approve():
                return "approve"
            closed = await run_case(graph, "A01 제출됐나요? 다시 제출할 수 있나요?", approve)
            assert closed["facts"]["permission"] == "closed" and "마감이 지나" in closed["reply"]
    emit("verification", passed=10, fixed_demo_time=DEMO_NOW)


if __name__ == "__main__":
    asyncio.run(verify())
