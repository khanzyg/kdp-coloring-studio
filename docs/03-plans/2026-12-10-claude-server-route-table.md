# 서버 경로 처리 기능별 분리 — 설계안과 1단계 변경안

- 작성: 클로드 (2026-12-10, 한국 시간 오후 1시경)
- 대상: `scripts/pc_office_server.py` (v2.5.1, 3,467줄)
- 원칙: 표준 라이브러리만 사용, 기존 동작 100% 유지, 실제 코드 반영은 사용자 승인 후

## 1. 지금 구조의 문제

`BridgeHandler._dispatch` 한 함수(약 100줄)에 경로 25개(메서드별)가 if/elif로 이어져 있습니다.

- 새 경로를 넣으려면 GET 묶음과 POST 묶음 중 맞는 곳을 찾아 끼워 넣어야 하고, 순서를 틀리면 다른 경로에 먹힙니다.
- 어떤 경로가 토큰 없이 열려 있는지, 로컬 전용인지 한눈에 안 보입니다.
- 일부 처리(목록 조회 5개)는 `_dispatch` 안에 바로 적혀 있어서 따로 테스트하기 어렵습니다.
- 처리 함수 40여 개가 `BridgeHandler` 한 클래스(약 1,100줄)에 섞여 있습니다.
- 발견: `GET /` 토큰 뒤의 `_info_payload` 분기는 화면(`/`)이 먼저 잡기 때문에 절대 실행되지 않는 죽은 코드입니다. 1단계에서는 동작을 바꾸지 않으려고 그대로 두었습니다.

## 2. 경로 지도 (기능 6묶음)

| 묶음 | 경로 |
|---|---|
| system (공개) | GET/POST `/health`, `/favicon.ico` |
| ui (공개) | GET/POST `/`, `/index.html` |
| jobs | GET `/jobs`, `/jobs/<id>`, `/api/live` · POST `/run`, `/exec`, `/api/local-run`, `/jobs/<id>/cancel`, `/api/local-cancel` |
| projects | GET `/api/projects`, `/api/projects/<id>/context` · POST `/api/projects` |
| inbox | GET `/api/inbox`, `/api/inbox/file/<name>` · POST `/api/inbox`, `/api/inbox/ack`, `/api/mungchi-reply` |
| settings (로컬 전용) | GET/POST `/api/ngrok-config`, `/api/desk-relay-config` · POST `/api/self-update` |

## 3. 단계별 계획

### 1단계 (이번 변경안, 위험 낮음): if/elif → 경로표

- 새 파일 `scripts/office_routes.py`: `Route(방법, 매칭방식, 패턴, 처리함수, 묶음, 공개여부, 쿼리전달)` 한 줄이 경로 하나. 매칭 방식은 기존과 똑같이 `exact` / `prefix`(/jobs/<id>) / `wrap`(/jobs/<id>/cancel) 세 가지.
- `_dispatch`는 출처 검사 → 경로표 조회 → 토큰 검사 → 처리 함수 호출만 합니다(약 100줄 → 약 15줄).
- `_dispatch` 안에 있던 인라인 처리 5개는 `route_jobs_list`, `route_live`, `route_projects_list`, `route_inbox_list` 등 작은 메서드로 꺼냈습니다(내용은 한 글자도 안 바꿈).
- 처리 함수 본문과 보안 규칙(출처 게이트, 토큰, 로컬 전용, 인증 실패 제한)은 손대지 않았습니다.
- 새 테스트 `scripts/test_office_routes.py` 6개: 경로 인자, 메서드 불일치 404, `/jobs/cancel` 같은 겹침 경계, 표의 모든 처리 함수가 실제로 있는지 확인.

### 2단계 (다음 승인 때): 처리 함수를 기능별 파일로 이동

```
scripts/
  pc_office_server.py      # 서버 시작, JobStore, ProjectRegistry, 공용 함수 (그대로)
  office_routes.py         # 1단계 경로표
  office_http.py           # 응답·본문 읽기·인증 (_send_json, _read_json, _require_token …)
  office_handlers_jobs.py      # run / exec / local-run / cancel / jobs 조회
  office_handlers_projects.py  # 프로젝트 목록·등록·맥락
  office_handlers_inbox.py     # 받은편지함·첨부·뭉치 답장
  office_handlers_settings.py  # ngrok·데스크 릴레이·자체 업데이트
```

