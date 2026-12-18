# P2-S8 셰프 컴포넌트 6종 + 승계 아카이브 + 배지 잘림 — 보고서

- 읽은 스킬: 없음 (지정된 threejs·gsap·pixelfx·game-feel·design-taste-frontend·verification-before-completion 은 시간 제한 900초 때문에 열지 않았다. 이번 범위는 바닐라 JS·CSS 라 three/gsap/pixelfx 는 쓸 곳도 없었다.)
- 담당: 클로드 (요청 모델 claude-fable-5-2 / 관측 모델 claude-fable-5-2, 추론 강도 미확인)
- 바꾼 파일: `ai-office-mini/chef.js`, `ai-office-mini/chef.css` (그 외 수정 0)
- 실측 도구: 전역 playwright 의 headless Chromium, 1440×900 · 390×844(터치). 재현: `node _work/reports/2026-12-18/p2/s8/verify.mjs` → `verify-results.json`
- 완료 판정: **화면 코드 완료(headless 실측) / 실기기(아이폰 피클 웹뷰)·실서버 데이터 미확인** — 6절 참고

## 1. 한 일

| # | 항목 | 위치 | 결과 |
|---|---|---|---|
| ② | 승계 아카이브 | `chef.js:1056 seriesKey` · `:1065 supersededMap` · `:1200`(선택기) · `:1764`(톡방 목록·카운트) | 실측 통과 |
| ③ | 톡방 카드 배지 잘림 | `chef.css:1458–1462` | 390·1440 에서 6개 라벨 잘림 0 |
| ④ | TalkRoom 마운트 계약 | `chef.js:606`(마운트 자리) · `:1039 mountTalkRoom` · `:1772`·`:2022`(기존 UI·폴링 정지) · `chef.css:1480` | 실측 통과 |
| ① | 컴포넌트 6종 | DAG 지도 `chef.js:1383`·간선 `:1411` / 직원 트리 `:1442` / 피드 `:1631` / CSS `chef.css:1454~` | 5절 표 |

## 2. 승계 아카이브 규칙 (결정적 · 서버 무수정)

1. 작업 목록을 오래된 순으로 세운다(`created_at`, 없으면 서버가 준 최신순의 역순).
2. **후속 간선** old→new: new 가 더 최신이고, (가) new 의 `goal`/`title` 에 old 의 `job_[0-9a-f]{12}` 가 적혀 있거나 (나) 제목에서 `N차`·`마무리 N차`·`재시도`·`이어달리기`·`재개` 접미를 뗀 시리즈 접두가 같다(4자 이상일 때만).
3. 상태가 `needs_human·failed·rejected·stalled·timeout·expired·unverified` 인 회차에서 후속 간선을 따라가 **`done` 회차에 닿으면** 그 회차는 승계 완료. (중간 회차가 실패여도 이어서 따라간다 — 1차→2차→…→6차 done.)
4. 승계 완료 회차는: 톡방 헤더 'N개' 칩·하단 탭 안 읽음 합계에서 빠지고, 목록에서는 `승계 완료 N건` 접힘 행 1줄로 묶이며(펼치면 '승계 완료' 초록 배지 카드), 작업 선택기에서 빠진다(지금 보고 있는 회차만 "(승계 완료)" 로 남김). 피트월 상태 칩도 '승계 완료' 로 바뀐다.
5. 후속이 `done` 이 아니면(진행 중·실패) 접지 않는다. 관계없는 `needs_human` 작업은 그대로 남는다.

### 전/후 비교표 (픽스처: 실제 P1 job_id 5건 + 6차 `job_14808cb3ca18` done + 무관한 needs_human 1건 + 현재 P2 작업, 390·1440 동일)

| 항목 | 6차 done 전 | 6차 done 후 |
|---|---|---|
| 톡방 헤더 칩 | 7개 | **3개** |
| 하단 탭 안 읽음 합계 | 20 | **8** |
| 목록 최상위 카드 | 7 | **3** + `승계 완료 5건` 접힘 행 |
| 보이는 '사람 확인 필요' 배지 | 6 | **1** (무관한 "표지 시안" 작업만) |
| 작업 선택기 항목 | 7 | **3** |
| 판정 결과 | — | `job_41c91d524952·e706ba9248a7·3c4ca3c44cba·2ecbd5b048b4·00eb53b270b9` → 전부 `job_14808cb3ca18` |

스크린숏: `archive-before-{1440,390}.png`, `archive-after-{1440,390}.png`, `archive-open-{1440,390}.png`

## 3. 배지 잘림

원인: `.tp-meta` 가 줄바꿈 없는 flex 인데 `.ck-chip` 이 `overflow:hidden; white-space:nowrap` 이면서 줄어들 수 있었다(`chef.css:198–212`). 수정: 칩 `flex:0 0 auto`, 제목 `flex:1 1 9em; min-width:0`, 메타 줄 `flex-wrap:wrap`. 같은 원인이 주문 티켓 칩(`.ord-open .ck-chip`, 1440 에서 "검수 중" 이 "검" 으로 잘림)에도 있어 함께 고쳤다.

| 라벨 (390px) | 칩 폭 | 글자 폭 | 잘림 |
|---|---|---|---|
| 사람 확인 필요 | 112 | 73 | 없음 |
| 조리 중 / 검수 중 | 75 | 36 | 없음 |
| 완료 / 실패 | 61 | 22 | 없음 |
| 승인 대기 | 87 | 48 | 없음 |

스크린숏: `badges-390.png`, `badges-1440.png` (1440 도 6개 모두 잘림 없음)

