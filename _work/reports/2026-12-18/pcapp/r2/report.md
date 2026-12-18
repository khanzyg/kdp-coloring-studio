# r2 — S2 최종 검수 (뷰 탭 · 패널 접힘 · 출동 결과 겹침)

- 읽은 스킬: 없음 (diff·CSS 명시도 대조만으로 끝나는 검수라 스킬 본문을 열지 않았다)
- 검수자: 클로드 `claude-fable-5-2` (S2 작성자 제미나이와 다름) · 2026-12-18 KST
- 산출물 코드 수정: 없음. 쓴 파일은 이 폴더의 `review.json`, `report.md` 뿐.

## 판정: **pass** (차단 0건 · 비차단 5건 · 사소 1건)

브리프 ①~⑤ 요구는 코드 경로와 CSS 명시도 계산으로 모두 충족을 확인했다.
브라우저 실측은 하지 못했다 — 8765 는 메인 체크아웃 UI 를 서빙하고 재시작이 금지라, 이 작업 트리 화면을 띄워 볼 수 없었다. 스크린샷 없음.

## 실행 결과

| 검사 | 결과 |
| --- | --- |
| `python -B scripts/build_office_ui.py --check` | `[같음] 조각 조립 결과가 pc_office_ui.html 과 같습니다.` |
| `test_office_ui_build.py` | 4 tests OK |
| `test_office_panel_layout.py` | 5 tests OK |
| `test_office_hardening.py` | 16 tests OK |
| `test_office_routes.py` | 6 tests OK |
| `node --check scripts/office_ui/js/chef-view.js` | 통과 |
| `__pycache__` / `*.pyc` | 0건 / 0건 |

## 요구별 확인

### ① 뷰 전환 탭 — 충족
- 마크업: `parts/topbar.html:22-25` `role="tablist"`, 탭 2개 `data-chef-view="kitchen|talk"`, `aria-selected`, `tabindex`, 기본 `hidden`.
- 셰프 모드에서만 표시: `open-kitchen.css:6-7` (`#app:not([data-chef="on"]) #chef-view-tabs{display:none!important}`) + `chef-view.js:43` (`tabs.hidden = !on`).
- 키보드: `chef-view.js:61-73` ←/→ 순환, Home/End 추가. 선택 탭만 `tabindex=0` (`:31`).
- 저장·폴백: 키 `mungchi.chefView` (`:3`), `readChefOption` 이 허용값 아니면 `kitchen` (`chef-core.js:29-35`), 인자가 틀려도 `kitchen` (`chef-view.js:24`).
- `#app` 에 `data-chef-view` 기록: `chef-view.js:27`. 속성이 아예 없어도 CSS 가 `:not([data-chef-view="talk"])` 라 오픈키친으로 그려진다.

### ② 패널 접힘 · 명시도 — 충족
| 대상 | 기존 규칙 | 새 규칙 | 결과 |
| --- | --- | --- | --- |
| `#stage` | `chef.css:25` (2,1,0) | `open-kitchen.css:27`, `:29` (2,2,0) | 새 규칙 승 |
| `#panel:has(#chef-panel)` | `chef.css:29` (3,1,0) | `open-kitchen.css:26`, `:30` (3,2,0) | 새 규칙 승 |

- 옛 `width:var(--ck-talk-width)` · `right:calc(var(--ck-talk-width) + 12px)` 두 줄은 삭제됐다. 명시도가 높아 소스 순서와 무관하다.
- kitchen: `#panel` `display:none`, `#stage` `left/right:12px`.
- talk: `#stage` `display:none`, `#panel` `left/right:12px; width:auto; display:flex`. `#panel` 은 `base.css:510-511` 에서 flex column 이라 `#chef-panel` 이 가로로 늘어난다.
- 640px 이하 `chef.css:192` (3,1,0) 도 `open-kitchen.css:393` (3,2,0) 이 덮는다.
- 테마 쪽에서 `#stage`/`#panel` 의 width·left·right·display 를 건드리는 규칙은 `silk-loom.css:90` 하나뿐이고, `chef.css:28` (2,3,0) 이 이긴다.
- `data-chef="off"` 회귀 없음: 새 규칙은 `.ck-guests` 2줄(숨겨진 셰프 무대 안)과 탭 숨김 규칙을 빼면 전부 `#app[data-chef="on"]` 로 시작한다. 일반 모드의 `base.css:192`, `:510` 은 손대지 않았다.

