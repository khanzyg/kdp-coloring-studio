---
date: 2026-12-04
agent: mungchi
topic: PC용 협업 사무실 브리지 서버 (원클릭 실행 + PC 대시보드 + 양방향 채팅)
status: proposed
sources:
  - scripts/pc_office_server.py
  - scripts/pc_office_ui.html
  - scripts/launch_office.py
  - scripts/start_office_bridge.bat
  - scripts/start_office_bridge.sh
  - scripts/local_council.py
  - docs/03-plans/2026-12-04-mungchi-pc-local-workflow.md
---

## 결론 (3줄 이내)

1. PC에서 **`실행하기_start_office.bat` 한 번** 누르면 서버·클라우드플레어 터널·대시보드가 한꺼번에 뜨고, 화면에 뜬 `주소`와 `토큰` 두 줄만 뭉치에게 주면 끝이다.
2. 그 뒤로는 뭉치가 MC가 되어 외부(HTTPS 443)에서 `POST /run` 을 던지고, 이 PC에 로그인된 4대장 CLI가 **오픈라우터 과금 0원**으로 돌아 답을 돌려준다.
3. PC 화면에는 5인 캐릭터가 사는 2.5D 사무실 대시보드가 떠서, 회의가 시작되면 캐릭터들이 중앙 테이블로 뛰어가 일하고, 오른쪽 패널에서 바로 지시·메모·회의록 복사까지 된다.

---

## 0. 왜 이게 필요한가

- `scripts/local_council.py` 는 PC에서 4대장 CLI를 병렬로 돌지만 **PC 앞에 앉아 있어야** 한다.
- 뭉치(클라우드에서 도는 메인 AI)는 클라우드플레어 터널의 **100초 요청 타임아웃**을 넘길 수 없다.
- 그래서 이 브리지는 **비동기 작업 큐**다: `POST /run` 은 즉시 `202 + job_id` 로 끝나고, 실제 CLI 실행은 PC의 백그라운드 스레드가 맡는다. 뭉치는 `GET /jobs/<id>` 로 폴링한다.

```
[뭉치] --HTTPS--> [*.trycloudflare.com] --> [cloudflared] --> [127.0.0.1:8765 pc_office_server.py]
                                                                     |
                                                          (백그라운드 병렬 실행)
                                                     codex / claude / gemini / grok CLI
```

---

## 1. 3단계 초간단 실행법

### ① 코드 받기 (한 번만)

```bash
git switch main && git pull
# 또는 zip 번들(mungchi-pc-office-full.zip)을 풀기만 해도 됩니다.
```

### ② 실행

| OS | 실행 |
| --- | --- |
| Windows | `실행하기_start_office.bat` 더블클릭 (또는 `start_office.bat` / `scripts\start_office_bridge.bat`) |
| macOS / Linux | `bash scripts/start_office_bridge.sh` (또는 `python3 scripts/launch_office.py`) |

> **2026-12-04 수정 — 더블클릭하면 검은 창이 바로 닫히던 문제**
> 원인은 `.bat` 이 UTF-8 한글 + LF 줄바꿈으로 저장돼 `cmd.exe` 가 `if (...)` 블록 안의 한글·괄호를 잘못 파싱한 것이었다.
> 이제 `.bat` 은 **순수 ASCII + CRLF** 래퍼일 뿐이고, 실제 동작은 전부 `scripts/launch_office.py`(파이썬 3.9+ 표준 라이브러리)가 맡는다.
> 그래서 어떤 경우에도 창이 저절로 닫히지 않고, 오류는 화면에 그대로 남는다.

스크립트가 알아서 하는 일:

1. `python`(또는 `py -3`) 확인 — 없으면 설치 안내
2. `scripts/pc_office_server.py` 기동 (기본 포트 **8765**)
3. 터널을 **ngrok 고정 도메인 → cloudflared → `ssh -R`(localhost.run)** 순서로 시도
   - `.office_ngrok.json`(또는 `NGROK_DOMAIN`)이 있으면 **ngrok 을 최우선**으로 쓴다 → 주소 고정
   - cloudflared 가 `invalid UUID length: 0` 로 죽거나 15초 안에 주소를 못 주면 기본 ssh 로 자동 폴백
     (`-R 80:127.0.0.1:<포트>` — `localhost` 가 IPv6 ::1 로 풀려 502 나던 문제 회피)
