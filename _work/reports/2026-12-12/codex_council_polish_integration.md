읽은 스킬 · 아스트라 플레이북, 카운슬 루프 및 발언 규약

# 회장 인계·취소 설치 검증

코덱스 통합 담당에게 아스트라 6.2·높음으로 배정했다. 러너 정본 커밋은 `b61d175a4601141ca5ea05d7d60c0f386592c325`다. 이 커밋에서 설치 파일을 추출했다. Windows에서 스킬의 실제 사용 진입점과 임시 HTTP 사무실을 실행하고 선택 근거와 종료된 프로세스를 검사했다.

| 실행 경로 | 명령 또는 검사 | 결과 |
| --- | --- | --- |
| 설치 PATH | `council-loop selftest` | 72/72 |
| yg-devkit 복제본의 스킬 scripts | `python -B -X utf8 council_runner.py selftest` | 72/72 |
| 같은 복제본의 단위 시험 | `python -B -X utf8 -m unittest -v test_council_runner` | 72/72 |
| 사무실 복제본의 scripts | `COUNCIL_LOOP_TEST_RUNNER` 없이 `python -B -X utf8 -m unittest -v test_office_loop` | 설치본 10/10 |
| 같은 사무실, 독립 러너 | `COUNCIL_LOOP_TEST_RUNNER`에 복제본의 `scripts/council_runner.py` 절대 경로를 지정해 위 시험 반복 | 체크아웃 10/10 |
| 리눅스 6.12.115-0-virt, 파이썬 3.12.16 | 지휘자가 격리 Alpine에서 같은 HTTP 시험을 설치 기본과 독립 경로로 실행 | 10/10(16.406초), 10/10(14.653초), 양쪽 종료 코드 0·건너뜀 0 |
| 회의 스킬 8개 파일 | 정본 Git 바이트, 설치 경로 5곳, 실행 중 기록한 `demo/skill-hashes.json`의 SHA-256 | 5곳 × 8개 일치 |
| 보호 대상 76개 파일 | `claudex-loop`, `avengers` 파일을 기존 `HASHES-BEFORE.txt`·`HASHES-AFTER.txt`와 설치 전후 대조 | 76/76 |

공용 설치 경로는 `~/.agents/skills/council-loop`다. 클로드·코덱스·제미나이·그록의 설치 경로는 같은 폴더에 연결된다. `~/.local/bin/council-loop.cmd`로 설치본을 실행했다. 기존 7개 파일을 기준 Git 커밋과 대조해 백업한 뒤 바뀐 파일을 반영했다.

### 가짜 대본의 실제 인계문

```powershell
$proof = "$env:USERPROFILE\council-loop-artifacts\polish-20261212-1624\final"
council-loop run --topic "추가 비용과 납기 결정" --mode relay --participants codex,grok --start codex --fake mc-handoff --board-final never --artifacts "$proof\demo" --json
```

회의 한 턴, 추가 인계 작성 한 번, 회장 결정 한 건, 대안 두 건을 확인했다. 덱스형 발언 1에서 추가 비용 3만원과 납기 이틀 연장을 인용했다. 그록은 발언 기록이 없다. 실제 공급자 호출은 0회다. 로컬 브라우저에서 인계 Markdown 원문을 열어 전체 내용을 확인했다.

- 결과와 화면은 `~/council-loop-artifacts/polish-20261212-1624/final/demo/HANDOFF.md`, `demo/HANDOFF.png`, `demo/result.json`에 있다.
- `final/` 아래에 `selftest.log`, `unit.log`, `checkout-selftest.log`, `bridge-installed.log`, `bridge-checkout.log`, `installed-sha256.json`, `protected-after.json`이 있다.
- 리눅스 원시 기록은 `final/linux.log`이며 SHA-256은 `aa9a6bb0535398976fe6195cfdd047a7d28a1f328512f71bae7bb7654ee3107c`다.
- 이전 설치와 보호 파일 기준은 상위 증거 폴더의 `protected-before.json`, `install-before/`, `previous-skill-hashes.txt`에 보관했다. 공용 최신 목록은 `~/council-loop-artifacts/skill-hashes.txt`다.

이번 시험은 가짜 공급자 및 루프백 임시 브리지를 사용했다. 운영 UI는 배포하지 않았다. 화면은 생성된 인계문을 로컬 브라우저에서 연 모습이다. 운영 재시작과 실제 유료 회의 검증은 시행하지 않았다.
