# 2026-12-10 — abyss-lumen 테마: Google Stitch 시안으로 만든 8번째 PC 협업 사무실 테마

## 1. 요약
- 회장 지시: **"형들한테 스티치로 지리는 살아숨쉬는 테마 하나 뽑우라해 pc는"** → PC 협업 사무실(`scripts/pc_office_ui.html`)의 8번째 테마 **「뭉치 심해 발광 관제소 · ABYSS LUMEN」**(`abyss-lumen`)을 만든다.
- 시안은 PC 브리지(`POST /exec`)로 **클로드**가 **Google Stitch MCP**(`create_project`·`generate_screen_from_text`·`download_file`)를 실제 호출해 2장을 뽑았고, 그 팔레트·HUD 언어·구도를 우리 DOM 계약(`data-slot`/`data-agent`/`data-meter`/`data-feed`)에 맞게 다시 구현했다.
- 이 테마는 **정지 화면이 아니라 계속 움직이는 무대**다 — 광선·카우스틱·마린 스노·버블·해파리·켈프·고래·해류선·소나·숨쉬는 포드·깜빡이는 눈·타이핑 모니터·상태별(작동/완료/막힘) 연출까지 CSS·인라인 SVG·JS 파티클만으로 돈다(외부 리소스 0).

## 2. Stitch 사용 기록
| 항목 | 값 |
| --- | --- |
| 도구 경로 | PC 협업사무실 브리지 `/exec` → `claude` → `mcp__stitch__*` (코덱스에서도 MCP 검증됨) |
| 프로젝트 | `MUNGCHI ABYSS LUMEN — Living Deep-Sea HQ` (`15084849332524012892`) |
| 1차 화면 | `7fe8457e43104653989708c82eb38fd8` — "ABYSS LUMEN — 심해 4,000m AI 협업 관제소" |
| 2차 화면 | `81bb60c1557941be9cb11998f8208c1d` — "ABYSS LUMEN — 심해 파노라마 관제소 (Alternative)" |
| 산출물 | 브랜치 `mungchi/stitch-abyss-art` 의 `_stitch_art/abyss-lumen/` (screen.png 2.6MB · screen2.png 3.1MB · HTML 2장 · meta.json) |
| 커밋 | `88f402d`(1차) · `beb969d`(2차) |

### 채택한 팔레트 (Stitch 응답 기준)
- 배경: `#04080f` · `#051520` · `#071722` · `#0b2b35` · `#0d1d28`
- 강조: `#4ff3e0`(aqua) · `#35d8ff`(teal) · `#ff5fd2`(jelly magenta) · `#ffb86b`(monitor lamp) · `#d4e4f4`
- 상태: 완료 `#3ee8b0` · 막힘 `#ff6a5e`
- 시안에서 가져온 UI 언어: 좌측 세로 수심 눈금 · 각 포드 앞 유리 HUD 카드(이름/모델/상태 칩/할 일/경과) · 중앙 뭉치 콘솔 · 하단 "해류 로그 / CURRENT LOG" · 소나 카드 · 관측창 유리 리브.

### 시안에서 그대로 쓰지 않은 것 (의도)
- 시안의 4대장 이름이 `클로드·제미나이·GPT·퍼플렉시티`로 나와 우리 5인(코덱스·클로드·제미나이·그록·뭉치)과 달랐다 → 실제 `META` 라벨/모델명을 그대로 쓴다.
- 시안 캔버스가 `1280×1024@2x`(1차) 였다 → 실제 무대는 `1034×848` 고정(우측 388px 컨트롤 패널 영역 제외)이라 좌표계를 새로 잡았다.
- 시안은 정적 목업이라 모션은 "후보 목록"만 있었다 → 아래 모션을 직접 설계·구현했다.

