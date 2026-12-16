# 브릿지 직원 자동 고용 및 모델 배정 검수

2026-12-16 KST. 지휘 세션은 코덱스 6.2 아스트라 높음으로 시작했다. 보드 순번 290의 추가 지시에 따라 코덱스 6.3 아스트라 울트라가 설정 설계와 검수를 맡았다. 실행과 조사에는 코덱스 6.2 솔 중간 강도를 배정했다.

- 사용한 스킬은 아스트라 플레이북과 클로덱스 라우트다. 배정과 작업 소유권은 [공용 스킬표](../../SKILLS_SHARED.md)에 기록했다.
- 기존 작업 `job_247cf988ee69`는 운영 API에서 완료 상태였으나 답변에서 고용 승인 대기로 수정·커밋·게시가 없었음을 확인했다. 이번 작업에서 해당 기본값 변경을 인수했다.
- `12fc45f`가 공용 프리셋을 `gpt-6.3-astra`로 바꿨다. `python scripts/local_council.py --print-config`와 격리 브릿지의 HTTP `GET /health`에서 새 값을 확인했다. 회의와 실행의 최종 인수는 모두 `model_reasoning_effort="high"`였다. 실행기 단위 검사 80건이 통과했다.
- `python -B -X utf8 -m unittest discover -s scripts -p test_office_bridge.py`의 기존 화면 검사 중 `test_four_captain_autonomous_themes`와 `test_nano_studio_theme`가 실패했다. 기준 커밋 `6629651`을 임시 폴더에 풀어 두 검사에서 동일하게 `AssertionError: "const THEME_IDS = ['codex','claude','gemini','grok','nano-studio','abyss-lumen']" not found`와 `AssertionError: 'THEME <i>8</i>' not found`를 재현했다.
## 통합 결과

- `75e6d79`가 `scripts/office_job_policy.py`의 고용·상위 등급 선택 규칙을 `scripts/pc_office_server.py`의 실행·회의 경로와 `scripts/office_loop.py`, `scripts/office_loop_worker.py`의 기본 순차 회의 러너에 연결했다. 커스텀 러너를 지정한 경우 해당 러너가 정책을 관리한다. 순차 회의 러너의 개별 참가자 모델 지정은 독립적이다.
- 실행 요청은 실제 CLI 직원의 고용 기능으로 이어진다. 셸 사용이 허용된 작업에서 등급이 모호하면 `python -B -X utf8 scripts/office_job_policy.py --resolve-tier`에 허용 후보를 전달한다. 별도 고용 회신 없이 상위 후보를 선택한다. 이번 세션에서 실제 직원 배정을 수행했다. 새 정책 배포 이후의 운영 고용은 아직 관측하지 않았다.
- `7a90727`가 `scripts/office_generate_image.py`를 추가했다. 배포 후 인증된 `POST /exec`에 `{"agent":"gemini","task_kind":"image","prompt":"생성할 이미지 설명"}`을 보내면 네온 4 높음을 지정한다. 이미지 생성 도구는 나노바나나 3의 응답 모델과 형식·완료 상태를 대조하고 새 파일을 저장한다. 브릿지는 해당 작업의 영수증과 작업 폴더 안의 파일 해시·형식을 확인한다. 일반 텍스트 요청도 정책을 전달받지만 이 검사를 강제하는 경로는 명시적 이미지 요청이다.
- `python -B -X utf8 -m unittest discover -s scripts -p test_office_generate_image.py -v`는 무과금 검사 11건을 통과했다. 새 정책의 실행·루프·이미지 관련 검사 29건이 통과했다. 실행기·대기열·이미지·라우트 묶음은 119건 통과, 브릿지·루프·신뢰성 묶음 111건에서는 기존 테마 검사 2건만 실패했다. 두 묶음의 검사는 일부 중복된다. 별도 병렬 검수에서 `test_unrelated_adapter_pid_is_ignored`의 임시 폴더 정리가 `PermissionError: [WinError 32]`로 한 번 실패했고 같은 검사를 단독 재실행해 통과했다.
- 지정된 보드에 로컬 클라이언트 헤더로 `POST /api/board/top_1f9a11f746/messages`를 실행해 HTTP 201을 받았다. `GET /api/board/top_1f9a11f746?after=290`은 HTTP 200이었고 답글 `bm_86c53b96c8`, 순번 291의 본문이 게시 원문과 일치했다. [운영 화면](http://127.0.0.1:8765/)의 공유 안건에서 브릿지 업데이트·최적화 회의를 선택하면 확인할 수 있다. [실제 보드 화면](codex_bridge_routing_board.png).
- 운영은 실행 1건·대기 0건, `/health`의 공용 모델은 `gpt-6.2-astra`였다. 재시작·배포·원격 푸시·실제 이미지 호출은 수행하지 않았다. 유휴 배포 시 실행·대기 0건을 원자적으로 확인한 뒤 새 운영 `/health`의 모델과 다음 인증 실행의 정책을 검증한다. 이미지 과금·실제 제공자 응답은 승인된 실제 생성 작업에서 확인한다.

6.3 아스트라 울트라의 최종 검수는 세 커밋을 채택했다. 기본 순차 회의 러너의 개별 코덱스 핀은 6.2 아스트라다. 화면 캡처는 답글 본문을 읽을 수 있게 보드의 스크롤 영역을 펼친 뒤 촬영했다.
