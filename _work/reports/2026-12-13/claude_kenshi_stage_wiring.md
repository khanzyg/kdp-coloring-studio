# 검객 무대 2단계 — 무대 연결 (클로드, 2026-12-13 KST)

읽은 스킬: 없음(프로젝트 `AGENTS.md`와 기존 `stage.js`·`world3d.js` 계약만 따름). 직원 위임 없음 — 지휘자 대화(클로드 페이블 5.2)가 직접 수정.

## 한 일
- `desktop/stage/index.html`: `world3d.js` 뒤에 `world_ken.js` 로드, 커맨드 스트립에 `#btn-world` 버튼.
- `desktop/stage/world3d.js`: `setPaused(v)` 추가, `animate()`가 멈춤 상태면 그리지 않음.
- `desktop/stage/stage.js`: `resolveWorld(query, stored)`(주소 `?theme=` > 저장값 `stage.theme.v1` > 메카), `applyWorld(name)`, 버튼·`W` 키 전환, `MungchiStage.setWorld(name)` / `world`. 스냅숏·막·성능 모드·대본은 활성 세계에만 전달. 검객은 처음 고를 때만 초기화하고, 실패하면 메카에 남는다.
- `desktop/stage/stage3d.css`: 비활성 세계 캔버스 숨김.
- `desktop/tests/stage_logic.test.js`: 세계 선택 시험 5건 추가.

## 검사 결과
- `node desktop/tests/stage_logic.test.js` → 36 passed (기존 31 + 신규 5).
- 헤드리스 크롬(플레이라이트 1.65, 소프트웨어 WebGL, `file://`)에서 확인:
  - 기본은 메카, `W` 키 → 검객(메카 멈춤·`gl-canvas` 숨김·버튼 라벨 `🤖 메카`), 버튼 클릭 → 메카 복귀(검객 멈춤).
  - `?theme=ken` 진입, 저장값만으로 재진입 모두 검객으로 열림. 페이지 오류 없음.
  - 화면: `stage_world_ken.png`(검객), `stage_world_mecha.png`(메카) — 이 폴더.

## 못 한 것 · 확인 안 된 것
- 실제 스냅숏(`/api/live`)이 흐르는 상태의 검객 세계: `file://`이라 폴링이 실패해 대기 막만 봤다. 전환 뒤 막(실행·회의·피날레·차단)·말풍선·검기 전달은 코드 경로만 있고 화면 확인은 못 했다.
- 일렉트론 셸 안에서의 전환, 실제 GPU에서의 성능.
- 첫 검수 실행 한 번에서 `?act=council` 부팅 1.5초 시점에 `data-3d="0"`이 찍히고 검객 캡처가 어둡게 나왔다. 같은 조건 재실행에서는 재현되지 않았다(원인 미확인).

## 다음 행동
1. 브리지(8765)에 붙은 실제 무대에서 `W`로 전환해 5막·말풍선 확인.
2. PR 검수 후 회장 승인으로 머지(이 작업에서는 머지하지 않음).
