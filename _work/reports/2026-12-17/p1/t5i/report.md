읽은 스킬 — astra-playbook, debugging-and-error-recovery, fp-check, sota-async-concurrency, sota-javascript-typescript, verification-before-completion, threejs-scene-setup, gsap-core, pixelfx, game-feel, design-taste-frontend. 공용 폴더에 threejs·gsap 단일 파일은 없어 세부 스킬을 참조했다.

# P1-S5 t5i · 피트월 조회 복구

2026-12-18 KST · 코덱스 단독 수정·자체 검증. 요청 모델은 GPT-6.3 아스트라. 실제 세부 모델·추론 강도는 미확인. 제미나이 r4 독립 판정 대기.

- 기준은 `docs/03-plans/2026-12-17-uiux-master-spec.md` §1, §5-1~6, §7 P1-S5다. 화면 진입은 `ai-office-mini/index.html`의 총괄셰프 모드에서 관제 버튼을 누른다.
- `job_2ecbd5b048b4/worktrees/shared`의 두 파일을 복사하고 원본과 해시를 대조했다. t5g 보고서의 SHA-256과도 일치했다. CSS는 `52bb40adec007cc6a987c4b1fbb176421141a4081234008b26683f83864a2a99`, JS는 `ecbefea02b9c093493678aa217476bdb9f839dc5ae676adddfe1d4d7e838a3c3`이다.
- `job_00eb53b270b9`의 지정 위치에는 r4/review.json이 없었다. t5h/report.md는 참고만 했다. `job_2ecbd5b048b4`의 `_work/reports/2026-12-17/p1/r4/review.json`에서 R4-1~5 통과 근거, R4-6과 R4-7 차단 판정을 확인했다.

## R4-6 대응표

| 요구 | 최종 위치 | 처리 및 확인 |
|---|---|---|
| 숨김·복귀 | chef.js 2603~2626 `setQueriesPaused`, 2768~2782 | visibilitychange·pagehide·pageshow가 같은 함수를 부른다. 같은 상태의 반복 이벤트는 무시한다. |
| 프로젝트 | chef.js 812 `openSheet`, 2441~2481 `setProjectsBusy`·`abortProjects`·`loadProjects` | 요청 번호를 먼저 무효화하고 중단을 기록한다. 열린 시트는 복귀 시 한 번, 닫힌 시트는 다시 열 때 한 번 조회한다. 빈 목록도 조회 완료로 구분한다. 성공·실패·취소·중단 시 로딩 문구와 aria-busy를 해제한다. |
| 피트월 상세·승인 상태 | chef.js 899~966 `abortSync`·`sync`, 2603 `setQueriesPaused` | 진행 중이거나 다음 조회를 예약한 sync만 한 건 재개한다. 이전 세대 응답을 무시한다. 승인·거절 POST는 재발행하지 않는다. |
| 전략·편집 보존 | chef.js 2073~2148, 2224~2308, 2309~2322, 2350 이하 | 티켓 발급 POST는 유지한다. 중단한 GET은 기존 티켓과 새 AbortController로 재개한다. reqId·티켓·inFlightId 확인 전에는 응답을 반영하지 않는다. 기존 편집 보호를 유지한다. |
| 숨김 중 예약 차단 | chef.js 404, 676, 793, 912, 2103, 2210, 2519, 2821 | 취소한 요청의 제한 시간과 폴링·경과 타이머를 정리한다. 숨김 중 안내·포커스 예약도 막는다. |

## 자체 실측

Node.js v24.19.0의 vm에서 두 버전의 chef.js를 메모리로 실행했다. DOM·fetch·앱 타이머는 모의 구현을 사용했다. 실행 사본에 상태 확인용 접근자만 삽입했다. 취소 신호를 무시하는 이전 응답도 강제로 도착시켰다. 최종 검사 종료 코드 0.

| 시험 | 관측값 | 판정 |
|---|---|---|
| 수정 전 R4-6 | 첫 projects GET 중 관제 열기, 숨김, 복귀 후 sync만 재발행. projects 추가 GET 0회, 프로젝트 조회 중… 잔류 | 재현 |
| 수정 후 R4-6 | 숨김 이벤트 2회와 pagehide, 복귀 이벤트 2회와 pageshow. projects 추가 GET 1회, 공용 sync 추가 GET 1회. 복귀 시작부터 로딩 해제와 fresh-A·fresh-B 버튼 HTML 확인까지 **52.01ms**. 응답 지연 설정 35ms 포함. aria-busy=false, 진행 플래그 해제. 완료 뒤 다시 숨김·복귀 시 projects 추가 0회 | 통과 |
| 이전 응답과 예외 | 새 요청 진행 중 옛 projects 200·sync 502 도착 후 새 로딩과 진행 플래그 유지. 빈 배열·502·취소 코드·모드 전환 후 로딩 잔류 0건. 닫힌 시트는 복귀 시 0회, 열 때 1회 | 통과 |
| R4-5 | A 취소 후 B 제안을 편집하고 A의 200·502를 각각 늦게 전달. 두 조건 모두 B GET 총 1회, 입력값과 편집 버퍼 일치, 경과 표시 숨김 | 통과 |
| 전략·승인 | 예약 중·POST 중·GET 중 숨김 각각 티켓 POST 총 1회, 복귀 GET 추가 1회. 동일 티켓의 옛 응답도 무시. 승인 대기 중단 후 옛 sync가 승인 상태를 지우지 못했고 새 sync만 반영. 측정한 숨김 구간 내 타이머 생성 0회 | 통과 |

## 최종 파일과 검증 한계

- `ai-office-mini/chef.js` SHA-256 `2a139a05f67c7eb59552f787f74898870951b0085c4deda9ffb8ecdb09984a60`. `node --check ai-office-mini/chef.js` 종료 0. JPEG용 흰 배경의 색상 표기만 white로 바꿨다.
- `ai-office-mini/chef.css` SHA-256 `6ae396661de109dd2c8a7bf7746c368223bd4498ee84eccc063080d76795222e`. R4-7 대응으로 모바일 승인 행이 보일 때 안내를 하단 탭과 96px 엄지 영역 위로 옮기고 터치 가로채기를 막았다. 이 규칙을 제외한 CSS는 검수본과 일치한다.
- CSS·JS raw hex 각각 0건. tokens.css 가져오기와 공통 변수 83종 참조 확인. 3열 변수와 6톤 매핑은 원본 대조 일치. 그래픽·서버·의존성 변경과 푸시 없음.
- 미확인 범위는 브라우저 실제 렌더링·스크린숏, R4-7의 390×844 중앙 탭, 실기기 백그라운드·안전영역·키보드, 운영 서버 왕복, 전체 통합 회귀다. 위 시간은 Node 모의 응답 기준이다. 제미나이 r4에서 열린 관제의 첫 조회 복귀와 안내 중 승인·거절 버튼을 독립 검수한다.
