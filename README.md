# 과제 제출 상태 안내 인지감성 에이전트

가상 강의의 과제 제출 기록과 강의 규정을 함께 확인하는 Python 기말 프로젝트입니다. 수업의 `ch9_starter/project.py`에서 사용한 분석 → 조사 → 답변 → 승인 흐름과 이관 분기를 과제 제출 도메인에 적용했습니다.

## 설치와 실행

Python 3.12에서 검증했습니다.

PowerShell에서 저장소의 최상위 폴더를 연 뒤 아래 명령을 실행합니다. 설치 이후의 실행 명령도 같은 `소스코드` 폴더에서 실행합니다.

```powershell
cd "소스코드"
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -X utf8 project.py --case neutral
```

초안과 중단 이벤트가 보이면 `approve` 또는 `reject`를 입력합니다. `pause`는 중단 지점까지만 확인하고 종료합니다. `--decision approve`로 같은 승인을 자동 재현할 수 있습니다.

```powershell
.\.venv\Scripts\python.exe -X utf8 project.py --case anxious --decision approve
.\.venv\Scripts\python.exe -X utf8 project.py --case handoff
.\.venv\Scripts\python.exe -X utf8 project.py --message "A01 과제 제출됐나요? 다시 제출할 수 있나요?"
.\.venv\Scripts\python.exe -X utf8 verify.py
```

`verify.py`는 임시 사본의 A03 상태를 미제출에서 제출 완료로 바꾼 뒤 같은 MCP 서버와 동일한 질문을 사용해 비교합니다. 저장소의 원본 데이터는 건드리지 않습니다. 중립·불안 비교, 정정 이관, 반려, 번호 누락, 미등록 과제, 오류, 마감 경과도 실행합니다.

## 데모 화면 실행

Windows Python의 Tkinter로 제출 영상과 같은 흐름을 확인할 수 있습니다.

```powershell
.\.venv\Scripts\python.exe -X utf8 demo_app.py
```

1. **기본 예시 → 질문 보내기 → 초안 승인**을 실행합니다.
2. **불안 표현 추가 → 질문 보내기 → 초안 승인**으로 같은 조회 사실과 달라진 안내를 확인합니다.
3. **A03 기록 변경 → 기본 예시 → 질문 보내기 → 초안 승인**을 실행합니다. 임시 기록의 제출 상태와 응답이 함께 바뀝니다. 창을 다시 열면 초기 기록으로 시작합니다.

실제 시연 화면은 [불안 표현을 반영한 답변과 승인](screenshots/01-affect-approval.png), [기록 변경 후 조회 결과](screenshots/02-updated-record.png)에서 확인할 수 있습니다.

## 구성

- `project.py`의 조사 단계는 질문에 맞춰 문서·시스템 워커를 호출합니다. LangGraph `interrupt`가 응답 초안에서 멈추고 `Command(resume=...)`로 승인 모사를 기록합니다.
- `rag_tools.py`는 가상 강의 규정의 조항을 단어와 문자 2-그램 TF-IDF로 표현하고, 코사인 유사도 상위 조항을 답변 근거로 전달합니다.
- `mcp_server.py`는 별도 로컬 프로세스에서 MCP stdio로 읽기 전용 `get_submission` 도구를 제공합니다. 호출할 때마다 기록 파일을 다시 읽습니다.
- `affect.py`는 텍스트의 명시적 단서와 소규모 예문을 비교해 불안·중립·불확실을 추정합니다. `project.py`의 답변 작성 단계가 불안 인정과 단계 안내를 적용합니다. 제출 상태와 재제출 판단은 별도의 조회 근거로 계산합니다.
- 승인·반려와 담당자 이관은 모사입니다. 강의·첨부 파일·제출 기록은 합성 데이터입니다. 실행 로그는 사용자가 입력한 문자열을 표시하므로 시연에는 가상 질문만 사용합니다.

기본 실행에는 외부 모델이나 API 키가 필요 없습니다. 선택적으로 `requirements-gemini.txt`를 설치하고 환경 변수 `GOOGLE_API_KEY` 또는 `GEMINI_API_KEY`를 설정한 뒤, 계정에서 사용할 수 있는 모델을 `--gemini-model`로 전달하면 감정 단서 확인에만 Gemini를 사용할 수 있습니다. 배포 검증은 기본 로컬 모드 기준입니다.
