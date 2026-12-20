읽은 스킬은 astra-playbook이다.

- 코덱스 단독 작업으로 [설치 안내](../../../README-서버이전.txt), scripts/migration의 배포 스크립트와 시험, scripts/tunnel_state.py의 선택 권한 필드를 작성했다.
- [검사 기록](../../../docs/03-plans/2026-12-20-server-migration-pack.md)에 이전 도구 20건, 터널 상태 14건 및 Windows PowerShell 5.1과 PowerShell 7.6.11 각 21개 사전 점검, 7개 파서 결과를 남겼다.
- 상태 파일 갱신 시 빈 백업 경로 오류를 수정하고 한글 경로의 연속 저장과 모의 예약작업 상태 검사를 추가했다.
- 운영 프로세스, 터널과 예약작업은 변경하지 않았다. 실제 설치, 운영 전환과 재부팅 복구는 미검증이다. main 병합 후 별도 장비에서 확인한다.