4. 공개 주소를 `.office_bridge.tunnel` 에 기록
5. 1~2초 뒤 **기본 브라우저로 `http://localhost:8765` 자동 오픈**
6. 화면에 아래 두 줄을 크게 출력

```
   주소 : https://sunny-cat-1234.trycloudflare.com
   토큰 : Xk3pQ7rT9vWz...
```

### ②-b ngrok 무료 고정 도메인 (선택 · 1회 설정)

quick tunnel 주소가 매번 바뀌는 것이 불편해 2026-12-04 추가했다.

1. ngrok 가입 후 무료 도메인 1개(`xxx.ngrok-free.app`)와 authtoken 확보
2. 저장소 루트 `.office_ngrok.json` (0600, **gitignore**) 또는 환경변수

```json
{"domain": "xxx.ngrok-free.app", "authtoken": "NGROK_AUTHTOKEN"}
```

3. 실행 명령: `ngrok http 127.0.0.1:8765 --url=https://xxx.ngrok-free.app --log=stdout`
   (v3.5+ 는 `--url`, 그 이전은 `--domain`. authtoken 은 `ngrok config add-authtoken` + `NGROK_AUTHTOKEN` env 로 넘긴다)
4. 대시보드에서도 저장: `POST /api/ngrok-config` `{"domain", "authtoken"}` — **PC 로컬 전용**(터널 요청 403),
   응답에는 토큰을 되돌려주지 않는다. `GET /api/ngrok-config` 는 도메인·토큰 유무만 보여 준다.

ngrok 이 없으면 `winget install -e --id ngrok.ngrok` / `brew install ngrok/ngrok/ngrok` 안내만 하고 cloudflared 로 넘어간다.

> 무료 플랜 안내 페이지: ngrok free 는 **브라우저 User-Agent 가 붙은 GET** 앞에 한 번 `ERR_NGROK_6024`
> ("You are about to visit…") 를 띄운다. Visit 을 누르면 그 브라우저에서 7일간 억제된다.
> 뭉치의 API 호출(비브라우저 클라이언트)과 `POST` 요청은 해당되지 않아 회의 진행에는 영향이 없다.
> (`GET` 을 브라우저 JS 로 부를 때는 `ngrok-skip-browser-warning` 헤더가 필요하다)

### ③ 뭉치 채팅창에 두 줄 붙여넣기 (한 번만)

그 뒤에는 아무 말이나 하면 된다: "4대장 회의 돌려", "표지 카피 3안 비교해 줘".
뭉치가 MC로서 그 주소로 `POST /run` 을 호출하고, 답을 받아 정리해 준다.

> 포트를 바꾸고 싶으면 `start_office_bridge.bat 8766` / `bash scripts/start_office_bridge.sh 8766`.

---

## 2. PC 대시보드 (`http://localhost:8765/`)

로컬 브라우저에서 열면 **토큰 입력 없이** 바로 쓸 수 있는 컨트롤 룸이 뜬다.

| 영역 | 내용 |
| --- | --- |
| 무대 | 2.5D 스튜디오 — 창밖 하늘·구름, 네온 사인(`MUNGCHI OFFICE`), 5개 부스(뭉치 MC + 4대장), 중앙 라운지 테이블, 커피 바·정수기·복사기·화분·폴라로이드 |
| 캐릭터 | 뭉치(하늘색 ㅁ배지+MC 헤드셋) · 코덱스(민트 후드+동글 안경) · 클로드(오렌지 베레모+머그) · 제미나이(별핀+태블릿) · 그록(네온 선글라스+번개) |
| 모션 | idle(숨쉬기·눈 깜빡임·커피 홀짝) → running(총총총 달려가기) → working(타자 파닥파닥·화면 불빛·땀방울·생각 구름) → done(만세 점프·폭죽·링 이펙트) |
| 상단 바 | 터널 URL·토큰 **원클릭 복사**, 연결 상태, 소리 토글 |
| 회의 카드 | 안건·소요 시간·응답 수, **📋 회의록 복사**, **📁 저장 상태** |
| 답변/타임라인 | 에이전트별 답변 전문(펼치기), 실시간 이벤트 로그 |
| 채팅 | 에이전트 선택 칩, 빠른 프리셋, 🚀 바로 지시 / 💬 뭉치에게 메모, 입력창 |

