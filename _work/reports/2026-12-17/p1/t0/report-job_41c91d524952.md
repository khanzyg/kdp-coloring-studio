읽은 스킬 — astra-playbook, threejs-scene-setup, gsap-core, pixelfx, game-feel, design-taste-frontend, verification-before-completion. 배정은 코덱스 지피티 6.3 아스트라, 실제 세부 모델·추론 강도는 미확인.

# P1 계약·복구 승계 보고서 · t0

2026-12-17 KST · 코덱스 · `job_41c91d524952` · **이관 및 정적 검사 통과**

정본은 `docs/03-plans/2026-12-17-uiux-master-spec.md` §2-2·2-3, §5-2·5-3, §7·8이다. S1~S3 구현 5개와 기존 증빙 8개 모두 원본 그대로 이관했다. 누락 0개. S2의 `v5.js`는 재작성하지 않았다.

## 이관 근거

- 원본은 현재 작업 트리 기준 `../../../../../../_work/chef/jobs/job_53506ec5fbee/worktrees/shared/`이다.
- 대상은 `_work/chef/jobs/job_41c91d524952/worktrees/shared/`이다. 보조 후보 `job_632ab0f71b04/worktrees/shared/`의 S1 두 파일도 해시가 같았다. 보조 후보에서 복사한 파일은 없다.
- 표의 경로는 두 작업 트리 기준이다. 기존 `t0/report.md`만 [이전 t0 보고서](report-job_53506ec5fbee.md)로 보존하고, 지정된 `t0/report.md`에는 이번 결과를 기록했다.

| 원본 경로 | 이관 경로 | 원본 SHA-256 | 이관본 SHA-256 | 판정 |
|---|---|---|---|---|
| `ai-office-mini/webgl-diag.js` | 동일 | `3089bb023017668f14e5821b07d1923a86616970eb176ecc13e4704b5fb995d0` | `3089bb023017668f14e5821b07d1923a86616970eb176ecc13e4704b5fb995d0` | 일치 |
| `ai-office-mini/index.html` | 동일 | `72d490fcdefaf6eebe5ef2a4367ae62e69a9fc2e7e635823e432bf5b9e0fd269` | `72d490fcdefaf6eebe5ef2a4367ae62e69a9fc2e7e635823e432bf5b9e0fd269` | 일치 |
| `ai-office-mini/v5.js` | 동일 | `1a1a52029243e71d26587665ed44ab87510402dfa85c864f41c2e21cb1ec9cc0` | `1a1a52029243e71d26587665ed44ab87510402dfa85c864f41c2e21cb1ec9cc0` | 일치 |
| `ai-office-mini/design-tokens.json` | 동일 | `782ea5331da34f2238b1d8b1a6d739c3820a0f582ace3c9188baf332b0cc5c8f` | `782ea5331da34f2238b1d8b1a6d739c3820a0f582ace3c9188baf332b0cc5c8f` | 일치 |
| `ai-office-mini/tokens.css` | 동일 | `4ca1f78478ea7fef6d6d04ccaffc3b1af19c6eb2c0735fd5a4a2ff38c888ea19` | `4ca1f78478ea7fef6d6d04ccaffc3b1af19c6eb2c0735fd5a4a2ff38c888ea19` | 일치 |
| `_work/reports/2026-12-17/p1/t0/report.md` | `_work/reports/2026-12-17/p1/t0/report-job_53506ec5fbee.md` | `a5e983b00c1d7fda54e6104b1eddf2452f69429b29d8f5f85e2f83b59a0527db` | `a5e983b00c1d7fda54e6104b1eddf2452f69429b29d8f5f85e2f83b59a0527db` | 일치 |
| `_work/reports/2026-12-17/p1/t1/entry-390.png` | 동일 | `2785e7b69cb93e344312367b37163270e0ccf2713303e35896891b7f2a415831` | `2785e7b69cb93e344312367b37163270e0ccf2713303e35896891b7f2a415831` | 일치 |
| `_work/reports/2026-12-17/p1/t1/panel-390.png` | 동일 | `80f59a31a7c5c9e963b1f9d203f7b7bc585a5eef949be5a6241c81c028f2e6b5` | `80f59a31a7c5c9e963b1f9d203f7b7bc585a5eef949be5a6241c81c028f2e6b5` | 일치 |
| `_work/reports/2026-12-17/p1/t1/report.md` | 동일 | `9f9eeec8960fd97933766de57e27518b9a30e8875040cb01c543b392ddefb457` | `9f9eeec8960fd97933766de57e27518b9a30e8875040cb01c543b392ddefb457` | 일치 |
| `_work/reports/2026-12-17/p1/t1/webgl-disabled-390.png` | 동일 | `7a5329f145e718ebfd52a3234c24d78f0ca4ac702129c3944543a856e516c777` | `7a5329f145e718ebfd52a3234c24d78f0ca4ac702129c3944543a856e516c777` | 일치 |
| `_work/reports/2026-12-17/p1/t2/report.md` | 동일 | `64cb11d18914bf95ef82f3c91a50ab45a28abaddf9cdd953ace15538a31383f9` | `64cb11d18914bf95ef82f3c91a50ab45a28abaddf9cdd953ace15538a31383f9` | 일치 |
| `_work/reports/2026-12-17/p1/t3/report.md` | 동일 | `a993855d526719f2fba9ca1945ea70ace739c8dc57380a4c6e0cceb55229569f` | `a993855d526719f2fba9ca1945ea70ace739c8dc57380a4c6e0cceb55229569f` | 일치 |
| `_work/reports/2026-12-17/p1/t3/verify_tokens.py` | 동일 | `172aa909d29c1de50fae496902b5e9b06d267b306bc21ac1bd0b828474263306` | `172aa909d29c1de50fae496902b5e9b06d267b306bc21ac1bd0b828474263306` | 일치 |

