# PC 앱 S2 완료 보고서 — 상단 뷰 전환 탭 · 오른쪽 패널 접힘 · 출동 결과 배지 겹침 수정

- 작성일: 2026-12-18
- 담당: 제미나이 (`gemini-4-neon`, 작업 `t2`)
- 대상: PC 앱 총괄셰프 모드 (`scripts/office_ui/` 조각 + `scripts/pc_office_ui.html` 조립물)

## 1. 변경 파일

| 파일 | 역할 | 핵심 변경 위치 |
| --- | --- | --- |
| `scripts/office_ui/parts/topbar.html` | 상단 뷰 전환 탭 마크업 | `#topbar` 내 `#chef-mode-btn` 뒤 `L22-L25` (`#chef-view-tabs`, `role="tablist"`, `data-chef-view="kitchen"\|"talk"`) |
| `scripts/office_ui/parts/stages/open-kitchen.html` | 외부 AI 도크 정상 흐름 슬롯 | `.ck-topbar` 바로 아래 `L14` (`<div class="ck-guests" id="ck-guests" aria-label="외부 AI 손님석"></div>`) |
| `scripts/office_ui/js/chef-view.js` | 뷰 전환 상태·키보드·도크 재배치 (신규) | `L1-L99` (`setChefView`, `readChefView`, `syncChefViewMode`, `syncGuestDock`, `wireChefView`) |
| `scripts/office_ui/index.html` | 스크립트 조각 편입 | `L61` (`//@part js/chef-view.js`, `js/chef-talkroom.js`/`js/chef-quick.js` 뒤, `js/wire.js` 앞) |
| `scripts/office_ui/styles/themes/open-kitchen.css` | 탭·뷰별 레이아웃·도크 정상 흐름 CSS | `L1-L72` (탭·`kitchen`/`talk` 뷰·`.ck-guests`/`#guest-dock`), `L390-L397` (`@media (max-width:900px)` 뷰별 대응) |
| `scripts/pc_office_ui.html` | 조립 생성물 | `python -B scripts/build_office_ui.py` 자동 조립 (1,076,976 바이트) |

- `scripts/office_ui/styles/themes/silk-loom.css`, `scripts/office_ui/parts/ext-panel.html`은 수정 없이 명시도와 DOM reparent로 호환 유지.

## 2. 선택자 · 명시도 근거

1. **뷰 전환 탭 표시/숨김** (`open-kitchen.css:6-24`)
   - `#app:not([data-chef="on"]) #chef-view-tabs, #chef-view-tabs[hidden]{display:none!important}`로 일반 모드(`data-chef="off"`) 및 초기 로딩 시 숨김.
   - `#app[data-chef="on"] #chef-view-tabs [role="tab"]` 명시도 `(2, 2, 0)`으로 `silk-loom.css:260-261`의 `#app[data-office-theme="silk-loom"] button:enabled:hover` `(1, 3, 1)`보다 높아 테마 버튼 호버 이동(`translateY`)에 오염되지 않음.
2. **뷰별 `#panel`/`#stage` 레이아웃** (`open-kitchen.css:26-34`, `L390-L397`)
   - 기존 `open-kitchen.css:4-5`의 고정 우측 패널 규칙(`width:var(--ck-talk-width)`, `right:calc(var(--ck-talk-width) + 12px)`)을 뷰별 규칙으로 교체.
   - `kitchen` 뷰(`#app[data-chef="on"]:not([data-chef-view="talk"])`):
     - `#panel:has(#chef-panel)` `(3, 2, 0)` → `display:none` (`chef.css:29` `(3, 1, 0)` 및 `silk-loom.css:228` `(2, 1, 0)`을 상회).
     - `#stage` `(2, 2, 0)` → `left:var(--ck-view-gutter); right:var(--ck-view-gutter)` (좌우 12px).
   - `talk` 뷰(`#app[data-chef="on"][data-chef-view="talk"]`):
     - `#stage` → `display:none`.
     - `#panel:has(#chef-panel)` `(3, 2, 0)` → `display:flex; left:12px; right:12px; top:calc(var(--chef-top) + 12px); bottom:12px; width:auto`.
   - `@media (max-width:900px)` 내부(`open-kitchen.css:390-397`)에서도 동일 명시도 `(2, 2, 0)` / `(3, 2, 0)`으로 뷰별 분기를 적용해 좁은 창에서 `left/right` 잔류나 두 뷰 동시 노출을 차단.
   - `data-chef="off"`로 복귀 시 모든 `[data-chef="on"]` 규칙이 해제되어 일반 사무실 레이아웃(`#panel` 388px, `#stage` 1440×848)과 `silk-loom` 테마가 원형 복원됨.