### 실시간 연동

- 대시보드는 `GET /api/live` 를 **1초마다** 폴링한다.
- 뭉치가 외부에서 `/run` 을 호출하는 순간, PC 화면의 캐릭터들이 **실제로 뛰어가서 일하고** 답변 말풍선을 띄운다.
- 소리는 **답변 도착 1음 + 회의 끝 2음**만 낸다(2026-12-04 V2에서 110ms 반복 타자음 폐기 — 같은 소리가 계속 나 시끄럽다는 지적). 🔇 버튼으로 끌 수 있다.

### 채팅 2모드

| 모드 | 동작 |
| --- | --- |
| 🚀 4대장에게 바로 지시 | `POST /api/local-run` → PC에서 즉시 CLI 실행(선택한 에이전트만) |
| 💬 뭉치에게 메모 | `POST /api/inbox` → 저장 + "⏳ 대기 중" 표시, 뭉치가 `ack` 하면 "✅ 뭉치가 읽어감" |

- 뭉치는 `POST /api/mungchi-reply` 로 **PC 화면 채팅창에 말풍선을 띄울 수 있다** (1초 폴링으로 실시간 표시).
- 에이전트 선택 칩으로 1~4명만 골라 호출할 수 있다.
- 빠른 프리셋 3종: `🎨 시범 도안 점검` · `💡 4대장 브레인스토밍` · `📝 코드/문서 리뷰`.
- 타임라인·회의 카드의 **📋 마크다운 복사** 버튼은 회의록 전문을 클립보드로 넘긴다.

---

## 3. API (뭉치·외부 호출용)

인증: `Authorization: Bearer <토큰>` — `/health` 와 대시보드 HTML 만 예외.

| 메서드 · 경로 | 설명 |
| --- | --- |
| `GET /health` | 서버 상태 + 4개 CLI 설치 여부·버전 (토큰 불필요, 60초 캐시) |
| `GET /` | PC 대시보드 (로컬 브라우저용) |
| `POST /run` | 4대장 회의 시작 → `202 {job_id, poll}` |
| `GET /jobs/<job_id>` | 상태(`running`/`done`), 에이전트별 `pending`/`running`/`ok`/`error`/`timeout`, 답변 전문, 소요 시간, 회의록 |
| `GET /jobs` | 최근 작업 목록 |
| `POST /exec` | 특정 CLI 1명에게 단일 **실행** 지시 — 파일 쓰기·셸(node/Playwright) 권한 열림(2026-12-09) |
| `GET /api/live` | 대시보드용 실시간 상태 |
| `GET /api/inbox?unread=1` | PC에서 남긴 메모 목록 |
| `POST /api/inbox/ack` | 읽음 처리 (`{"all":true}` 또는 `{"ids":["msg_..."]}`) |
| `POST /api/mungchi-reply` | PC 채팅창에 뭉치 답장 말풍선 |
| `POST /api/local-run` | 로컬 UI 전용 즉시 실행 (외부는 토큰 필요) |
| `POST /api/inbox` | 메모 저장 (+ 이미지 첨부: JSON base64 또는 multipart) |
| `GET /api/inbox/file/<name>` | 첨부 이미지 내려받기 (토큰 또는 로컬) |
| `GET /api/projects` | 등록된 프로젝트 목록(원격에는 경로 숨김) |
| `POST /api/projects` | 프로젝트 등록 — **PC 로컬 전용** |
| `GET /api/projects/<id>/context?dry=1` | 이번 회의에 붙는 자료 미리보기(`full=1` 이면 본문 포함) |

### 예시 (뭉치가 쓰는 순서)

