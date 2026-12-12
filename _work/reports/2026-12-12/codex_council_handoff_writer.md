읽은 스킬 · 아스트라 플레이북, 카운슬 루프 및 발언 규약

# 회장 인계 작성자

코덱스 인계 담당에게 아스트라 6.2·높음으로 배정했다. 인계는 실제로 발언한 가용 로컬 참가자에게 읽기 전용으로 한 번 요청한다. `--handoff-writer off`로 이 호출을 생략할 수 있다. 합의·선택·대가·추천·결정 요청에 붙는 인용의 원문과 턴·발언자를 검사한다. 실패하면 `writer_failed`와 오류 종류를 남기고 원 발언을 보존한다.

- yg-devkit의 `.agents/skills/council-loop/scripts/council_handoff.py`, `council_runner.py`, `test_council_runner.py`에 구현과 회귀 시험을 담았다.
- 담당자 실행 결과는 `python -B -X utf8 scripts/council_runner.py selftest` 72/72였다. 통합 담당자가 설치 PATH와 독립 체크아웃에서 각각 72/72를 재확인했다.
- 가짜 대본은 토론 한 턴과 별도 기록자 호출 한 번으로 하나의 결정과 두 대안을 냈다. 유료 공급자의 실제 응답 품질은 검증 범위 밖이다.
