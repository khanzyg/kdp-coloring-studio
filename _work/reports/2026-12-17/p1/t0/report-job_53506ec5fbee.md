읽은 스킬 — astra-playbook, threejs-scene-setup, gsap-core, pixelfx, game-feel, design-taste-frontend, verification-before-completion. 배정은 코덱스 지피티 6.3 아스트라, 실제 세부 모델과 추론 강도는 미확인.

# P1-S1 진단 계측 재이관 · t0

2026-12-17 KST · 코덱스 · `job_53506ec5fbee` · **이관 및 자체 검사 통과**

정본 `docs/03-plans/2026-12-17-uiux-master-spec.md` §2-2 규격 8, §2-3, §7 P1-S1에 따라 t1 원본을 승계했다. 공용 스킬의 threejs와 gsap은 설치된 세부 스킬을 사용했다. 기존 버튼 피드백과 동작 줄이기를 유지했다. 새 효과나 의존성, 폴백 구현은 없다.

## 출처와 파일

아래 경로는 현재 작업 트리 기준이다.

- t1 원본 `../../../../../../_work/chef/jobs/job_8ac4af4571c7/worktrees/shared/`
- 직전 이관본 `../../../../../../_work/chef/jobs/job_632ab0f71b04/worktrees/shared/`
- 대상 `job_53506ec5fbee/worktrees/shared/` 루트의 동일 상대 경로

양쪽에서 `git status --porcelain -- ai-office-mini`로 미추적 JS와 수정 HTML을 확인했다. 원본의 다른 미추적 파일은 제외했다. JS와 t1 증거 4개를 원본에서 복사했다. HTML은 추가 두 줄을 제외한 전체 바이트가 현재 파일과 같음을 먼저 확인하고 두 줄만 반영했다.

**원본·직전 이관본·현재 트리의 SHA-256이 6개 모두 일치한다.** 아래 t1 파일은 `_work/reports/2026-12-17/p1/t1/`에 있다.

| 파일 | SHA-256 |
|---|---|
| `ai-office-mini/webgl-diag.js` | `3089BB023017668F14E5821B07D1923A86616970EB176ECC13E4704B5FB995D0` |
| `ai-office-mini/index.html` | `72D490FCDEFAF6EEBE5EF2A4367AE62E69A9FC2E7E635823E432BF5B9E0FD269` |
| `report.md` | `9F9EEEC8960FD97933766DE57E27518B9A30E8875040CB01C543B392DDEFB457` |
| `entry-390.png` | `2785E7B69CB93E344312367B37163270E0CCF2713303E35896891B7F2A415831` |
| `panel-390.png` | `80F59A31A7C5C9E963B1F9D203F7B7BC585A5EEF949BE5A6241C81C028F2E6B5` |
| `webgl-disabled-390.png` | `7A5329F145E718EBFD52A3234C24D78F0CA4AC702129C3944543A856E516C777` |

## 검증

- `node --check ai-office-mini/webgl-diag.js`와 `git diff --check -- ai-office-mini/index.html` 모두 종료 코드 0.
- `git diff -- ai-office-mini/index.html`에서 추가 2줄, 삭제 0줄. 1815행에 `<div id="webgl-diag"></div>`, 5157행에 v5 직전 `<script src="webgl-diag.js"></script>`만 있다.
- `Select-String`으로 JS 표시부 73–79행과 85–86행에서 t1 기준 8개를 확인했다. THREE.REVISION, 생성 직전 rect, display:none 조상, 시도 옵션 및 DPR 정책, statusMessage 원문, 오류 전문, 활성 WebGL 컨텍스트 수, 마지막 시도 시각이다.
- Node 메모리 모의 시험에서 숨긴 0×0 호스트와 생성 실패를 주입했다. 8개 항목과 statusMessage 16,011자, 오류 8,247자의 끝까지 확인했다. 패널의 24,596자와 모의 클립보드 내용이 일치했다.

## 화면과 확인 한계

`ai-office-mini/index.html`에서 상단 **진단**을 누르고 **전체 복사**를 선택한다. 승계한 PC 크롬 390×844 증거를 열어 [진입점](../t1/entry-390.png), [성공](../t1/panel-390.png), [WebGL 비활성화 실패](../t1/webgl-disabled-390.png)를 확인했다. [t1 보고서](../t1/report.md)에 당시 시험 조건이 있다.

이번 t0에서는 브라우저 재실행, 배포, 아이폰 실기 및 독립 교차검수를 하지 않았다. §7의 아이폰 원문 1건과 스크린숏은 실기에서 별도 확보해야 한다. t2에서 초기화 순서와 DPR 정책 변경 시 진단 표시도 대조한다.

## t3 실패 원인

`job_8ac4af4571c7/t3/att_t3_1_0405e7.log` 마지막 20줄 확인 결과, 클로드 5시간 사용 한도 소진으로 HTTP 429가 발생했다.