```bash
BASE=https://sunny-cat-1234.trycloudflare.com
TOKEN=Xk3pQ7rT9vWz...

curl -s $BASE/health | jq .clis

JOB=$(curl -s -X POST $BASE/run \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"topic":"2권 표지 카피 3안 비교","agents":["codex","claude","gemini","grok"],"timeout":180}' \
  | jq -r .job_id)

curl -s $BASE/jobs/$JOB -H "Authorization: Bearer $TOKEN" | jq '{status, agents, minutes}'
# status == "done" 이면 answers 에 네 명의 답변 전문이 들어 있다.
```

`POST /run` 본문:

```json
{
  "topic": "검토할 안건 (필수)",
  "context": "참고 자료 텍스트 (선택 — 생략하면 프로젝트 자료를 자동으로 붙인다)",
  "project_id": "kdp-coloring-studio (선택 — 생략하면 기본 프로젝트)",
  "attach_context": true,
  "agents": ["codex", "claude", "gemini", "grok"],
  "timeout": 180
}
```

- `agents` 생략 시 4명 전부. `"codex,claude"` 같은 문자열도 허용.
- `timeout` 은 5~900초(기본 180).
- `context` 를 주지 않고 `attach_context` 가 `true`(기본)이면 서버가 그 프로젝트의 AGENTS.md·최근 커밋·git status·(설정 시) 열린 이슈를 **회의 시작 순간에** 모아 붙인다. 응답의 `context_chars`·`context_digest` 로 몇 자가 붙었는지 확인할 수 있다.
- `cwd` 와 회의록 저장 폴더는 그 프로젝트의 루트를 따른다.
- `POST /exec`: `{"agent":"codex","prompt":"...","timeout":120,"project_id":"(선택)"}`
  · 실행 위임이므로 회의와 달리 도구 권한이 열린다 — 코덱스 `--sandbox danger-full-access`,
    클로드·제미나이 `--dangerously-skip-permissions`, 그록은 ACP `terminal/*` 허용.
    무엇이 붙었는지는 응답의 `permissions`·`exec_flags` 와 `/health` 의 `exec_permissions` 로 확인한다.
    회의(`/run`)와 `/api/local-run` 은 읽기전용 그대로다. (`docs/04-decisions/2026-12-09-exec-run-permissions.md`)

---

## 4. 보안 모델 (읽어 두세요)

| 항목 | 처리 |
| --- | --- |
| 토큰 | 시작할 때 `secrets.token_urlsafe(24)` 로 새로 생성, 콘솔·`--token`·`OFFICE_BRIDGE_TOKEN` 으로 지정 가능. 비교는 `hmac.compare_digest` |
| 토큰 저장 | `--token-file`(기본 `.office_bridge.token`, 0600)에 적어 런처가 화면에 같이 띄울 때만 사용. 서버 종료 시 삭제 |
| 임의 명령 | **절대 금지.** `local_council.CLI_PRESETS` 의 4개 AI CLI 비대화형 호출만 실행한다. `agent` 값은 화이트리스트로 검증 |
| 로컬 예외 | `127.0.0.1` + `Host: localhost/127.0.0.1` + `CF-Connecting-IP`·`X-Forwarded-For` 같은 프록시 헤더가 **없을 때만** 로컬로 인정. 터널로 들어온 요청은 무조건 토큰 필요 |
| 토큰 무차별 대입 | 같은 IP 60초에 20회 실패하면 `429` |
| 본문 크기 | 1MB 제한, 안건 8,000자·참고자료 120,000자·프롬프트 200,000자 제한 |
| 동시 실행 | 최대 4개 작업, 초과 시 `429` + `Retry-After` |
| 비밀 노출 | `/api/live`·로그·`/health` 에 토큰을 싣지 않는다. 외부에서 받은 대시보드 HTML 에는 토큰을 주입하지 않는다(`local:false`) |

> ⚠️ **Cloudflare 무료 퀵 터널(`trycloudflare.com`)은 주소를 아는 사람이면 누구나 접속을 시도할 수 있다.**
> 토큰이 유일한 방어선이므로 (1) 채팅·화면공유에 토큰을 노출하지 말고 (2) 필요 없을 때는 창을 닫아 서버를 끄세요.
> 고정 도메인·Access 정책이 필요하면 Cloudflare 계정에 Named Tunnel + Access 를 붙이면 된다(차기 과제).

