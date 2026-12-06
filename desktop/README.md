# AI 협업 사무실 — PC 설치형 앱 (desktop/)

`scripts/pc_office_server.py` 를 **트레이에 품은 Electron 셸**과, 그 위에서 도는 **5막 무대(stage)** 입니다.
지금까지 쓰던 `start_office.bat` / `실행하기_start_office.bat` 은 그대로 동작합니다(이 앱은 추가 경로).

## 1. 처음 한 번 (PC)

준비물: Windows 11, **Node.js 20.18 이상**, **Python 3.10 이상**(`py -3` 또는 `python`), 이 저장소 체크아웃.

```bat
cd desktop
npm install
npm start
```

- `npm start` 하면 ① 사무실 브리지 서버를 직접 띄우고(이미 떠 있으면 그대로 붙음) ② **대시보드와 무대 창이 함께 열리고 무대가 앞에 섭니다**(대시보드는 뒤에 깔림) ③ 트레이에 상주합니다.
- 창의 X 는 **트레이로 숨기기**입니다. 서버는 계속 돕니다. 진짜 종료는 트레이 우클릭 → **종료**.
- 무대(5막 연출)는 시작할 때 자동으로 열리고, 닫았다면 트레이 → **무대 열기** 또는 단축키 **Ctrl+Shift+S** 로 다시 엽니다.

## 2. 설치 파일(exe)로 만들기

```bat
cd desktop
npm install
npm run dist
```

`desktop/dist/AI-Office-<version>-portable.exe` 가 나옵니다. 설치 없이 실행되는 portable 빌드이고,
처음 실행할 때 **kdp-coloring-studio 폴더**를 한 번 고르면 `%APPDATA%` 의 설정에 저장됩니다.
(코드 서명이 없어 SmartScreen 경고가 뜰 수 있습니다 — "추가 정보 → 실행".)

## 3. 트레이 메뉴

| 메뉴 | 하는 일 |
|---|---|
| 사무실 열기 | 대시보드 창 표시 |
| 무대 열기 | 5막 무대 창(소집·발언·피날레·생명감) |
| 브라우저로 열기 | 기본 브라우저로 `http://127.0.0.1:8765/` |
| 서버 다시 시작 | 자식 서버 정리 후 재기동 |
| 로그 폴더 열기 | `%APPDATA%/mungchi-ai-office/server.log` |
| Windows 시작 시 실행 | 로그인 시 자동 실행(체크) |
| 종료 | 서버 자식 CLI까지 정리하고 종료 |

## 4. 이번 PR에서 바뀐 서버 동작 (중요)

기존 스크립트로 브리지를 직접 부를 때 **두 가지**가 달라졌습니다.

1. **로컬 POST 에 헤더가 필요합니다.** (브라우저 드라이브바이 방지)
   ```
   X-Office-Client: mungchi-office
   ```
   Bearer 토큰(`Authorization: Bearer …`)을 보내면 헤더 없이도 통과합니다. GET 은 그대로입니다.
2. **`/run`·`/exec`·`/api/local-run` 등은 `Content-Type: application/json` 이어야 합니다.** 폼(text/plain) 전송은 415로 거절됩니다.
3. CORS 는 `*` 대신 **허용 출처에만** 에코합니다(로컬 포트·현재 터널 도메인·`https://khanzyg.github.io`).
   다른 출처를 더 열려면:
   ```bat
   python scripts/pc_office_server.py --allowed-origin https://my.example
   set OFFICE_ALLOWED_ORIGINS=https://a.example,https://b.example
   ```

curl 예:

```bat
curl -X POST http://127.0.0.1:8765/run ^
  -H "Content-Type: application/json" ^
  -H "X-Office-Client: mungchi-office" ^
  -d "{\"topic\":\"오늘 회의\",\"agents\":[\"codex\",\"claude\",\"gemini\",\"grok\"]}"
```

## 5. 무대(stage) 구조

```
desktop/
  main.js            Electron 메인: 서버 spawn·health·포트·트레이·창·종료 정리
  preload.js         무대 렌더러에 스냅숏(IPC)만 노출 — 토큰·파일 접근 없음
  stage/
    index.html       무대 DOM(카메라·색온도·ON AIR·캐릭터·콘페티·아카이브 독)
    stage.css        CSS 변수 토큰 + 호흡/타건 키프레임 + reduced-motion/라이트 모드
    stage.js         5막 타임라인(WAAPI)·상태 정규화·멱등 큐·FPS 가드
    cast.json        4대장+뭉치 성격·상태별 대사·타건 리듬·효과음 큐(그록 대본)
  tests/stage_logic.test.js   Node 단위 시험(스냅숏 정규화·큐·대본 계약)
```

무대는 `/api/live` 스냅숏의 `phase`(`running`/`finished`), `outcome`(`success`/`partial`/`failed`/`canceled`),
`agents{status}`, `rev` 를 읽어 막을 바꿉니다. 같은 이벤트는 `jobId:막:대상` 키로 **한 번만** 재생합니다.
무대는 `transform`·`opacity` 만 애니메이션하고, `document.hidden` 이면 폴링·rAF·애니메이션을 멈추며,
45fps 미만이 2초 지속되면 자동으로 라이트 모드로 내려갑니다.

## 6. 확인 방법

```bat
rem 무대 로직(스냅숏 정규화·멱등 큐·대본 계약)
cd desktop && npm run test:stage

rem 서버 계약(보안 게이트·안정성·데스크톱 계약) — 저장소 루트에서
cd scripts
python -m unittest test_office_bridge test_office_hardening test_desktop_stage -v
```

## 7. 문제 해결

| 증상 | 확인 |
|---|---|
| "서버를 띄우지 못했습니다" | `%APPDATA%/mungchi-ai-office/server.log`, `py -3 --version` |
| 창이 안 열림 | 8765~8768 이 다른 프로그램에 잡혔는지(`netstat -ano | findstr 8765`) |
| 401/403 | 로컬 POST 헤더 또는 토큰 확인(위 4번) |
| 무대가 조용함 | 회의가 돌고 있지 않으면 idle(램프 꺼짐)이 정상 |

## 8. 개발 도구

- Context7 MCP(라이브러리 최신 문서) 붙이는 절차: [`docs/context7-setup.md`](docs/context7-setup.md)
  (회의 CLI 에는 붙이지 않고 개발·감사 세션에만)
- 정적 검사(설치돼 있을 때): `python -m ruff check scripts`, `python -m bandit -r scripts -ll`
