읽은 스킬은 아스트라 플레이북, 클로덱스 라우트, 아스트라 플레이북의 검증과 복구다. 공용 스킬표는 `_work/SKILLS_SHARED.md`다.

# 공용 코덱스 프리셋

회장의 최신 지시에 따라 `scripts/local_council.py`의 코덱스 기본값을 `gpt-6.3-astra`로 바꾸고 기존 추론 강도 `high`를 유지했다. `AGENTS.md`의 공용 회의 명령 예시를 맞췄다. 명시적인 설정 파일과 환경변수의 모델 재정의는 기존 로딩 경로를 따른다.

| 확인 | 결과 |
| --- | --- |
| `codex --version` 및 `codex debug models` | 설치된 코덱스 CLI 0.174.0에서 `gpt-6.3-astra` 확인 |
| `python -B -X utf8 scripts/local_council.py --print-config` | `gpt-6.3-astra`, `model_reasoning_effort="high"`, 읽기 전용, 표준입력 |
| `load_config` → `resolve_argv`, `load_config` → `exec_spec` → `resolve_argv` | 회의와 실행 명령 모두 `gpt-6.3-astra` 및 `high` 전달. 두 경로의 기존 샌드박스 값과 표준입력 표시 유지 |
| `scripts/`에서 `python -B -X utf8 -m unittest test_local_council` | 80건 통과. 기본 모델, 환경변수와 설정 파일 오버라이드, 추론 강도, 회의와 실행 경로 포함 |

검증 범위는 체크아웃의 실행기 설정과 명령 생성이다. 운영 서비스의 모델 적용, 실제 제공자 응답, 운영 화면은 확인이 필요하다. 운영 서비스 재기동·배포·푸시는 실행하지 않았다.