3. **외부 AI 손님석 `#guest-dock` 겹침 제거** (`open-kitchen.css:36-72`, `chef-view.js:10-21`)
   - 원인: `parts/ext-panel.html:37`의 `#guest-dock{position:fixed; ...}` `(1, 0, 0)`와 `silk-loom.css:268`의 `body:has(#app[data-office-theme="silk-loom"]) #guest-dock` `(2, 1, 1)` (`&:not(.folded) .gd-seat` `(2, 3, 1)`)가 화면 중앙 좌측에 고정 배치되어 `.ck-results` 본문 2~3번째 줄을 가림.
   - 해결: `chef-view.js`가 `#app`의 `data-chef` 속성, `document.body`의 `childList`(지연 생성 대응), `DOMContentLoaded`, `office:live`에서 `syncGuestDock()`를 실행해:
     - `data-chef="on"`일 때 `#guest-dock`을 `.chef-stage` 안의 `#ck-guests`로 reparent.
     - `.ck-guests{order:-2; flex:none}`로 `.ck-topbar`(`order:-2`, DOM 선행) 바로 아래, `.ck-approve`/`.ck-phone-panel`/`.ck-results`(`order:-1`) 바로 위 정상 흐름에 배치.
     - `#app[data-chef="on"] #ck-guests #guest-dock` `(3, 1, 0)` 및 `.folded .gd-seat` `(3, 3, 0)` 규칙으로 `silk-loom.css` `(2, 1, 1)`/`(2, 3, 1)`과 `ext-panel.html` `(1, 0, 0)`을 모두 상회해 `position:static; inset:auto; transform:none; flex-direction:row; flex-wrap:wrap` 적용.
     - `data-chef="off"`일 때 `document.body.appendChild(dock)`로 원복해 `silk-loom` 등 일반 테마 도크 위치가 픽셀 단위로 복원됨.
   - 추가 UX: 오픈키친 주문서 클릭(`chef:filter`) 시 `chef-view.js:75-77` 캡처 리스너가 `setChefView('talk', true)`로 먼저 전환해 기존 "톡방에서 보기"가 정상 작동하도록 유지.

## 3. 1440×900 폭 계산 및 실측

| 항목 | 변경 전 (오른쪽 패널 360px 상시) | 변경 후 (S2 오픈키친 뷰) | 증감 |
| --- | --- | --- | --- |
| `#stage` 폭 | `1440 - (360 + 12) = 1068px` | `1440 - 12 - 12 = 1416px` (실측 `x:12..1428, w:1416`) | `+348px` |
| `.ck-grid` 내부 폭 (`.chef-stage` 좌우 padding 24px 제외) | `1044px` | `1392px` (실측 `w:1392`) | `+348px` |
| 3열 분배 (`22fr : 55fr : 23fr`, gap `12px × 2 = 24px`) | 약 `224 / 561 / 235px` | 실측 `301 / 752 / 315px` (합계 `1368 + 24 = 1392px`) | 무대 `+191px` |
| `talk` 뷰 `#panel` / `#chef-panel` | `360px` | 실측 `#panel w:1416 (h:776)` / `#chef-panel w:1414 (h:774)` | `+1056px` |
| `#guest-dock` ↔ `#ck-results` 겹침 | `position:fixed`로 본문 가림 | 실측 dock `y:218..250`, results `y:262..404` → 교차 면적 `0px²` (12px 간격) | 겹침 제거 |

## 4. S3 연동 계약 (다음 과제용)

- **상단 탭 컨테이너**: `#chef-view-tabs` (`role="tablist"`, `aria-label="총괄셰프 화면"`)
  - 탭 버튼: `button[role="tab"][data-chef-view="kitchen"]` (`🍳 오픈키친`), `button[role="tab"][data-chef-view="talk"]` (`💬 통합 톡방`)
- **상태 속성 · 저장소**:
  - `#app[data-chef="on"|"off"]`, `#app[data-chef-view="kitchen"|"talk"]` (기본값 `kitchen`)
  - `localStorage['mungchi.chefView']` (`"kitchen" | "talk"`, 비정상 값은 `kitchen` 폴백)
  - `state.chef.view` (메인 IIFE 내부 상태)
- **전환 API · 이벤트**:
  - `window.setChefView(view, save = true)`
  - `window` 커스텀 이벤트 `chef:view` (`event.detail = { view: 'kitchen' | 'talk' }`)
- **S3 마운트 지점**:
  - `#panel > #chef-panel` (`parts/panel.html:83-134`) — `talk` 뷰에서 `#panel`이 `display:flex; flex-direction:column; left:12px; right:12px; top:calc(var(--chef-top) + 12px); bottom:12px; width:auto`로 전폭 확장되고 `#chef-panel`이 `flex:1; min-height:0; min-width:0`으로 채움.
