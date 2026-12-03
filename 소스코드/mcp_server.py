"""로컬 MCP 전송을 사용하는 읽기 전용 가상 제출 시스템."""
import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Literal

from mcp.server.mcpserver import MCPServer
from pydantic import BaseModel, model_validator

from config import RECORD_PATH

mcp = MCPServer("assignment-records", log_level="WARNING")
records_path = RECORD_PATH


class Submission(BaseModel):
    status: Literal["submitted", "not_submitted", "not_found", "unavailable"]
    submitted_at: datetime | None = None
    filename: str | None = None

    @model_validator(mode="after")
    def validate_record(self):
        if self.status == "submitted":
            if not self.submitted_at or self.submitted_at.utcoffset() is None or not self.filename:
                raise ValueError("제출 완료에는 시간대가 포함된 시각과 파일명이 필요합니다.")
        elif self.submitted_at is not None or self.filename is not None:
            raise ValueError("제출 완료가 아닌 상태에는 첨부 기록이 없어야 합니다.")
        return self


class SubmissionResult(Submission):
    assignment_id: str


@mcp.tool(structured_output=True)
def get_submission(assignment_id: str) -> SubmissionResult:
    """가상 학생의 과제별 제출 상태, 시각, 첨부 파일명을 조회한다."""
    assignment = assignment_id.strip().upper()
    try:
        document = json.loads(records_path.read_text(encoding="utf-8"))
        if not isinstance(document, dict):
            raise ValueError("유효하지 않은 기록 파일")
        if assignment not in document:
            return SubmissionResult(assignment_id=assignment, status="not_found")
        raw = document[assignment]
        record = Submission.model_validate(raw)
        if record.status not in {"submitted", "not_submitted"}:
            raise ValueError("파일에 허용되지 않은 상태")
    except (OSError, ValueError):
        return SubmissionResult(assignment_id=assignment, status="unavailable")
    return SubmissionResult(assignment_id=assignment, **record.model_dump())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--records", type=Path, default=RECORD_PATH)
    records_path = parser.parse_args().records.resolve()
    mcp.run(transport="stdio")
