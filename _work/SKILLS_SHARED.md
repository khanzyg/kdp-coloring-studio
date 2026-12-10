# PC 협업사무실 공용 스킬표

2026-12-11 작업 이력 복원 및 동시 작업 상태 점검 기준이다. 공용 스킬 원본은 `~/.agents/skills/`에 있다.

| 작업 | 담당 | 읽은 스킬과 기준 | 산출물 | 합격 조건 |
| --- | --- | --- | --- | --- |
| 작업 저장·복원, 목록과 라이브 API, 데스크톱 무대 표시 | 코덱스 서버 담당 · 솔 6.2 높음 | `astra-playbook/SKILL.md`, `claudex-route/SKILL.md`, `astra-playbook/references/quality.md` | `scripts/pc_office_server.py`, `desktop/stage/{stage,console,roster}.js` | 완료 결과 조회, 재시작 중단 구분, 200건 보관, 여러 작업의 좌석과 초점 작업 응답 수가 실제 상태와 일치 |
| 독립 회귀 검사 | 코덱스 검증 담당 · 솔 6.2 중간 | `astra-playbook/SKILL.md`, `claudex-route/SKILL.md` 기준으로 임시 데이터에서 검증 | `scripts/test_office_reliability.py`, `scripts/test_office_bridge.py`, `desktop/tests/stage_logic.test.js`, 검증 보고서 | 기준 커밋의 재현과 수정 후 결과를 대조하고 임시 브리지의 API와 화면을 검사 |
| 통합 판정 및 운영 반영 검토 | 코덱스 지휘자 | `astra-playbook/SKILL.md` 검증과 인계 기준 | 통합 보고 | 지정 작업장·근거·운영 반영 여부 확인 |