- 각 파일은 믹스인 클래스 하나를 두고 `class BridgeHandler(JobsMixin, ProjectsMixin, InboxMixin, SettingsMixin, HttpMixin, BaseHTTPRequestHandler)`로 합칩니다. 외부 패키지 없음.
- 주의할 점: 테스트가 `pc_office_server.REPO_ROOT`, `pc_office_server.self_update` 등을 바꿔치기(mock)합니다. 또 서버는 `python pc_office_server.py`로 직접 실행되어 모듈 이름이 `__main__`이 됩니다. 그래서 믹스인 파일이 `import pc_office_server`를 하면 사본이 두 개 생겨 설정이 어긋납니다.
- 해결: 믹스인은 공용 함수·상수를 `self.core.REPO_ROOT`처럼 부르고, `pc_office_server.py`에서 `BridgeHandler.core = sys.modules[__name__]` 한 줄로 연결합니다. 이렇게 하면 직접 실행·테스트 모두 같은 모듈을 보게 됩니다.
- 한 번에 한 묶음씩 옮기고, 묶음마다 전체 테스트를 돌립니다. 순서 제안: settings → inbox → projects → jobs(가장 큼).

### 3단계 (선택)

- 죽은 `GET /` 정보 분기 정리 또는 `/api/info`로 이동.
- 메서드만 틀린 요청에 404 대신 405 응답.
- 경로표를 `/health`나 점검 화면에 노출해 지원 경로 목록을 자동 표시.

## 4. 1단계 검증 결과 (임시 사본과 저장소 브랜치 양쪽에서 실행)

- 기존 테스트: `test_office_bridge` 57개, `test_office_hardening` 16개, `test_office_reliability` 9개, `test_self_update` 19개, `test_desktop_stage` 22개 모두 통과. 변경 전과 결과 동일.
- 저장소 브랜치에서는 `test_ngrok_tunnel` 40개 포함 scripts 아래 테스트 11종 모두 통과(업로드 사본에서 난 1개 오류는 `.gitignore`가 빠져서였음).
- 새 테스트 `test_office_routes` 6개 통과.
- 구버전과 새버전 서버를 동시에 띄우고 같은 요청 68건(경로 34개 × 로컬헤더 있음/없음)을 보내 상태코드와 오류 코드를 비교: 차이 0건.
- 줄바꿈은 원본과 같은 CRLF 유지. 패치는 원본 사본에 깨끗하게 적용됨을 확인.

## 5. 산출물

- 변경 파일: `scripts/office_routes.py`(새), `scripts/test_office_routes.py`(새), `scripts/pc_office_server.py`(분기 교체)

## 6. 추가 조건 반영 (2026-12-10 사용자 요청)

### 하위 호환성 약속
- `/health`, `/run`, `/exec`, `/jobs`, `/jobs/<id>`, `/jobs/<id>/cancel`, `/api/inbox` 등 기존 경로의 주소, 메서드, 응답 형태, 상태코드, 오류 코드는 그대로 둡니다. 1단계에서 구·신 서버 비교 68건 차이 0으로 확인했습니다.
- 기존 테스트는 고치지 않고 100% 통과를 반영 조건으로 둡니다. 새 테스트는 추가만 합니다.
- 경로표는 기존 경로 줄을 지우거나 순서를 바꾸지 않고, 새 기능은 표 끝에 줄을 더하는 방식으로만 늘립니다.

### 외부 AI 참여 확장을 받을 자리 (구현은 별도 스레드 "외부 AI 사무실 참여 확장하기")
- `Route`에 `min_role` 칸을 하나 더 두면 권한 등급을 표에서 바로 관리할 수 있습니다. 예: `/health`는 공개, `/jobs`·`/api/live`·보드 읽기는 `read`, `/run`은 `council`, `/exec`·`/api/local-run`은 `exec`, 설정 경로는 `local`(PC 전용 유지).
- `_dispatch`의 토큰 검사 한 곳(`_require_token`)이 "누가 불렀는지(caller)"를 돌려주게 바꾸면, 경로표의 `min_role`과 비교하는 검사도 그 자리 한 곳에서 끝납니다. 기존 단일 토큰은 `caller_id="mungchi"`, 등급 `exec`로 간주해 지금 동작을 유지합니다.
- 공유 안건·메시지 보드 API는 경로표에 `board` 묶음(예: GET/POST `/api/board`, `/api/board/<id>/messages`)을 새로 추가하고, 2단계 구조에서는 `office_handlers_board.py` 파일 하나로 들어갑니다.
- 작업 기록에 호출자를 남기는 일은 `_start_job` 한 곳에서 `caller_id`를 job에 붙이면 상태판(`/api/live`)과 작업 로그에 함께 실립니다.