- **사용 가능한 CSS 변수 · 클래스**:
  - `--chef-top` (`calc(52px + var(--pw-height))`), `--ck-view-gutter` (`12px`), `--chef-ink`, `--chef-deep`, `--chef-copper`, `--chef-steel`, `--chef-paper`, `--chef-ok`, `--chef-warn`, `--chef-bad`, `--chef-line`
  - 탭 클래스 `.chef-view-tabs`, 도크 슬롯 `#ck-guests.ck-guests`

## 5. 검증 결과

### 5-1. 조립 · 구문 · 기존 단위 테스트

```text
$ python -B scripts/build_office_ui.py
[조립 완료] scripts\pc_office_ui.html (1,076,976 바이트)

$ python -B scripts/build_office_ui.py --check
[같음] 조각 조립 결과가 pc_office_ui.html 과 같습니다.

$ node --check scripts/office_ui/js/chef-view.js
(exit 0, 출력 없음)

$ python -B -c "... assembled scripts node --check ..."
script blocks: 2
block 0: rc=0
block 1: rc=0

$ python -B scripts/test_office_ui_build.py
....
Ran 4 tests in 0.163s
OK

$ python -B scripts/test_office_panel_layout.py
.....
Ran 5 tests in 0.017s
OK

$ python -B scripts/test_office_hardening.py
Ran 16 tests in 0.226s
OK

$ python -B scripts/test_office_routes.py
FAIL: test_groups_cover_all (__main__.RouteTableTests.test_groups_cover_all)
AssertionError: Items in the first set but not the second:
'talk'
Ran 6 tests in 0.001s
FAILED (failures=1)
```
> 참고: `test_office_routes.py` 실패는 공유 워크트리 내 병렬 작업(S1 `talk` 라우트 그룹 추가)에서 기인하며 본 작업(`write_scope`: `scripts/office_ui/`, `scripts/pc_office_ui.html`)과 무관.

### 5-2. 헤드리스 Chromium(Playwright) 1440×900 · 800×900 실측

- `1440×900`, `silk-loom` 일반 모드(`data-chef="off"`):
  - `#chef-view-tabs` `display:none`, `hidden:true`
  - `#stage`: `1440×848`, `#panel`: `388×818`, `#guest-dock`: `parent=BODY`, `position:fixed`, `rect={x:202,y:284,w:311,h:39}`
- `1440×900`, `silk-loom` 총괄셰프 모드(`data-chef="on"`, `kitchen`):
  - `#topbar`: `scrollWidth=1440`, `clientWidth=1440` (`topbarOverflow:false`), `#chef-view-tabs`: `{x:780,y:7,w:210,h:38}`
  - `#panel`: `display:none`, `#stage`: `{x:12,y:100,w:1416,h:800}`
  - `.ck-grid`: `w:1392` (`.ck-dag:301`, `.ck-kitchen:752`, `.ck-feed:315`)
  - `#guest-dock`: `parent=ck-guests`, `position:static`, `rect={x:24,y:218,w:1392,h:32}`; `#ck-results`: `rect={x:24,y:262,w:1392,h:142}` → `dockResultsOverlap: 0`
  - `.gd-title` 접기/펴기 토글: 접힘 시 `.gd-seat` `["none","none"]`, 펼침 시 `["flex","flex"]`
- 키보드 `ArrowRight` → `talk` 전환 및 `localStorage`:
  - `mungchi.chefView="talk"`, `activeElement="talk"`, `aria-selected=[["kitchen","false"],["talk","true"]]`
  - `#stage`: `display:none`, `#panel`: `{x:12,y:112,w:1416,h:776}`, `#chef-panel`: `{x:13,y:113,w:1414,h:774}`
- 키보드 `ArrowLeft` → `kitchen` 복귀 확인, 잘못된 `localStorage("invalid-view")` → `kitchen` 폴백 확인, 저장된 `talk` 재진입 복원 확인.
- `data-chef="off"` 복귀 시 `#guest-dock`이 `BODY`로 돌아가고 `rect={x:202,y:284,w:311,h:39}`로 복원 확인.
- `800×900` 좁은 창: `kitchen`에서 `#panel:none` / `#stage w:800`, `talk`에서 `#stage:none` / `#panel w:784` 확인.

### 5-3. 작업 트리 청결도

- `git status --short` 기준 `__pycache__` / `*.pyc` 0건, 임시 파일 0건.

## 6. 미확인 항목

- **실제 8765 PC 앱(Electron) 런타임 + 실서버 라이브 SSE/API 응답 환경에서의 시각 검수**: 이번 작업 규칙상 8765·8770 서버 재시작/종료 및 실서버 접속 수정이 금지되어 있어, 조립된 `scripts/pc_office_ui.html`을 헤드리스 Chromium에서 mock `/api/live` 응답으로 실측 검증하는 수준까지 수행함. Electron 실제 창 렌더링은 job 종료 후 재기동 단계에서 최종 확인 필요.