`--host 0.0.0.0` 으로 열면 같은 와이파이에서도 접속할 수 있지만, 기본값은 `127.0.0.1` 이다.

---

## 5. 회의록 자동 저장

- 회의가 끝나면 `docs/01-meeting-notes/YYYY-MM-DD-mungchi-<슬러그>-council.md` 에 자동 저장된다(`local_council.write_minutes` 재사용).
- 대시보드 회의 카드에 `📁 저장됨` 배지, 타임라인에 파일명이 남는다.
- `📋 회의록 복사` 는 `GET /jobs/<id>` 의 `minutes.markdown` 을 클립보드로 넘긴다.
- 저장을 끄려면 `--no-minutes`.

---

## 6. 자주 나는 문제

| 증상 | 원인 / 해결 |
| --- | --- |
| `401 unauthorized` | 토큰 오타. 대시보드 상단 `Token → 복사` 로 다시 복사 |
| 브라우저에 대시보드가 안 뜸 | 서버 로그 `.office_bridge_server.log` 확인. 포트 충돌이면 `--port 8766` |
| 더블클릭했더니 창이 바로 닫힘 | (2026-12-04 수정) `실행하기_start_office.bat` 을 새 버전으로 교체. 그래도 닫히면 `cmd` 창에서 `scripts\start_office_bridge.bat` 을 직접 실행해 오류 문구 확인 |
| `cloudflared` 설치 실패 | `winget install -e --id Cloudflare.cloudflared` / `brew install cloudflared` 수동 실행 |
| 터널 주소가 안 뜸 | `.office_bridge_tunnel.log` 확인. 사내망이 443 아웃바운드를 막으면 터널 불가 |
| `invalid UUID length: 0` | cloudflared 쪽 설정 오류 — 새 버전은 ssh 폴백을 자동 시도. ngrok 고정 도메인을 설정하면 발생하지 않음 |
| 주소가 매번 바뀜 | `.office_ngrok.json`(또는 `NGROK_DOMAIN`) 1회 설정 → ngrok 고정 도메인 |
| CLI 가 `없음` | 터미널에서 `codex --version` 등으로 설치·로그인 확인. npm 전역 경로가 PATH 에 있는지 |
| 답변이 `TIMEOUT` | `timeout` 을 늘리거나 `agents` 를 줄이기. 클로드·코덱스는 첫 호출이 느릴 수 있음 |
| 회의록이 안 쌓임 | `docs/01-meeting-notes/` 쓰기 권한 확인. `--no-minutes` 로 꺼져 있지 않은지 |
| 캐릭터가 안 움직임 | `/api/live` 가 401 이면 원격 접속으로 판정된 것. `localhost` 로 열었는지 확인 |

---

## 7. 확인한 것 / 확인 필요

