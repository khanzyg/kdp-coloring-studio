# /exec 단건 지시 실시간 표시 수정 (2026-12-10 KST · 클로드)

읽은 스킬: 없음(저장소 AGENTS.md·scripts/office_ui/README 규칙만 따름). 실제 모델: claude-fable-5-2.

## 원인
- `POST /exec` 는 `project_id` 를 생략할 수 있고 그때 작업의 `project_id` 가 빈 문자열로 저장된다.
- `/api/live` 목록 필터가 `project_id` 완전 일치라, 기본 프로젝트 id 를 보내는 화면에서는 그 작업이 목록·상세·중지 대상에서 모두 빠졌다.
- 화면에는 작업별 카드·작업별 중지가 없었다.

## 한 일
- `scripts/pc_office_server.py`: 소속 없는 작업을 기본 프로젝트 소속으로 취급(`JobStore._in_project`), `/api/live`·`/jobs` 목록·최신 작업·`job_id` 지정 조회에 적용. `jobs[]` 에 `outcome`·`finished_at`·`agent_names`·`agents`·`error` 추가(기존 13칸 유지).
- `scripts/office_ui/`(panel.html·core.js·live.js·panel.js·wire.js·base.css) → `scripts/pc_office_ui.html` 재조립: 작업 카드(담당 AI·안건·배지·mm:ss 경과·펄스·카드별 중지·완료/실패/중지됨·결과 펼침).
- 카드 중지의 1회 확인은 팝업 대신 "한 번 더 눌러 중지"(기존 계약 테스트가 화면의 `confirm(` 를 금지).
- `scripts/test_office_bridge.py`: 회귀 테스트 1개 추가.

## 검사 결과
- `python -m unittest discover -s tests` → 78개 통과.
- `python -m unittest discover -s scripts -p "test_office_*.py"` → 155개 중 오류 2개. 둘 다 `test_office_ui_build` 이며 수정 전(154개 중 2개)에도 같은 오류 — 이 PC 의 Python 3.12 가 `Path.read_text(newline=)` 를 모름(3.13+ 필요). 이번 변경과 무관.
- 8799 테스트 서버 + Playwright: 회의 1건·단건 1건 동시 표시, 경과 01:34→01:36 증가, 두 번 눌러 중지 → `중지됨`·버튼 사라짐, 1024·390 폭 가로 스크롤 없음, 페이지 오류 0.
- 스크린샷: `exec-live-01-running.png`, `exec-live-01b-cards-closeup.png`, `exec-live-02-stopped.png` (이 폴더).

## 못 한 것 / 주의
- 실행 중인 8765 브리지는 건드리지 않았다. **브리지를 재시작해야 적용된다.**
- 실제 CLI 를 돌린 `/exec` 종단 검증은 하지 않았다(작업 저장소에 직접 만든 작업으로 확인).
- 단건 지시의 상단 진행 막대는 여전히 0%→100% 두 단계다.