## 코덱스 자체 검사

| 검사 | 확인한 결과 |
|---|---|
| `node --check ai-office-mini/webgl-diag.js` | 종료 코드 0 |
| `node --check ai-office-mini/v5.js` | 종료 코드 0 |
| HTML 변경 범위 | 1815행 `<div id="webgl-diag"></div>`와 5157행 `<script src="webgl-diag.js"></script>`만 추가. 5158행에서 v5 로드. 두 줄을 메모리에서 제거한 바이트열의 SHA-256이 이관 전 `d6f4b58ce2e4b2124c0de54ccbb59f3eb4f0723fe02f5f139f368f8e9e4e4969`와 일치했다. |
| S2 정적 대조 | `v5.js` 624행 DPR 상한 2, 631~633행 컨텍스트 해제·폐기·요소 제거 순서 확인. 640~644행 옵션은 antialias 참과 거짓 순이며 alpha는 거짓이다. canvas와 powerPreference 지정 없음. |
| Python JSON 파싱 | `json.loads` 성공. `primitive`, `semantic`, `component` 3계층과 `semantic.dark`, `semantic.light` 확인. JSON component 내부 직접 기재한 16진 색상 0개. |
| 디자인 값 | §5-2 색상 7개와 §5-3 상태색 6개를 테마별로 JSON과 CSS 변수 참조까지 대조했다. 다크 13/13, 라이트 13/13 일치. |
| CSS 선언 | `--tone-*` 6종(idle, running, reviewing, done, failed, approval), `--id-*` 6종(codex, claude, gemini, grok, mungchi, muse) 확인. |

### 규격 8 · 진단 패널

`Select-String`으로 `webgl-diag.js`의 기존 t1 기준 8개 항목을 대조했다.

| 항목 | 구현 근거(행) | 판정 |
|---|---|---|
| 리비전 | 73, 109 · THREE.REVISION | 확인 |
| 생성 직전 크기 | 74, 100, 110 · getBoundingClientRect와 너비·높이 | 확인 |
| 숨은 조상 | 75, 103, 111 · getComputedStyle과 display:none | 확인 |
| 시도 옵션 | 57, 76~77, 112~115 · antialias, alpha, powerPreference, canvas, DPR 상한 | 확인 |
| 상태 원문 | 79, 135~139 · 생성 오류·손실 이벤트의 statusMessage | 확인 |
| 렌더러 오류 전문 | 78, 177~181, 193~196 · THREE.WebGLRenderer 콘솔 메시지와 예외 | 확인 |
| 활성 컨텍스트 수 | 85, 127~147 · liveCount와 손실·복구 반영 | 확인 |
| 시각 | 86, 109 · 마지막 시도와 시도별 ISO 시각 | 확인 |

`ai-office-mini/index.html`에서 일반 사무실 또는 총괄셰프 상단 **진단**을 누르고 **전체 복사**를 선택한다. 패널 본문과 복사 대상은 동일한 textContent다(92, 225~238행). 버튼 눌림과 동작 줄이기 설정을 유지했다(16~18행). threejs와 gsap은 단일 이름 스킬이 없어 설치된 세부 스킬을 참조했다. 새 효과·의존성은 추가하지 않았다.

기존 PC 크롬 390×844 캡처 3개를 열어 확인했다. [진입 화면](../t1/entry-390.png) · [진단 패널](../t1/panel-390.png) · [WebGL 비활성화](../t1/webgl-disabled-390.png). 성공 캡처의 canvas 직접 전달과 high-performance 옵션은 S2 이전 기록이다.

## 미확인 및 후속 검수

- 이번 t0에서는 브라우저를 재실행하지 않았다. 아이폰 오류 원문과 캡처, 재진입 20/20, 탭 왕복 30회 실패 0건, 컨텍스트 1개 유지는 실기 확인이 필요하다.
- `index.html`에 `tokens.css` 직접 연결이 없다. 토큰의 실제 화면 적용 및 390/1440px 넘침은 미확인이다.
- §5-3 본문은 22개 상태를 요구하지만 표에 명시된 키는 18개다. 승계본 toneMap은 표의 18개와 일치하고 stopped는 idle이다. S5에서 나머지 키를 실제 상태와 대조해야 한다.
- S1·S2 보고서상 제작자는 코덱스이고 S3는 제미나이다. §7의 S3 계획 담당과 차이가 있으므로 교차검수 배정 시 실제 제작자를 제외한다. S4·S5와 r1~r4는 이번 t0 범위 밖이다.
- 서버 재시작·종료, 푸시, 설치, three 교체, world3d.js 수정은 수행하지 않았다.