- `[확인]` `python3 -m py_compile scripts/pc_office_server.py` 통과 (Python 3.12, 표준 라이브러리만).
- `[확인]` 더미 CLI 4종으로 실제 HTTP E2E **50/50 통과** — `/health`, 토큰 401(외부 Host), `POST /run` 202 → `/jobs` 폴링, `ok`/`timeout`/`error` 상태 구분, `POST /exec`, 화이트리스트 거부(400), 로컬/외부 판정, `/api/local-run`, `/api/inbox`·`ack`·`mungchi-reply`, `/api/live` 토큰 미노출, 회의록 자동 저장, 종료 시 토큰 파일 삭제.
- `[확인]` 헤드리스 Chromium **1440×900** 으로 대시보드 idle·working·done·타임라인·메모 상태를 촬영해 겹침/잘림 없음 확인(JS 콘솔 에러 0).
- `[확인]` 2026-12-04 `scripts/launch_office.py` E2E — 실제 `pc_office_server.py` 기동 + 더미 cloudflared 로 토큰 파일·터널 주소 추출·배너·종료 정리(포트 회수)까지 통과. 포트 충돌 시 서버 로그를 보여 주고 exit 1(창 유지), cloudflared 없음 시 수동 설치 안내로 계속 진행.
- `[확인]` Ctrl+C(SIGINT) 종료 시 `[stop]` → 서버 포트 회수·토큰/터널 파일 삭제·exit 0. 창 X 닫기는 윈도우 콘솔 핸들러(`SetConsoleCtrlHandler`)로 같은 정리를 하도록 넣었으나 실기 검증 전.
- `[확인]` `.bat` 3종(`scripts/start_office_bridge.bat`, `실행하기_start_office.bat`, `start_office.bat`)이 바이트 단위 순수 ASCII + CRLF(`0d 0a`)임을 검사.
- `확인 필요` 실제 Windows 10/11 실기에서 `winget` 자동 설치와 `chcp 65001` 한글 콘솔 표시 — 리눅스 E2E 만 돌린 상태다.
- `확인 필요` 각 CLI 의 실제 출력 형식·소요 시간(그록 `--output-format plain` 등) — 다르면 `council.config.json` 으로 보정.
- `확인 필요` Cloudflare 퀵 터널의 실제 지연·100초 타임아웃 동작 — 비동기 큐라 영향은 없지만 실측은 아직.

## 8. V2 1단계 — 프로젝트·이미지·버그 10건 (2026-12-04)

4대장 V2 분석(`handoffs/🏢-pc-사무실-v2-리모델링-4대장-회의/v2-리모델링-종합안.md`) 1주차 범위를 반영했다.

### 프로젝트

- `.office_projects.json`(gitignore)에 프로젝트 목록을 둔다. 첫 실행 때 **이 저장소가 기본 프로젝트로 자동 등록**된다.
- 회의의 **cwd·회의록 저장경로·프롬프트 역할**이 모두 프로젝트를 따른다(예전에는 이 저장소 고정).
- 등록은 **PC 화면에서만** 된다(`POST /api/projects` 는 로컬 요청만 허용, 터널 요청은 403). 경로는 `resolve(strict=True)` 로 실제 해석한 뒤 폴더인지·중복인지 검사하고, `OFFICE_PROJECT_ROOTS` 를 설정하면 그 아래 경로만 허용한다.
- 회의 전에 `GET /api/projects/<id>/context?dry=1` 로 **AGENTS.md · 최근 커밋 15개 · git status ·(설정 시) 열린 이슈 20개**를 몇 자 붙일지 미리 보여 준다. 실제 실행도 같은 함수를 쓴다(미리보기 = 실행).
- 이슈 조회는 5분 캐시, **조회 실패 / 0건을 구분**해 표시한다.

### 이미지 첨부

- 채팅창에서 `📎` 또는 **Ctrl+V**(클립보드 이미지)로 붙이고, 썸네일을 확인한 뒤 보낸다.
- 서버는 `POST /api/inbox` 로 PNG·JPG·WEBP(한 장 10MB, 6장)를 받아 `.office_inbox_files/`(gitignore)에 저장하고, 메시지에 `images` 목록을 넣는다. 파일 형식은 **매직 바이트로 검사**한다(이름·MIME 불신).
- 뭉치는 `GET /api/inbox/file/<name>` 으로 내려받는다(토큰 필요, 경로 탈출 차단).
- 회의 모드에서 이미지를 붙이면 파일만 저장하고, CLI 프롬프트에는 그 **절대 경로**를 `[첨부 이미지]` 로 넣는다.

### 고친 버그 (V1)