### ③ 손님석 이동 · 겹침 — 충족
- 늦게 생기는 도크: `ext-panel.html:158` 이 body 끝에 생성 → `chef-view.js:89-93` body `childList` 관찰자가 잡아 `#ck-guests` 로 옮긴다 (`:16-17`).
- 모드 나갈 때: `data-chef` 관찰자 (`:81-86`) → `syncGuestDock` 이 body 로 복원 (`:18-19`).
- 접기 클릭: 리스너가 도크 자신에 걸려 있어 (`ext-panel.html:160-164`) 옮겨도 동작한다. 접힘 표시는 `open-kitchen.css:52`.
- 겹침 해소: 도크가 `position:static; transform:none` (`open-kitchen.css:38-42`). 무대는 flex column 이고 `.ck-topbar`(order −2) → `.ck-guests`(order −2, DOM 상 뒤) → `.ck-results`(order −1) 순의 정상 흐름이라 겹칠 수 없다.
- silk-loom 덮어쓰기:

| silk-loom 규칙 | 명시도 | 셰프 규칙 | 명시도 |
| --- | --- | --- | --- |
| `body:has(#app[…]) #guest-dock` (`silk-loom.css:268`) | (2,1,1) | `#app[data-chef="on"] #ck-guests #guest-dock` | (3,1,0) |
| 중첩 `.gd-title` / `.gd-seat` | (2,2,1) | `… #guest-dock .gd-title` / `.gd-seat` | (3,2,0) |
| `&:not(.folded) .gd-seat{display:flex}` | (2,3,1) | `… #guest-dock.folded .gd-seat{display:none}` | (3,3,0) |

  silk-loom 쪽에 `!important` 가 없어 위치·크기·접힘 모두 셰프 규칙이 이긴다.

### ④ 빌드 · 테스트 — 충족 (위 표)

### ⑤ 1440×900 오픈키친 stage 폭 — 계산상 1416px
- `#app` 은 셰프 모드에서 `transform:none!important; width:100%` (`chef.css:22-23`) → 1440px.
- `#stage` 는 `position:absolute`, `width:auto` (`chef.css:25`), `left:12px; right:12px` (`open-kitchen.css:27-28`, `--ck-view-gutter:12px` `:3`).
- 폭 = 1440 − 12 − 12 = **1416px**. 높이 = 900 − `--chef-top`(52 + 48 = 100) = 800px.
- 패널은 `display:none` 이라 360px 예약이 남지 않는다. 실측은 미확인.

## 비차단 사항

| ID | 내용 | 위치 |
| --- | --- | --- |
| S2-N1 | 브라우저 실측·스크린샷 없음. 위 판정은 코드와 계산 근거다. | — |
| S2-N2 | 통합 톡방 뷰에서는 손님석이 안 보인다. 도크가 `#stage` 안으로 들어가는데 talk 뷰는 `#stage` 를 숨긴다. | `chef-view.js:16-17`, `open-kitchen.css:29` |
| S2-N3 | 오픈키친 주문서를 누르면 톡방으로 자동 전환되고 그 선택이 저장된다. 톡방 가드에 걸려 필터가 안 먹는 경우에도 화면은 넘어간다. 브리프에 없는 동작. | `chef-view.js:77-79`, `chef-talkroom.js:566-568` |
| S2-N4 | S2 전용 회귀 테스트가 없다. 세 테스트 파일에 `chef-view`·`ck-guests`·`chefView` 참조 0건. | `scripts/test_office_*.py` |
| S2-N5 | 640px 이하에서 탭 2개가 더해진 상단바가 넘치는지 미확인. | `topbar.html:22-25`, `open-kitchen.css:397` |
| S2-N6 (사소) | `--ck-talk-width` 가 정의만 남았다. | `open-kitchen.css:3` |

## 못 한 것
- 실제 화면 실측과 스크린샷 (완료 기준의 화면 증거는 붙이지 못했다 — "코드 검수 완료 / 화면 미확인").
- `_work/COLLAB_LOG.md` 한 줄 추가: 이 작업의 쓰기 범위가 `r2/` 폴더로 묶여 있어 쓰지 않았다. 코디네이터가 추가해야 한다.

## 다음 행동
1. 코디네이터: 장부에 r2 줄 추가 (클로드 · S2 최종 검수 · pass · 비차단 5건).
2. 병합 후 8765 를 띄울 수 있을 때 1440×900 에서 stage 폭과 손님석 배치를 한 번 재고 스크린샷을 남긴다.
3. S2-N2·N3 는 회장 판단 거리(톡방에서도 손님석을 보일지, 주문서 클릭 자동 전환을 유지할지).
