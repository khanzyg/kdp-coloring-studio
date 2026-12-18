# PC 앱 통합 톡방 승계 아카이브 보완 보고서 (M1)

- 일시: 2026-12-18 13:4x KST
- 담당: 제미나이 (요청 모델 `gemini-4-neon`, 설정 표시: 제미나이 4 네온 · 높음)
- 작업 기준: `main` (`94164df`) 공유 워크트리
- 범위: `scripts/office_ui/js/office-talk-supersede.js`, `scripts/pc_office_ui.html`, `scripts/test_office_ui_talk.py`, `_work/reports/2026-12-18/pcapp/m1/report.md`

## 1. 변경 요약

`scripts/office_ui/js/office-talk-supersede.js` 의 `supersededMap(jobs)` 후속 간선(`old → new`, 더 최신 `new` 방향) 조건에 결정적 판정 간선 2개를 추가했다. 기존 간선 2개(`refs[n].has(rows[k].job_id)`, `seriesKey` 동일), `SUPERSEDABLE` 목록, `doneHeir` 재귀, `demote`·`isSupersededRow`, 탭 카운트/승인대기 제외, UI 문구는 변경하지 않았다.

1. **공통 선행 참조 (`sharesRef`)**
   - `old` 와 `new` 의 `(goal + " " + title)` 에서 추출한 `job_[0-9a-f]{12}` 집합(`Set`) 교집합이 비어 있지 않으면 `old → new` 간선을 연결한다.
   - 예: `job_4aa8eb4e511a`(needs_human) 와 `job_22b058f4971f`(done) 은 모두 `job_1f285c62257f` 를 언급 → 간선 연결 → `job_4aa8eb4e511a` 는 `heir = job_22b058f4971f` 로 승계 완료.
2. **같은 가족 접두 (`familyKey`)**
   - 제목을 소문자 변환 후 문장부호(`—·:-()[]`)를 공백으로 치환·정규화해 첫 두 낱말을 취하고, 두 낱말 글자 수 합이 4자 이상일 때만 키로 사용한다(`words.length < 2` 또는 4자 미만이면 `""`).
   - `OfficeTalkArchive.familyKey` 로도 노출해 단위 검증이 가능하게 했다.
   - 예: `pc앱 s3` 가족(`job_c5fe594b4b49` → `job_1f285c62257f` → `job_4aa8eb4e511a` → `job_22b058f4971f`)이 체인으로 연결되어 앞 3건 모두 `heir = job_22b058f4971f` 로 승계 완료.

## 2. 실서버 22건 데이터 검증 (`node`)

로컬 저장소 `_work/chef/jobs/job_*/job.json`(읽기 전용, 진행 중인 현재 회차 `job_efb462524d90` 제외한 13:40 KST 기준 22건)에 수정된 `scripts/office_ui/js/office-talk-supersede.js` 를 직접 실행했다.

| 항목 | 결과 | 비고 |
| --- | ---: | --- |
| 전체 회차 | 22건 | `created_seq` 1~22 |
| 승계 완료 (`supersededMap`) | 15건 | 기존 13건 + `job_c5fe594b4b49`·`job_4aa8eb4e511a` 2건 해소 |
| 살아 있는 스레드 (`live`) | 7건 | `done` 6건 + `stopped` 1건 |
| 살아 있는 `SUPERSEDABLE` 잔여 | 0건 | `needs_human`/`failed` 잔여 없음 |

### 승계 완료 15건 및 계승 회차(`heir`) 매핑