| # | 증상 | 수정 |
| --- | --- |
| 1 | 1초 폴링마다 답변 `innerHTML` 전체 재작성 → 펼침·스크롤·선택 소실 | 회의(job)당 카드를 한 번만 만들고 상태·본문 `textContent` 만 갱신. 폴링해도 접은 카드는 접힌 채 |
| 2 | 먼저 끝난 답변 본문이 진행 중엔 안 보임 | 진행 중에도 본문을 즉시 채움(서버 `/api/live` 는 원래 답변을 즉시 포함 — E2E로 고정) |
| 3 | 종료음이 안 울림 | 같은 회의의 `running→done` 전이에서 1회 재생(110ms 반복 타자음 제거) |
| 4 | 진행 중 회의가 화면에서 밀림 | `GET /api/live?job_id=` 로 보던 회의 고정 + `#job-select` 최근 회의 목록 |
| 5 | Ctrl+Enter 중복 접수 | 전송 잠금(`state.sending`) 하나로 버튼·단축키 공통 차단 |
| 6 | `4대장 연결됨` 하드코딩 | `/health` 의 실제 설치 결과로 `4대장 3/4 온라인 · 그록 없음` 표시 |
| 7 | 완료 상태 유지 15초 vs 서버 120초 | 서버가 `done_hold_seconds` 를 내려 주고 화면이 그 값을 씀 |
| 8 | `local-run` 검증 누락 | `/run` 과 같은 검증 함수 공유(비문자열 `context`, 120,000자 초과 → 400) |
| 9 | 1명 지시도 `4대장 회의`로 표시 | `kind_label`(4대장 회의·PC 즉시 지시·단건 지시) |
| 10 | 받은편지함 무잠금 순회 | `inbox_stats()` 로 lock 안에서 집계 |

### CLI 패치

- **제미나이 → Antigravity CLI(`agy`) 전환** (2026-06-18 구글 개인 계정 `gemini` CLI 지원 종료).
  - `gemini` 슬롯·라벨(`제미나이`)은 그대로 두고, 실행할 때 PATH 에서 `agy` 를 먼저 찾고 없으면 `gemini` 로 폴백.
  - `agy -p -` 는 표준입력을 읽지 않고 `agy -p "{prompt}"` 는 윈도우에서 긴 프롬프트를 자르므로, 공식 headless 문서의 **스트림 JSON** 모드를 쓴다: `agy --input-format stream-json --output-format stream-json` + stdin 한 줄 `{"event":"user","message":{"content": …}}`, stdout NDJSON 의 `result.response` 파싱(이벤트 모양이 달라도 방어적).
  - `/health` 의 `clis.gemini` 에 `binary`(agy|gemini)·`using_fallback`·버전이 드러난다. 미인증이면 터미널 로그인 안내를 붙인다.
- **그록 헤드리스 보강** — `-p "{prompt}"` 대신 `--prompt-file <임시 UTF-8 파일>`(윈도우 argv 8,191자·줄바꿈 잘림 방지), `--no-auto-update` + `GROK_DISABLE_AUTOUPDATER=1`, `--always-approve`. 미인증·타임아웃 메시지에 `grok login` 안내.
- **그록 → ACP(agent stdio) 전환** (2026-12-04 후속) — Windows `grok 1.0.100`에서 `-p`·`--prompt-file` 헤드리스가 480초를 넘기고도 0자로 멈춰 `--prompt-file` 방식을 폐기했다. 이제 `grok --no-auto-update agent --always-approve --model grok-4.7 --reasoning-effort high stdio`를 띄우고 stdin/stdout JSON-RPC로 `initialize` → `authenticate(cached_token, headless)` → `session/new(yoloMode)` → `session/prompt`를 진행하며, `session/update`의 `agent_message_chunk`를 이어 붙여 답을 만든다. 프롬프트는 명령줄이 아니라 JSON으로만 가고, 멈추면 `step=…`와 stderr 마지막 줄이 오류에 남는다. 자세한 표는 `docs/03-plans/2026-12-04-mungchi-pc-local-workflow.md`.
- **그록 ACP 옵션 순서 수정** (2026-12-04 PC 실측) — `--no-auto-update`는 `agent` 하위명령의 플래그가 아니라 루트 플래그라, `agent` 뒤에 두면 `unexpected argument '--no-auto-update' found`(exit code 2)로 즉시 실패한다. `grok --no-auto-update agent …` 순서로 바로잡고, `cached_token` 0원 구독 + `Grok 4.7 (high)`를 유지한 정확한 명령어(`--model grok-4.7 --reasoning-effort high`)를 프리셋에 고정했다.
- **그록 격리 `GROK_HOME`** (2026-12-04 PC 실측) — `~/.grok` 의 MCP 서버 중 하나가 OAuth 를 요구하며 죽어 `stderr: ERROR worker quit with fatal: Transport channel closed, when AuthRequired("…/mcp")` 로 `session/prompt` 가 242초 타임아웃까지 멈췄다. 같은 PC에서 훅·플러그인·MCP 0개인 임시 프로필에 기존 구독 로그인(`auth.json`)만 재사용하면 `2.76초`에 답이 왔다. 그래서 그록 실행은 `auth.json` 하나만 복사한 임시 `GROK_HOME` 에서 돌린다(`mcp`·`plugins`·`hooks`·`config.toml`·`skills` 는 절대 복사 안 함). 실행이 끝나면 `finally` 로 임시 디렉터리를 지우고, 사용자의 `~/.grok` 은 읽기만 한다. `auth.json` 이 없으면(Windows 자격 증명 관리자 등) 실패시키지 않고 기본 `GROK_HOME` 으로 진행한다. `GROK_HOME` 을 직접 지정한 경우에는 손대지 않는다.
- `gemini` 프리셋에 `--skip-trust` 추가 — "Gemini CLI is not running in a trusted directory" 로 실행 전 차단되던 문제(2026-12-04 회의에서 제미나이만 실패).