## 3. 무대 구성 (`1034×848`)
| 영역 | 좌표 | 내용 |
| --- | --- | --- |
| 브리핑 | `22,10 990×88` | ON AIR 필 · 프로젝트 · 종류 · 상태 카운트 4종 · 경과/시계 · 안건 · 응답 진행 바 |
| 수심 표기 | `22,104` | `DEPTH 4,000 m · CURRENT 1.2 kn` (aria-hidden 장식) |
| 포드 4척 | `y142`, 116px 원, x `87/339/589/839` | 유리 압력 구체 + 인물 실루엣 + 작업대 + 모니터 광 |
| 카드 4장 | `34/286/536/786, y272 222×202` | 이름·모델·상태 칩·역할·RUNNING/DONE/BLOCKED·할 일 3줄·경과·글자수·진행 미터 |
| 뭉치 콘솔 | `282,542 470×94` | 해파리 크레스트 · MC · 지휘 상태 · 안건 · COMMANDING |
| 계기판 2개 | `40/794, y552 200×128` | 수심 게이지 · O₂/압력 게이지 (장식) |
| 해류 로그 | `22,690 990×146` | 디렉터/대기 메모 + 타임라인 4행 |

## 4. "살아 숨 쉬는" 모션 (핵심)
- **물**: 광선 3줄기(`ab-ray`) · 카우스틱 3겹(`ab-caustic`) · 수면광 띠(`ab-surface`) · 마린 스노 38개(`ab-mote`) · 물빛 웅덩이(`ab-pool`) · 해류 유선 3줄(`ab-cur`)
- **생물**: 고래 실루엣 횡단(`ab-whale` 74s) · 해파리 3마리 표류(`ab-jelly`) · 어군 2떼(`ab-swim`) · 켈프 흔들림(`ab-kelp`) · 해저 관벌레 군락(`ab-reef`) · 열수구 발광(`ab-vent`)
- **포드**: 숨쉬는 글로우(상태별 주기 변화) · 회전 유리 반사 · 눈 깜빡임(`ab-blink`) · 모니터 라인 호흡(`ab-mon`) · 작업대 하이라이트 · 포드 위로 솟는 버블 24개(`ab-bubble`) · 카드 사이 물길 버블 컬럼 27개(`ab-column`)
- **데이터**: 포드→뭉치 광섬유 4줄(작업 중엔 흐름이 빨라짐, 막히면 코랄색) · 소나 링 3겹 + 회전 스윕 · 계기 바늘/바 · 카드 젖은 유리 광택(`ab-wet`)
- **상태 연출**: 작업 중 → 무대 전체 물살·소나 가속(`.ab-busy`) / 완료 → 포드 초록 링 + 카드 발광 폭발(`.ab-burst`, 상태 전이 순간에만) / 막힘 → 코랄 경고 링·점멸 + 무대 붉은 베일(`.ab-alert`) / 대기 → 조용한 STANDBY 호흡
- **저감 모션**: `prefers-reduced-motion`에서 모든 루프 애니메이션 정지(파티클은 반투명 정지 상태로 남는다).

## 5. 검증
- `python -m unittest scripts.test_office_bridge` → **57 tests OK**
- `python -m unittest discover -s scripts -p "test_*.py"` → **273 tests OK (skipped=2)**
- 1440×900 실렌더링 4상태(`running`/`idle`/`done`/`blocked`) + 테마 메뉴 + 저감모션 스크린숏 검수:
  - 패널 가림 0 · 잘림 0 · 카드 겹침 없음 · body overflow 0 · JS 오류 0(정적 서버 favicon 404만) · `getAnimations()` 155~169개 동작
- 테마 메뉴 8개를 실제로 눌러 순환 회귀 확인(`night-studio → org-command → codex → claude → gemini → grok → nano-studio → abyss-lumen`) — 8개 모두 표시·슬롯 채움·localStorage 유지, JS 오류 0.
- 스크린숏: `handoffs/🎨-stitch로-pc-협업-사무실-살아숨쉬는-새-테마-제작/` 작업 폴더(work/stitch-theme/shots) 참조.

## 6. 남은 것
- PC의 `start_office.bat` 자동 업데이트로 이 브랜치가 `main`에 병합된 뒤 PC 화면에서 테마 메뉴 → 「심해 발광 관제소」를 눌러 실기 확인.
- Stitch 크레딧: 화면 2장 생성에 사용(무료 한도 여부는 AI Studio 콘솔에서 확인 가능).
