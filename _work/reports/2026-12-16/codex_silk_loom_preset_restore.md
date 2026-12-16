# 운영 브릿지 프리셋 복구와 오뜨 직조소 화면 검수

읽은 스킬은 아스트라 플레이북과 완료 전 검증이다. 이번 복구 세션에서 관측한 모델은 코덱스 6.2 아스트라, 추론 강도는 높음이다. 회장의 2026-12-16 17:45 KST 정정에 따라 6.3 아스트라 울트라 지정은 해당 업그레이드 작업 지시에만 유효하다.

## 복구 증거

- 앞 작업 `job_30d6e5eca1b7`의 외부 상태는 `done`이고 코덱스 개별 결과는 `timeout`, 900.50초였다. 오류 원문은 `900초 안에 끝나지 않았습니다(--timeout 으로 늘릴 수 있음).`이다.
- `git show --stat 62acb05`로 공용 설정 추가 및 실행기·테스트 변경을 확인했다. `git revert --no-commit 62acb05` 실행 후 세 경로만 커밋한 결과는 `71250bd`다.
- `git diff --exit-code 58834fe 71250bd -- council.config.json scripts/local_council.py scripts/test_local_council.py`는 출력 없이 종료 0이었다. 변경 전에는 루트 오버라이드 파일이 없었다. `local_council.load_config`의 모델 및 명령행 추론 인수는 `gpt-6.2-astra`, `model_reasoning_effort="high"`였다. 실행 중인 8765의 `GET /health`에서도 `ok=true`, `clis.codex.model=gpt-6.2-astra`를 확인했다. 서비스 재기동은 필요하지 않았다.
- 별도 체크아웃 `codex/bridge-dec16`에 앞 작업보다 이른 고정 코드(`22626bd`, `472524d`)가 남아 있다. 운영 main에는 포함되지 않았으며 이 브랜치를 그대로 통합하면 고정값이 재도입될 수 있다.

## 화면과 테스트

[운영 화면](http://127.0.0.1:8765/)의 상단 테마 메뉴에서 오뜨 직조소를 선택했다. [운영 캡처](codex_silk_loom_rollback_live.png)는 무대만 담았고 안건·작업 본문과 일지는 가렸다.

| 검사 | 방법 | 결과 |
| --- | --- | --- |
| 선택과 저장 | 노드 Playwright로 엣지에서 테마 선택 후 새로고침 | 기존 8종과 9번째 silk-loom, localStorage와 화면 속성 모두 유지 |
| 외부 AI 자리 | 운영 화면 확인 후 격리 입력으로 접속 상태 전환 | 운영 4석과 5번째 MUSE. 격리 입력에서 빈 자리와 외부 참여자 이름 확인 |
| 작업 상태 | 운영 화면 | 경과 02:40, 제한 잔여 12:20, 완료 예상 산정 불가, 코덱스 작업 중 |
| 예상과 동작 | 운영 HTML의 브라우저 렌더 함수에 격리 입력 | 성공 이력 90·110·130초, 경과 10초, 제한 300초일 때 예상 01:40, 제한 잔여 04:50. 표본 부족 시 산정 불가. 셔틀 애니메이션 작동, 동작 줄이기 활성 시 정지 |
| 조립과 테스트 | `python -B -X utf8 scripts/build_office_ui.py --check` | 서비스 HTML과 일치, 종료 0 |
| 실행기 | `python -B -X utf8 -m unittest discover -s scripts -p test_local_council.py -q` | 79건 통과 |
| 화면 빌드 | `python -B -X utf8 -m unittest discover -s scripts -p test_office_ui_build.py -q` | 4건 통과 |

테마 구현은 `9720823`, 이전 검수 기록은 `cf0d284`다. 이번 복구 후 테마 원본과 배포 HTML은 구현 커밋과 동일하다. 운영 화면의 완료 예상 수치는 표본 부족으로 관측되지 않아 계산 경로는 격리 입력으로 검증했다.

## 게시

`POST /api/board/top_1f9a11f746/messages`는 HTTP 201을 반환했다. `GET /api/board/top_1f9a11f746?after=287`로 메시지 `bm_96156d1adb`, 순번 288의 본문 일치를 확인했다.