> `--always-approve` 는 그록이 회의 중 도구(명령·파일)를 승인 대기 없이 실행하게 한다는 뜻이다. 회의 폴더가 믿을 수 있는 곳일 때만 쓰는 전제다.
- `PROMPT_HEADER` 의 "아마존 KDP 컬러링북 팀" 하드코딩을 **프로젝트별 역할·이름**을 받는 범용 머리말로 교체. 기본 역할은 "이 프로젝트를 함께 만드는 팀의 시니어 검토자".
- `codex` 는 프롬프트를 **표준입력**(`codex exec -`)으로 보낸다. 윈도우 `cmd /c` 가 긴 프롬프트의 줄바꿈·`&`·`|`·`%` 를 재해석해 잘라 먹던 문제(1,800자 → 82자)를 없앴다. 5,047자 프롬프트가 그대로 전달되는 것을 더미 CLI로 확인.

### 제미나이·그록을 되살리려면 (PC에서 한 번)

- 제미나이: Antigravity CLI 설치 후 PC 터미널에서 `agy` 를 한 번 실행해 구글 로그인(헤드리스는 캐시된 자격증명 사용). `agy` 가 없으면 예전 `gemini` CLI 로 폴백하고, 그때는 `--skip-trust` + `GEMINI_CLI_TRUST_WORKSPACE=true` 로 신뢰 폴더 문제를 막는다.
- 그록: PC 터미널에서 `grok login`(0원 구독) → 회의는 `grok --no-auto-update agent --always-approve --model grok-4.7 --reasoning-effort high stdio`(ACP)로 돌고, `init.authMethods`의 `cached_token`으로 인증한다. `--no-auto-update`는 루트 플래그라 `agent` 앞에 와야 한다(뒤에 두면 exit code 2). 실기에서 `--dry-run`·실제 회의 1회로 확인한다. 회의는 `~/.grok` 의 `auth.json` 만 복사한 임시 `GROK_HOME` 으로 돌아 MCP·플러그인·훅 간섭을 피한다(`GROK_HOME` 을 직접 지정하면 그 값을 그대로 쓴다).
- ACP가 처음 나오는 실기(`grok 1.0.100`)에서는 `initialize.authMethods`에 `cached_token`이 있는지가 핵심이다. 없으면 `grok login` 안내가 뜨고, 있으면 과금 API 키 없이 0원으로 답한다.

---

## 9. 다음 사람이 할 일

1. Windows 실기에서 `실행하기_start_office.bat` → winget 설치 → 브라우저 자동 오픈까지 한 번에 되는지 확인(2026-12-04 런처 교체 후 실기 미검증).
2. 뭉치 쪽에 "이 주소·토큰으로 `/run` 호출" 규칙을 기억시키고, 실제 4대장 회의 1회 왕복 테스트.
3. 필요하면 Named Tunnel + Cloudflare Access 로 고정 주소·허용 이메일 제한으로 업그레이드.
