"""ch9_starter의 LangGraph 흐름을 바탕으로 작성한 과제 제출 안내 CLI."""
import argparse
import asyncio
import json
import re
import sys
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import TypedDict
from uuid import uuid4

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from mcp import Client, StdioServerParameters
from pydantic import ValidationError

from affect import analyze_affect
from config import ANXIOUS, DEMO_NOW, NEUTRAL, RECORD_PATH, ROOT
from mcp_server import SubmissionResult
from rag_tools import PolicyIndex

IDS = re.compile(r"(?<![A-Z0-9])A\s?(\d{2})(?![A-Z0-9])", re.I)
RECORD = re.compile(r"냈|내었|상태|기록|파일|첨부|됐|되었|했|했는|재제출|다시\s*(?:제출|낼)")
POLICY = re.compile(r"마감\s*(?:은|이\s*(?:언제|몇 시)|시각|시간)|언제까지|재제출|다시\s*(?:제출|낼)|어떻게\s*(?:제출|낼)|제출\s*(?:방법|절차|할 수)|문의|제출\s*오류")
CORRECTION = re.compile(r"(?:기록|상태).{0,12}(?:정정|수정|고쳐|바꿔)")
KST = timezone(timedelta(hours=9))


class State(TypedDict, total=False):
    message: str
    assignment: str | None
    ambiguous: bool
    needs_record: bool
    policy_query: str
    emotion: str
    uncertain: bool
    emotion_evidence: str
    style: str
    handoff: bool
    documents: list[dict]
    record: dict | None
    facts: dict
    reply: str
    status: str


def emit(event, **fields):
    print(json.dumps({"event": event, **fields}, ensure_ascii=False), flush=True)


def inspect_request(message):
    assignments = set(IDS.findall(message))
    assignment = "A" + next(iter(assignments)) if len(assignments) == 1 else None
    ambiguous = len(assignments) > 1
    if "문의" in message or "오류" in message:
        query = "제출 오류 문의 기록 정정 절차"
    elif POLICY.search(message):
        query = f"{assignment or ''} 과제 제출 마감 시각 재제출 다시 제출 조건"
    else:
        query = ""
    return {
        "assignment": assignment, "ambiguous": ambiguous, "policy_query": query,
        "needs_record": bool(RECORD.search(message) or (assignment and not query)),
        "handoff": bool(CORRECTION.search(message)),
    }


async def lookup(session, assignment):
    try:
        result = await asyncio.wait_for(session.call_tool("get_submission", {"assignment_id": assignment}), 10)
        if result.is_error or not result.structured_content:
            return {"assignment_id": assignment, "status": "unavailable"}
        record = SubmissionResult.model_validate(result.structured_content)
        if record.assignment_id != assignment:
            return {"assignment_id": assignment, "status": "unavailable"}
        return record.model_dump(mode="json")
    except (TimeoutError, ValidationError, OSError):
        return {"assignment_id": assignment, "status": "unavailable"}


def format_time(value):
    return datetime.fromisoformat(value).astimezone(KST).strftime("%m월 %d일 %H:%M")


def collect_facts(state, now):
    documents = {clause["topic"]: clause for clause in state["documents"]}
    record = state["record"] or {}
    deadline = documents.get("deadline", {}).get("deadline")
    cutoff = deadline and datetime.fromisoformat(deadline)
    permission = None
    if cutoff and documents.get("resubmission", {}).get("resubmit") is True:
        if record.get("status") in {"submitted", "not_submitted"}:
            if now > cutoff:
                permission = "closed"
            else:
                permission = "resubmit" if record["status"] == "submitted" else "first"
    return {
        "assignment": state["assignment"], "status": record.get("status"),
        "submitted_at": record.get("submitted_at"), "filename": record.get("filename"),
        "deadline": deadline, "permission": permission,
        "support": documents.get("support", {}).get("channel"),
        "articles": [clause["article"] for clause in state["documents"]],
    }


