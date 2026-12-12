# PC 협업사무실 공용 스킬표

2026-12-11 작업 이력 복원 및 동시 작업 상태 점검 기준이다. 공용 스킬 원본은 `~/.agents/skills/`에 있다.

| 작업 | 담당 | 읽은 스킬과 기준 | 산출물 | 합격 조건 |
| --- | --- | --- | --- | --- |
| 작업 저장·복원, 목록과 라이브 API, 데스크톱 무대 표시 | 코덱스 서버 담당 · 솔 6.2 높음 | `astra-playbook/SKILL.md`, `claudex-route/SKILL.md`, `astra-playbook/references/quality.md` | `scripts/pc_office_server.py`, `desktop/stage/{stage,console,roster}.js` | 완료 결과 조회, 재시작 중단 구분, 200건 보관, 여러 작업의 좌석과 초점 작업 응답 수가 실제 상태와 일치 |
| 독립 회귀 검사 | 코덱스 검증 담당 · 솔 6.2 중간 | `astra-playbook/SKILL.md`, `claudex-route/SKILL.md` 기준으로 임시 데이터에서 검증 | `scripts/test_office_reliability.py`, `scripts/test_office_bridge.py`, `desktop/tests/stage_logic.test.js`, 검증 보고서 | 기준 커밋의 재현과 수정 후 결과를 대조하고 임시 브리지의 API와 화면을 검사 |
| 통합 판정 및 운영 반영 검토 | 코덱스 지휘자 | `astra-playbook/SKILL.md` 검증과 인계 기준 | 통합 보고 | 지정 작업장·근거·운영 반영 여부 확인 |

## 2026-12-12 회장 인계와 회의 취소

| 작업 | 단독 담당 | 스킬 원본 및 기준 | 산출물 | 검증 |
| --- | --- | --- | --- | --- |
| 발언 근거가 있는 회장 인계 | 코덱스 아스트라 6.2 · 높음 | `~/.agents/skills/astra-playbook/SKILL.md`, `~/.agents/skills/council-loop/SKILL.md`, `council-loop/references/protocol.md` | 작성자 코드와 단위 시험 | 인용 출처, 대가, 시간·횟수 제한, 실패 및 생략 표시 |
| 어댑터와 자식 프로세스 취소 | 코덱스 아스트라 6.2 · 매우 높음 | 같은 플레이북·회의 스킬 및 러너·사무실 취소 코드 | 취소 코드와 수명 시험 | 러너·어댑터·후손 종료 및 완료한 턴 보존 |
| 설치·문서·통합 회귀 | 코덱스 아스트라 6.2 · 높음 | 같은 플레이북·회의 스킬·발언 규약 | 회의 스킬 문서, 설치 해시, 독립 시험 기록 | 설치본 및 독립 복제본의 사무실 시험, 가짜 인계 재현, 보호 파일 76개 대조 |
