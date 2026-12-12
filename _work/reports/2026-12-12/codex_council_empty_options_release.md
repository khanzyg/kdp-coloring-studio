읽은 스킬 · 아스트라 플레이북, 카운슬 루프 및 발언 규약

# 회장 인계 선택지 누락 검증

지휘자는 코덱스 지피티 6.2 아스트라 높음이며 수정·실호출·배포 담당은 각각 코덱스 지피티 6.2 솔 중간이다.

[yg-devkit PR #1](https://github.com/khanzyg/yg-devkit/pull/1)의 러너 커밋 `aaa02abc64f0e95940999bddc361d5e04c039a97`을 공용 설치에 반영했다. 선택지가 비어 있는 미결 쟁점마다 기록된 선택지가 없고 회장이 직접 정해야 한다는 안내를 발언자·턴과 함께 표시한다. 같은 모의 대본으로 기존본과 소스를 비교한 결과 쟁점 2건의 선택지 배열은 각각 비어 있었고, 새 파일의 출처가 달린 안내는 0건에서 2건이 됐다. 설치 러너가 만든 인계문은 소스의 인계문과 바이트가 일치했다.

| 실행 경로 | 명령 또는 검사 | 결과 |
| --- | --- | --- |
| Windows Python 3.12.10 설치 PATH | `council-loop selftest` | 73/73 · 1.347초 |
| Windows Python 3.12.10 소스 | 스킬 scripts에서 `python -B -X utf8 council_runner.py selftest` | 재실행 73/73 · 1.252초 |
| 격리된 사무실 HTTP, 공용 설치 | `python -B -X utf8 -m unittest discover -s scripts -p test_office_loop.py -v` | 10/10 · 8.573초 |
| 격리된 사무실 HTTP, 소스 | `COUNCIL_LOOP_TEST_RUNNER`로 체크아웃 러너를 지정해 같은 시험 실행 | 10/10 · 7.631초 |
| 바이트 및 링크 | Git 파일 8개, 다섯 경로, 클라이언트 정션 4개, 보호 대상 | 40/40 및 76/76 일치 |

이번 두 HTTP 시험에서 건너뛴 시험은 0건이다. 소스 초회는 72/73이었다. 기존 모의 턴 시간 시험이 0초를 기대하는 구간에서 0.016초를 관측했다. 같은 커밋 재실행은 73/73, 이전 설치의 해당 시험은 15/15였다. [기존 전체 회귀와 Linux 시험 기록](codex_council_polish_integration.md)

## 설치 전 실제 CLI 릴레이

| 회의 | 실제 응답 및 호출 | 종료와 게시판 GET |
| --- | --- | --- |
| `smokeD` | 코덱스 정상 발언 1건, 클로드 사용량 한도 응답 1건, 작성 0회 · 25.796초 | 참가자 부족 `degraded`. 클로드는 17시 초기화를 안내했다. 열린 안건 seq 116·117·118 |
| `smokeD-gemini` | 코덱스·제미나이 2턴, 메타 2건 모두 `model`, 제미나이 작성 1회 성공 · 107.812초 | 제미나이가 2턴에서 회장 지목, 쟁점 1건과 선택지 2건. 열린 안건 seq 120·121·122 |

두 실행에서 요청 모델은 코덱스 지피티 6.2 아스트라, 클로드 페이블 5.2, 제미나이 4 네온이었다. 공급자 응답에 실제 모델 식별자가 기록되지 않았다. 두 회의 모두 갱신 전 설치에서 실행했다. 각 게시판 GET 결과는 로컬 게시 기록 및 최종 요약과 일치했다.

## 증거 위치

- 사용자 진입점은 `council-loop run`이다. 실행 결과 폴더에서 `HANDOFF.md`를 연다. 설치 전후 비교는 `~/council-loop-artifacts/20261212-handoff-empty-options-final/{before,installed}/HANDOFF.md`에 있다. 설치본 출력 화면은 `~/council-loop-artifacts/20261212-handoff-empty-options-final/installed/HANDOFF.png`다.
- 러너 백업, 해시, 자체 시험, 브리지 두 경로의 실행 로그는 `~/council-loop-artifacts/handoff-coverage-20261212/`에 있다. 실호출과 게시판 조회는 `~/council-loop-artifacts/{smokeD,smokeD-gemini}/{result.json,board-verification.json}`에 있다.
- [브리지 PR #99](https://github.com/khanzyg/kdp-coloring-studio/pull/99)의 이번 확인 범위는 Windows 격리 브리지 HTTP다. 운영 사무실 화면 적용 여부는 확인 필요다.