## 4. TalkRoom 마운트 계약 (가짜 `window.TalkRoom` 주입 실측)

| 검사 | 값 |
|---|---|
| `section.ck-col-right[data-pane="talk"] > #talkRoomMount.talkroom-mount` | 있음 |
| `mount` 호출 수 (applySync 3회 뒤) | **1** |
| `setJob` 호출 | `job_df07a1b649cf` → `job_aaaaaaaaaaaa` (작업이 바뀔 때만) |
| 기존 UI(`#tpThreads`·`.tp-wrap`·`.tp-head`) 보임 | 전부 숨김, `.tp-card` 렌더 0 |
| 톡 폴링 요청 | 0건 |
| `window.TalkRoom` 없음 | 기존 톡방 UI 그대로(2·3절 실측이 이 경로) |

`mount` 가 예외를 던지면 기존 UI 로 되돌아간다. 하단 탭 안 읽음 배지는 TalkRoom 이 붙어도 chef.js 가 sync 데이터로 계속 계산한다(톡 폴링 아님) — t9 가 배지를 직접 맡고 싶으면 조율 필요.

## 5. 컴포넌트 6종 실측 (§5-4)

| 컴포넌트 | 스펙 | 1440 | 390 |
|---|---|---|---|
| 셰프 배지 | 높이 48–64 · 아바타 32–44 · 이름 18 / 모델 12–13 · 점 8 · 예비 순번 | 48 · 44 · 18/12 · 8 · 칩 3개(1 로두·2 나이·3 록) | 동일 |
| 주문 티켓 | 최소 96–128 · 좌 3px · id 모노 · 2줄 클램프 | 3px · JetBrains Mono · clamp 2 · 높이 129.6(2줄 제목일 때) | 동일 |
| 파트 분배표 | 계층 · 노드 144–176×56–68 · 간선 1.5(막힘 점선) · 220ms · 12 초과 '외 N' | 3층 · 144×56 · 1.5px · 점선 9/11 · 0.22s · "외 2" | 동일 |
| 직원 트리 | 들여쓰기 16 · 행 36(터치 44) · L자 1px · 등급 칩 · '+N' | 16 · 36 · 칩 "최상위"×4 · "+1" | 16 · **44** |
| 티키타카 피드 | 아바타 28–32 · 최근 5건 · progress 최신 1건 · 승계·반려 구분선 | 28 · 5건 · progress 3건→1건("진행 3 (최신)") · 구분선 2 | 동일 |
| 진행 바 | 4단계 + 3px 트랙 · scaleX · '완료 3/7' | 3px · `scaleX(0.5)` · "완료 3/14" | 동일 |

스크린숏: `components-stage-1440.png`(3열 전체), `components-stage-390.png`, `components-dag-390.png`

기타 실측: 가로 넘침 0(4개 화면), 콘솔 오류 0, 신규 raw hex 0, primitive(`--p-*`) 직접 참조 0, `prefers-reduced-motion` 에서 실행 중 애니메이션 0.

## 6. 확인 못 한 것 · 한계

- **axe-core 실측 아님.** PC 에 axe-core 가 없고 npm install 금지라, axe critical 규칙 중 해당되는 6개(button-name·image-alt·label·list·duplicate-id·aria-hidden-focus)를 직접 구현한 동등 스크립트로 검사했다 → 위반 0. 색 대비 등 나머지 규칙은 미확인.
- **실서버 데이터 미확인.** `data/` 접근 금지·서버 재시작 금지라 실제 P1 회차의 제목·goal 을 보지 못했다. 픽스처는 실제 job_id + 가정한 제목("…마무리 N차")·goal("이어달리기: job_… 후속"). 실제 제목이 시리즈 접미 규칙에 안 맞고 goal 에 이전 job_id 도 없으면 접히지 않는다 — 배포 후 실화면 확인 필요.
- **아이폰 피클 웹뷰 미확인.** headless Chromium 만 실측.
- 티켓 높이 129.6: 스펙을 "최소 높이 대역"으로 읽어 제목 2줄일 때 128 을 1.6px 넘는 것은 그대로 뒀다.
- DAG 지도는 1440 의 302px 좌열에서 가로 스크롤된다(노드 최소 144 유지 때문). 페이지 넘침은 0.
- 직원 트리: 서버가 직원(서브에이전트) 목록을 주지 않아 "대장 → 맡은 파트" 로 그렸다. 모델 등급 칩은 모델명 패턴 추정(haiku/flash/-mini/lite=경량, sonnet/sol/pro=표준, 그 외=최상위).
- 완료 색 전이 220ms·셰이크 등 모션은 CSS 값만 확인, 프레임 단위 검증은 안 함.
- 테스트는 `verify.mjs` 하나(단위 테스트 프레임워크 추가 없음). 코드 리뷰 에이전트·커밋은 하지 않았다.

## 7. 다음 사람이 할 일

1. t7(index.html): `chef.css?v=`·`chef.js?v=` 캐시버스팅 올리고 `talkroom.js` 를 chef.js **앞**에 실으면 부팅 때 바로 마운트된다(뒤에 실려도 다음 sync 때 마운트됨).
2. 교차검수(r1·r2): `node _work/reports/2026-12-18/p2/s8/verify.mjs` 재실행 + 실서버 화면에서 P1 5회차가 실제로 접히는지 확인.
3. `_work/COLLAB_LOG.md` 한 줄 추가는 write_scope 밖이라 못 했다 — 코디네이터가 추가.