| 옛 회차 (`job_id`) | 상태 | 계승 회차 (`heir`) | 연결 근거 |
| --- | --- | --- | --- |
| `job_c5fe594b4b49` | failed | `job_22b058f4971f` | `familyKey: pc앱 s3` → 체인 |
| `job_1f285c62257f` | failed | `job_22b058f4971f` | `direct_ref` (`4aa8`/`22b`) |
| `job_4aa8eb4e511a` | needs_human | `job_22b058f4971f` | `shared_ref: job_1f285c62257f` (+ `familyKey: pc앱 s3`) |
| `job_67bba5e6d70c` | needs_human | `job_0c6191c0fdd6` | `direct_ref` |
| `job_55e2c514ff79` | needs_human | `job_4883b96a1d91` | `direct_ref` (+ `familyKey: pc앱 통합`) |
| `job_df07a1b649cf` | needs_human | `job_93e727a9a0b3` | `direct_ref` (+ `familyKey: uiux p2`) |
| `job_d223d4a86e8c` | needs_human | `job_93e727a9a0b3` | `direct_ref` (+ `familyKey: uiux p2`) |
| `job_8ac4af4571c7` | failed | `job_14808cb3ca18` | `direct_ref` (P1 체인 8건) |
| `job_632ab0f71b04` ~ `job_00eb53b270b9` (7건) | failed/needs_human | `job_14808cb3ca18` | `direct_ref` (+ `familyKey: uiux p1`) |

### 살아 있는 스레드 7건

- `job_22b058f4971f` (`done`) — PC앱 S3 수정 이어달리기
- `job_50bface05acf` (`done`) — 우체통 sync 자격증명 오탐 수정
- `job_0c6191c0fdd6` (`done`) — 터널 이어달리기
- `job_4883b96a1d91` (`done`) — PC앱 통합 톡방 이어달리기
- `job_93e727a9a0b3` (`done`) — UIUX P2 이어달리기 2차
- `job_14808cb3ca18` (`done`) — UIUX P1 마무리 6차
- `job_96e1dc7fc236` (`stopped`) — `[뭉치 연결 확인] 즉시 철회`

### 다른 가족 오연결 점검

- `uiux p1` ≠ `uiux p2`: 서로 엮이지 않음(P1 8건은 `job_14808cb3ca18`, P2 2건은 `job_93e727a9a0b3`).
- `pc앱 통합` ≠ `pc앱 s3`: 서로 엮이지 않음(`job_55e2c514ff79` → `job_4883b96a1d91`, S3 3건 → `job_22b058f4971f`).
- `터널 1→2→3` ≠ `터널 이어달리기`: 가족 접두로 묶이지 않고 `direct_ref` 로만 연결.
- 현재 실행 중인 `job_efb462524d90`(23건 전체)을 포함해도 승계 완료 15건·`live` 8건(`job_efb462524d90` 추가)·`SUPERSEDABLE` 잔여 0건 유지.

## 3. 자동화 검증 결과

- `python -B scripts/build_office_ui.py` → `scripts/pc_office_ui.html` (1,140,137 바이트) 조립 완료
- `python -B scripts/build_office_ui.py --check` → `[같음]`
- `node --check scripts/office_ui/js/office-talk-supersede.js` → 통과 (종료 코드 0)
- `scripts/test_office_ui_talk.py`: 10건 통과 (`test_supersede_shared_ref_and_family_prefix_edges` 신규 추가 — `familyKey` 단위, 간선 ① 단독, 간선 ②·가족 격리, 실서버 22건 fixture 검증 포함)
- `scripts/test_office_ui_build.py`: 4건 통과
- `scripts/test_office_panel_layout.py`: 5건 통과
- `scripts/test_office_routes.py`: 6건 통과
- 합계 25건 OK, 실패 0건.
- 위생 확인: `__pycache__` 0건, `*.pyc` 0건, 작업트리 임시 파일 0건, 8765·8770 재시작 없음, `git push` 없음, 서버 파일 변경 없음.

## 4. 미확인 범위

- 실서버(8765) 재시작 금지 원칙에 따라 배포 후 실제 브라우저 화면에서의 재렌더링은 확인하지 않았다(로컬 JS 단위·조립 HTML·실서버 22건 데이터 기준 검증 완료).
