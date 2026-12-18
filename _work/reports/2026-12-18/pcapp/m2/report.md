# PC 앱 승계 아카이브 보완 수정 보고서 (M2 — R5-1 해결)

- 일시: 2026-12-18 13:5x KST
- 담당: 제미나이 (요청 모델 `gemini-4-neon`, 설정 표시 제미나이 4 네온 · 높음, 실제 런타임 세부 모델·추론 강도는 미확인)
- 작업 기준: `main` (`94164df`) + `job_efb462524d90` M1 승계
- 변경 범위: `scripts/office_ui/js/office-talk-supersede.js`, `scripts/pc_office_ui.html`, `scripts/test_office_ui_talk.py`, `_work/reports/2026-12-18/pcapp/m1/report.md`(승계 복사), `_work/reports/2026-12-18/pcapp/m2/report.md`

## 1. M1 승계 확인

- 원본 작업트리(`_work/chef/jobs/job_efb462524d90/worktrees/shared`)의 `write_scope` 대상 4개(`scripts/office_ui/js/office-talk-supersede.js`, `scripts/pc_office_ui.html`, `scripts/test_office_ui_talk.py`, `_work/reports/2026-12-18/pcapp/m1/report.md`)를 동일 상대 경로로 승계했다(`r5/` 는 읽기만 수행, 복사 제외).
- 승계 직후 `python -B scripts/build_office_ui.py --check` → `[같음]` 확인.

## 2. R5-1 차단 결함 수정 (`familyKey` 문장부호 토큰화)

- **원인**: `scripts/office_ui/js/office-talk-supersede.js:20-31` 의 `familyKey` 가 일부 문장부호(`[—·:\-()[\]]`)만 공백으로 치환해 `#`·`※` 같은 기호가 첫 낱말로 남고 `,` 같은 구분자가 낱말 끝에 붙었다. 이로 인해 `# UIUX P1 검수` 와 `# UIUX P2 구현` 이 모두 `# uiux` 로 합쳐져 다른 가족이 오연결되고 승인대기까지 숨겨졌다.
- **수정**:
  - `familyKey(title)` 의 정규화를 `.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim().split(" ").filter(Boolean)` 로 변경했다.
  - 문자·숫자(`\p{L}\p{N}`)를 제외한 모든 문장부호·기호·공백을 공백으로 치환해 기호만 남은 토큰을 제거하고, 비어 있지 않은 첫 두 낱말의 글자 수 합이 4자 이상(`pair[0].length + pair[1].length >= 4`)일 때만 공백 하나로 합친 키를 반환한다.
  - 기존 간선(직접 참조, `seriesKey`, 공통 선행 참조 `sharesRef`), `SUPERSEDABLE`, `doneHeir`, `demote`, `isSupersededRow`, 탭 카운트·승인대기 제외 로직은 변경하지 않았다.
- **동작 확인**:
  - `# UIUX P1 검수` → `uiux p1`, `# UIUX P2 구현` → `uiux p2` (가족 분리, 승계 0, 승인대기 유지)
  - `※ UIUX P1 검수` → `uiux p1`, `※ UIUX P2 구현` → `uiux p2` (가족 분리, 승계 0, 승인대기 유지)
  - `PC앱 S3, 검수` → `pc앱 s3`, `PC앱 S3 구현` → `pc앱 s3` (같은 가족, 정상 승계)
  - `### ※※ !!!` → `""`, `# UIUX` → `""`, `가, 나다 테스트` → `""`(합 3자), `가, 나다라 테스트` → `가 나다라`(합 4자)
- **SHA-256** (`scripts/office_ui/js/office-talk-supersede.js`): `9FA7D02F0A664060C22C7FA54DAE151D203F7C55B938A0EFB90DA069CC1A211E`

## 3. 회귀 테스트 및 실서버 22건 대조

- `scripts/test_office_ui_talk.py` 에 `test_r5_1_family_key_punctuation_and_approval_preservation` 을 추가했다.
  - `#`·`※`·`,`·기호 단독·합산 3자/4자 `familyKey` 단위 검증
  - `# UIUX P1 검수`(`needs_human` + `chef` `approval/pending`) + `# UIUX P2 구현`(`done`) 조합을 실제 `chef-unified-talk.js` 의 `utRender(true)` 모의 DOM에서 실행해 `archCount=0`, `all=3`, `crew=3`, `approval=1`, `#ut-pending="승인대기 1"` 검증
  - `※ UIUX P1 검수` + `※ UIUX P2 구현` 분리 및 승인대기 1건 유지 검증
  - `PC앱 S3, 검수` + `PC앱 S3 구현` 같은 가족 승계 검증
- 로컬 실서버 작업 기록 `_work/chef/jobs/job_*/job.json` (`created_seq` 1~22, 읽기 전용) 및 `test_office_ui_talk.py` 의 `live22` fixture 모두 동일 결과를 확인했다:
  - 전체 22건 / 승계 완료 15건 / 살아 있는 스레드 7건(`done` 6 + `stopped` 1) / `SUPERSEDABLE` 잔여 0건
  - S3 3건(`job_c5fe594b4b49`, `job_1f285c62257f`, `job_4aa8eb4e511a`) 모두 `heir = job_22b058f4971f`, 기존 13건 포함 15건 매핑 전원 불변

## 4. 자동화 검증 결과

| 실행 명령 | 결과 |
| --- | --- |
| `python -B scripts/build_office_ui.py` | 조립 완료 (`scripts/pc_office_ui.html`, 1,140,141 바이트) |
| `python -B scripts/build_office_ui.py --check` | `[같음]`, 종료 0 |
| `node --check scripts/office_ui/js/office-talk-supersede.js` | 종료 0 |
| `python -B scripts/test_office_ui_talk.py -v` | 11건 통과 (R5-1 회귀 포함) |
| `python -B scripts/test_office_ui_build.py -v` | 4건 통과 |
| `python -B scripts/test_office_panel_layout.py -v` | 5건 통과 |
| `python -B scripts/test_office_routes.py -v` | 6건 통과 |
| `git diff --check` | 이상 없음 (종료 0) |

- 합계 26건 OK, 실패 0건.
- 위생: `__pycache__` 0건, `*.pyc` 0건, 임시 파일 0건, `write_scope` 외 수정 0건, 서버 파일 변경 없음, 8765·8770 재시작·종료 없음, `git push` 없음.

## 5. 미확인 범위

- 8765·8770 재시작 금지 원칙에 따라 실서버 배포 후 실제 브라우저 화면은 미확인(Node 모의 `utRender` 및 조립 HTML·실서버 22건 데이터까지 검증).
