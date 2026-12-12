읽은 스킬 · 아스트라 플레이북, 카운슬 루프

# 회의 취소와 어댑터 수명

코덱스 취소 담당에게 아스트라 6.2·매우 높음으로 배정했다. 러너가 현재 어댑터의 PID를 회의 마커에 게시한다. 사무실은 대상 작업과 자식 관계를 확인해 어댑터 자손과 러너를 정리하며 완료된 턴과 기존 게시글을 보존한다.

- yg-devkit의 `.agents/skills/council-loop/scripts/council_runner.py`와 이 저장소의 `scripts/office_loop.py`, `scripts/test_office_loop.py`에 구현과 시험이 있다.
- 담당자 윈도우 결과는 `python -B -X utf8 -m unittest -q test_council_runner.RuntimeTests` 8/8, `python -B -X utf8 -m unittest -q test_office_loop` 10/10이었다. HTTP 취소, 러너 급사, 무관한 PID를 가리키는 마커를 임시 프로세스로 검사했다.
- 통합 담당자가 설치 러너와 독립 체크아웃으로 브리지 시험을 각각 10/10 재현했다. 운영 사무실의 서비스 프로세스에는 이 시험을 실행하지 않았다.
