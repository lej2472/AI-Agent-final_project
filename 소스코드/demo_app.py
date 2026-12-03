"""실제 LangGraph 및 MCP를 사용하는 가상 강의 시연 창."""
import asyncio
import json
import queue
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from config import ANXIOUS, DEMO_NOW, NEUTRAL, RECORD_PATH
from project import create_runtime, run_case

INK = "#172a3b"
SUB = "#4d6374"
BG = "#eaf1f4"
PAPER = "#ffffff"
LINE = "#cad9e1"
ACCENT = "#16666c"
GOOD = "#1d6952"
FONT = "Malgun Gothic"


class DemoApp:
    def __init__(self):
        self.actions = queue.Queue()
        self.events = queue.Queue()
        self.decisions = queue.Queue()
        self.last_result = None
        self.ready = False
        self.temp = TemporaryDirectory()
        self.records = Path(self.temp.name) / "submissions.json"
        self.records.write_bytes(RECORD_PATH.read_bytes())
        self.data = json.loads(self.records.read_text(encoding="utf-8"))
        self.root = tk.Tk()
        self.root.title("과제 제출 안내 · 실시간 시연")
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.resizable(False, False)
        available_w = self.root.winfo_screenwidth() - 12
        available_h = self.root.winfo_screenheight() - 58
        self.scale = min(1.0, available_w / 1240, available_h / 702)
        self.width, self.height = self.n(1240), self.n(702)
        self.root.geometry(f"{self.width}x{self.height}")
        self.canvas = tk.Canvas(self.root, bg=BG, width=self.width, height=self.height,
                                highlightthickness=0)
        self.canvas.pack()
        self.tk_entry = tk.Entry(self.root, font=self.font(15), bg="#f4f8fa", fg=INK, bd=0,
                                 insertbackground=INK, highlightthickness=0)
        self.tk_entry.place(x=self.n(39), y=self.n(168), width=self.n(988), height=self.n(38))
        self.tk_entry.bind("<Return>", lambda event: self.send())
        self.buttons = {
            "sample": self.button("기본 예시", 758, 128, 117, lambda: self.fill_example(False)),
            "anxious": self.button("불안 표현 추가", 883, 128, 142, lambda: self.fill_example(True)),
            "send": self.button("질문 보내기", 1050, 165, 148, self.send),
            "update": self.button("A03 기록 변경", 39, 645, 166, self.update_record),
            "approve": self.button("초안 승인", 1028, 644, 170, self.approve),
        }
        self.stage = "ready"
        self.mode = "연결하는 중"
        self.caption = "같은 과제에 질문하고, 조회와 승인까지의 흐름을 확인합니다."
        self.affect = "질문 입력 대기"
        self.rag = "검색 대기"
        self.mcp = "조회 대기"
        self.reply = "질문을 보내면 규정과 제출 기록을 확인한 답변이 여기에 표시됩니다."
        self.record_view = "현재 A03 미제출"
        self.previous = ""
        self.active = False
        self.changed = False
        self.waiting_for_approval = False
        self.draw()

    def n(self, value):
        return round(value * self.scale)

    def font(self, size, weight="normal"):
        return FONT, -max(10, self.n(size)), weight

    def button(self, text, x, y, width, command):
        widget = tk.Button(self.root, text=text, command=command, relief="flat", borderwidth=0,
                           font=self.font(15, "bold"), bg=ACCENT, fg="white",
                           activebackground="#12494f", activeforeground="white",
                           disabledforeground="#5b727e")
        widget.place(x=self.n(x), y=self.n(y), width=self.n(width), height=self.n(29 if y == 128 else 37))
        return widget

    def text(self, x, y, value, size, fg=INK, bold=False, width=None):
        options = {"width": self.n(width)} if width else {}
        self.canvas.create_text(self.n(x), self.n(y), text=value, anchor="nw", fill=fg,
                                font=self.font(size, "bold" if bold else "normal"), **options)

    def rect(self, x0, y0, x1, y1, fill=PAPER, outline=LINE):
        self.canvas.create_rectangle(*(self.n(value) for value in (x0, y0, x1, y1)),
                                     fill=fill, outline=outline)

    def draw(self):
        self.canvas.delete("all")
        self.rect(0, 0, 1240, 110, "#133449", "#133449")
        self.text(36, 17, "기말 프로젝트 · 가상 강의", 16, "#a6e1de", True)
        self.text(36, 44, "과제 제출 상태 안내 에이전트", 34, "#ffffff", True)
        self.text(929, 62, "시연 기준  12월 3일 20:00 KST", 16, "#d6e5eb")
        self.rect(25, 124, 1215, 223)
        self.text(39, 137, self.mode, 16, INK, True)
        self.rect(37, 164, 1032, 209, "#f4f8fa")
        self.rect(25, 238, 514, 628)
        self.rect(531, 238, 1215, 628)
        self.text(44, 252, "처리 과정", 22, INK, True)
        self.text(550, 252, "제출 상태 안내", 22, INK, True)
        self.text(44, 298, "1  감정·상황 분석", 17, ACCENT, True)
        self.text(44, 324, self.affect, 17, INK, width=445)
        self.text(44, 385, "2  문서 검색 · RAG", 17, ACCENT, True)
        self.text(44, 411, self.rag, 17, INK, width=445)
        self.text(44, 502, "3  시스템 조회 · MCP", 17, ACCENT, True)
        self.text(44, 528, self.mcp, 17, INK, width=445)
        self.text(550, 294, self.reply, 21, INK, width=642)
        if self.previous:
            self.rect(550, 502, 1198, 578, "#edf6f5", "#d5e8e5")
            self.text(565, 511, self.previous, 16, ACCENT, True, 615)
        approval_color = GOOD if self.stage == "approved" else SUB
        approval_text = {
            "ready": "4  승인 모사 · 입력 대기",
            "working": "4  승인 모사 · 초안 작성 중",
            "review": "4  LangGraph 중단 · 초안 승인 대기",
            "approved": "4  LangGraph 재개 · 승인 완료 모사",
            "handoff": "4  담당자 확인 안내 · 이관 모사",
        }[self.stage]
        self.text(550, 596, approval_text, 18, approval_color, True)
        self.text(221, 649, self.record_view, 16, ACCENT, True, 245)
        self.text(468, 649, self.caption, 16, SUB, False, 530)
        enabled = tk.NORMAL if self.ready and not self.active else tk.DISABLED
        for key in ("sample", "anxious", "send"):
            self.buttons[key].configure(state=enabled)
        self.tk_entry.configure(state=enabled)
        self.buttons["update"].configure(state=enabled if not self.changed else tk.DISABLED)
        self.buttons["approve"].configure(state=tk.NORMAL if self.waiting_for_approval else tk.DISABLED)
        self.root.update_idletasks()

    def emit(self, event, **payload):
        self.events.put((event, payload))

    async def backend(self):
        async with create_runtime(self.records, datetime.fromisoformat(DEMO_NOW), self.emit) as graph:
            self.events.put(("ready", {}))

            async def decide():
                return await asyncio.to_thread(self.decisions.get)

            while True:
                item = await asyncio.to_thread(self.actions.get)
                if item is None:
                    break
                result = await run_case(graph, item, decide, self.emit)
                self.events.put(("done", {"result": result}))

    def backend_thread(self):
        try:
            asyncio.run(self.backend())
        except Exception as exc:
            self.events.put(("error", {"message": f"{type(exc).__name__}: {exc}"}))

    def send(self):
        if self.active or not self.ready:
            return
        prompt = self.tk_entry.get().strip()
        if not prompt:
            return
        self.active = True
        self.stage = "working"
        self.affect, self.rag, self.mcp = "분석 중…", "검색 대기", "조회 대기"
        self.reply = "조회한 근거로 답변을 작성하고 있습니다."
        self.caption = "LangGraph에서 현재 질문을 처리하고 있습니다."
        self.draw()
        self.actions.put(prompt)

    def approve(self):
        if not self.waiting_for_approval:
            return
        self.waiting_for_approval = False
        self.draw()
        self.decisions.put("approve")

    def update_record(self):
        if not self.ready or self.active or self.changed:
            return
        self.changed = True
        self.data["A03"] = {"status":"submitted", "submitted_at":"2026-12-03T19:42:00+09:00",
                            "filename":"report_a03.pdf"}
        pending = self.records.with_suffix(".new")
        pending.write_text(json.dumps(self.data), encoding="utf-8")
        pending.replace(self.records)
        self.record_view = "A03 미제출 → 제출 완료"
        self.caption = "가상 기록 저장 완료 · 제출 시각 19:42 · report_a03.pdf"
        self.mode = "기록 변경 완료 · 같은 질문으로 다시 조회"
        self.show_previous()
        self.draw()

    def show_previous(self):
        if self.last_result:
            self.previous = "직전 답변\n" + self.last_result["reply"].splitlines()[0]

    def fill_example(self, anxious):
        if not self.ready or self.active:
            return
        self.tk_entry.delete(0, tk.END)
        self.tk_entry.insert(0, ANXIOUS if anxious else NEUTRAL)
        self.mode = "불안 표현 예시" if anxious else "기본 예시"
        self.show_previous()
        self.tk_entry.focus_set()
        self.draw()

    def poll(self):
        try:
            while True:
                event, payload = self.events.get_nowait()
                match event:
                    case "ready":
                        self.ready = True
                        self.mode = "학생 질문"
                        self.caption = "로컬 MCP 서버 연결 완료 · get_submission"
                    case "analysis":
                        self.affect = payload["emotion"] + " · " + payload["style"]
                    case "rag":
                        hits = payload["hits"]
                        self.rag = "\n".join(f"{hit['article']}조 · {hit['title']}" for hit in hits)
                        deadline = next((hit["text"] for hit in hits if "마감 시각" in hit["title"]), "")
                        self.rag += ("\n" + deadline) if deadline else ""
                        if not hits:
                            self.rag = "관련 규정을 찾지 못했습니다."
                    case "mcp":
                        result = payload["result"]
                        status = {"not_submitted": "미제출", "submitted": "제출 완료",
                                  "unavailable": "조회 오류", "not_found": "미등록 과제"}[result["status"]]
                        self.mcp = f"{payload['tool']}({result['assignment_id']}) → {status}"
                        if result.get("filename"):
                            timestamp = datetime.fromisoformat(result["submitted_at"]).strftime("%H:%M")
                            self.mcp += f"\n제출 {timestamp} · {result['filename']}"
                    case "write":
                        self.reply = payload["reply"]
                    case "interrupt":
                        self.waiting_for_approval = True
                        self.stage = "review"
                        self.caption = "응답 초안 확인 후 화면의 승인 버튼으로 재개합니다."
                    case "approval":
                        self.stage = "approved"
                        self.caption = "안내문 승인 완료 · 실제 제출 및 외부 발송 없음"
                    case "handoff":
                        self.stage = "handoff"
                        self.caption = "담당자 확인 안내 · 이관 모사"
                    case "done":
                        self.last_result = payload["result"]
                        self.reply = self.last_result["reply"]
                        if self.rag == "검색 대기":
                            self.rag = "검색 생략"
                        if self.mcp == "조회 대기":
                            self.mcp = "조회 생략"
                        self.active = False
                    case "error":
                        self.active = False
                        self.ready = False
                        self.caption = "실행 오류: " + payload["message"]
                self.draw()
        except queue.Empty:
            pass
        self.root.after(65, self.poll)

    def start(self):
        self.worker = threading.Thread(target=self.backend_thread, daemon=True)
        self.worker.start()
        self.root.after(100, self.poll)
        self.root.mainloop()

    def close(self):
        self.actions.put(None)
        self.decisions.put("pause")
        self.root.destroy()
        self.worker.join(timeout=8)
        self.temp.cleanup()


if __name__ == "__main__":
    DemoApp().start()