def write_reply(state, facts):
    assignment, status = facts["assignment"], facts["status"]
    if state["ambiguous"] or (state["needs_record"] and not assignment):
        return "확인할 과제 번호를 하나 입력해 주세요. 시연 과제 번호는 A01, A02, A03입니다."
    lines = []
    action = None
    prefix = f"{assignment} 과제"
    if status == "submitted":
        lines.append(f"{prefix}는 제출 완료 상태입니다. 제출 시각은 {format_time(facts['submitted_at'])}, 첨부 파일은 {facts['filename']}입니다.")
        action = "제출 완료 표시 → 첨부 파일명을 순서대로 확인해 주세요."
    elif status == "not_submitted":
        lines.append(f"{prefix}는 미제출 상태입니다.")
    elif status == "not_found":
        lines.append(f"{prefix}를 조회할 수 없습니다. 과제 번호를 확인해 주세요.")
    elif status == "unavailable":
        lines.append(f"{prefix}의 제출 상태를 현재 확인할 수 없습니다. 잠시 뒤 다시 조회해 주세요.")
    if facts["deadline"]:
        lines.append(f"{prefix} 마감은 {format_time(facts['deadline'])}(KST)입니다.")
    match facts["permission"]:
        case "resubmit":
            lines.append("마감 전까지 재제출할 수 있습니다.")
            action = "제출 완료 표시 → 첨부 파일명 → 재제출 마감을 순서대로 확인해 주세요."
        case "first":
            lines.append("마감 전까지 처음 제출할 수 있습니다.")
            action = "파일 첨부 → 제출 → 제출 완료 표시를 순서대로 확인해 주세요."
        case "closed":
            lines.append("마감이 지나 제출 및 재제출이 어렵습니다.")
        case None:
            if facts["deadline"] and state["needs_record"]:
                lines.append("제출 여부를 확인한 뒤 재제출 가능 여부를 판단할 수 있습니다.")
            elif facts["deadline"] and any(doc["topic"] == "resubmission" for doc in state["documents"]):
                lines.append("제출을 완료한 과제는 마감까지 다시 제출할 수 있습니다.")
    if facts["support"]:
        lines.append(f"{facts['support']}에 과제 번호와 오류 시각을 남겨 주세요.")
    if not lines:
        lines.append("가상 강의의 제출 상태, 마감, 재제출, 오류 문의를 안내합니다. 과제 번호와 확인할 내용을 입력해 주세요.")
    if state["emotion"] == "불안":
        lines.insert(0, "제출이 제대로 처리됐는지 걱정되실 수 있어요.")
        if action:
            lines.append(action)
    if facts["articles"]:
        lines.append("근거: 가상 강의 안내문 " + ", ".join(facts["articles"]) + "조.")
    return "\n".join(lines)


def build_graph(document_worker, system_worker, now, log=emit, model=None):
    """분석, 조사, 작성, 승인 및 이관으로 구성된 제공 코드의 업무 흐름."""
    def analyze(state):
        result = {**inspect_request(state["message"]), **analyze_affect(state["message"], model)}
        log("analysis", **result)
        return result

    def handoff(state):
        log("handoff", reason="기록 정정 요청", mode="mock")
        return {"status": "handoff_mock",
                "reply": "담당자 확인이 필요합니다. 가상 강의 과제 문의 게시판을 이용해 주세요. 담당자 통보는 모사입니다."}

    async def research(state):
        documents, record = [], None
        if not state["ambiguous"]:
            if state["policy_query"]:
                documents = document_worker(state["policy_query"], state["assignment"])
                log("rag", query=state["policy_query"], hits=[
                    {key: doc[key] for key in ("article", "title", "text", "score")} for doc in documents])
            if state["needs_record"] and state["assignment"]:
                record = await system_worker(state["assignment"])
                log("mcp", tool="get_submission", arguments={"assignment_id": state["assignment"]}, result=record)
        return {"documents": documents, "record": record}

    def write(state):
        facts = collect_facts(state, now)
        reply = write_reply(state, facts)
        log("write", style=state["style"], facts=facts, reply=reply)
        return {"facts": facts, "reply": reply}

    def approve(state):
        decision = interrupt({"draft": state["reply"], "notice": "안내문 승인·반려 모사"})
        if decision not in {"approve", "reject"}:
            raise ValueError("승인 또는 반려를 선택하세요.")
        status = "approved_mock" if decision == "approve" else "rejected_mock"
        log("approval", decision=decision, status=status)
        return {"status": status}

    graph = StateGraph(State)
    for node in (analyze, handoff, research, write, approve):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "analyze")
    graph.add_conditional_edges("analyze", lambda state: "handoff" if state["handoff"] else "research",
                                ["handoff", "research"])
    graph.add_edge("handoff", END)
    graph.add_edge("research", "write")
    graph.add_edge("write", "approve")
    graph.add_edge("approve", END)
    return graph.compile(checkpointer=InMemorySaver())


@asynccontextmanager
async def create_runtime(records, now, log=emit, model=None):
    policy = PolicyIndex()
    server = StdioServerParameters(command=sys.executable,
                                   args=["-u", str(ROOT / "mcp_server.py"), "--records", str(records.resolve())])
    async with Client(server, read_timeout_seconds=12) as session:
        tools = [tool.name for tool in (await session.list_tools()).tools]
        if "get_submission" not in tools:
            raise RuntimeError("MCP 조회 도구를 찾지 못했습니다.")
        log("mcp_connected", transport="stdio", tools=tools)

        async def system_worker(assignment):
            return await lookup(session, assignment)

        yield build_graph(policy.search, system_worker, now, log, model)


async def run_case(graph, message, decide, log=emit):
    config = {"configurable": {"thread_id": uuid4().hex}}
    log("input", message=message)
    result = await graph.ainvoke({"message": message}, config)
    if result.get("__interrupt__"):
        log("interrupt", notice=result["__interrupt__"][0].value["notice"])
        decision = await decide()
        if decision == "pause":
            return {**result, "status": "paused"}
        result = await graph.ainvoke(Command(resume=decision), config)
    return result


async def main(args):
    if sys.stdout.encoding not in {"utf-8", "UTF-8"}:
        sys.stdout.reconfigure(encoding="utf-8")
    now = datetime.fromisoformat(args.at)
    if now.utcoffset() is None:
        raise ValueError("--at 입력에는 시간대가 필요합니다.")
    model = None
    if args.gemini_model:
        from langchain_google_genai import ChatGoogleGenerativeAI
        model = ChatGoogleGenerativeAI(model=args.gemini_model, temperature=0, max_retries=0)
    message = args.message or {"neutral": NEUTRAL, "anxious": ANXIOUS,
                               "handoff": "A03 과제 제출 기록을 정정해 주세요."}[args.case]
    emit("run", time=args.at, emotion_backend=("gemini" if model else "local"))
    async def decide():
        if args.decision != "manual":
            return args.decision
        while True:
            value = (await asyncio.to_thread(input)).strip().lower()
            if value in {"approve", "reject", "pause"}:
                return value
            emit("notice", message="approve, reject 또는 pause를 입력해 주세요.")
    async with create_runtime(args.records, now, model=model) as graph:
        result = await run_case(graph, message, decide)
    emit("result", status=result["status"], reply=result["reply"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="가상 강의 과제 제출 상태와 규정을 조회합니다.")
    parser.add_argument("--case", choices=["neutral", "anxious", "handoff"], default="neutral")
    parser.add_argument("--message", help="직접 입력하는 학생 문의")
    parser.add_argument("--records", type=Path, default=RECORD_PATH)
    parser.add_argument("--at", default=DEMO_NOW, help="시간대를 포함한 기준 시각")
    parser.add_argument("--decision", choices=["manual", "approve", "reject", "pause"], default="manual",
                        help="manual 실행에서는 초안 확인 뒤 approve, reject 또는 pause를 입력")
    parser.add_argument("--gemini-model", help="선택 사항: 불안 단서를 다시 확인할 Gemini 모델 ID")
    asyncio.run(main(parser.parse_args()))
