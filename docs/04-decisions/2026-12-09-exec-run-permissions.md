---
date: 2026-12-09
agent: mungchi
topic: PC 브리지 /exec 실행 위임에 도구 권한 열기 (회의는 읽기전용 유지)
status: decided
kind: decision
decides:
  - '/exec(인증된 단건 실행 위임)에서만 CLI 별 실행 플래그를 적용한다'
  - '회의(/run)·PC 즉시 지시(/api/local-run)는 읽기전용 설정을 그대로 유지한다'
  - '그록은 플래그 대신 ACP terminal/* 를 실행 모드에서만 받아 준다'
sources:
  - scripts/local_council.py (EXEC_PRESETS·exec_spec·exec_permission_summary·_AcpTerminal)
  - scripts/pc_office_server.py (job_spec·_handle_exec·/health exec_permissions)
  - scripts/test_local_council.py (ExecPermissionTest·ExecTerminalTest)
  - scripts/test_office_bridge.py (ExecPermissionBridgeTest)
  - PC 실측 오류 문구 — work/siltem-number-cta/job_sync.json (agy command permission auto-denied)
---

# /exec 실행 위임 — 형들이 실제로 일할 수 있게

## 결론 (3줄)

1. **인증된 단건 지시(`POST /exec`)에서만** 네 CLI 의 도구 권한을 연다. 코덱스 `--sandbox read-only → danger-full-access`, 클로드·제미나이 `--dangerously-skip-permissions`(예전 gemini CLI 로 폴백하면 `--yolo`), 그록은 플래그 대신 ACP `terminal/*` 를 받아 준다.
2. **회의(`/run`)와 PC 즉시 지시(`/api/local-run`)는 예전 그대로 읽기전용**이다. 네 명이 같은 폴더를 동시에 고치면 서로 덮어쓰기 때문이다.
3. `/health` 의 `exec_permissions` 와 `/exec` 응답의 `permissions`·`exec_flags`, 작업 타임라인의 `· 실행권한`, `--check` 출력으로 **이 PC 에 패치가 붙었는지 바로 확인**할 수 있다.

## 1. 증상 (2026-12-09 PC 실측)

형들이 인스타·스레드에 직접 글을 올리지 못했다. 브리지의 `/exec` 가 회의와 **같은 읽기전용 프리셋**으로 돌아, 첫 도구에서 전부 멈췄다.

| CLI | 막힌 문구 | 원인 |
| --- | --- | --- |
| 코덱스 | `The sandbox only permits reading files.` | `codex exec --sandbox read-only` |
| 클로드 | `Write`/`Bash` 가 `requires approval` | `-p` 헤드리스는 승인을 물어볼 사람이 없다 |
| 제미나이 | `a tool required the "command" permission that headless mode cannot prompt for, so it was auto-denied … re-run with --dangerously-skip-permissions` | `agy` 헤드리스는 command 권한을 자동 거부 |
| 그록 | 클라이언트가 `terminal/*` 를 `-32601` 로 거절 | 회의 모드에서 셸을 일부러 막고 있었다 |

## 2. 바꾼 것

- `local_council.EXEC_PRESETS` + `exec_spec(key, spec)`: 프리셋을 **복사해서** 실행용 플래그만 더한다(원본 회의 프리셋은 절대 바꾸지 않는다). 사용자가 `council.config.json` 으로 `cmd` 를 통째로 바꿨으면 없는 플래그는 건드리지 않는다.
- `pc_office_server.job_spec(server, key, kind)`: `kind == "exec"` 일 때만 실행용 사본을 쓴다.
- `_AcpProcess(allow_terminal=…)`: 실행 모드에서 `terminal/create·output·wait_for_exit·kill·release` 를 실제 프로세스로 받쳐 준다. cwd 는 작업 폴더 안으로 제한(파일 접근과 같은 경계), 출력은 20만 자 상한과 `truncated` 표시.
- `POST /exec` 에 선택 `project_id` 추가 — 등록된 프로젝트 폴더에서 일하게 할 수 있다(없으면 지금처럼 저장소 루트).
- `--dangerously-skip-permissions`·`--yolo` 는 **회의 프리셋에 남기지 않는다**(테스트로 고정).

## 3. 확인 방법

    python scripts/local_council.py --check        # CLI 별 "/exec 실행권한" 줄
    curl -s <bridge>/health | grep -A6 exec_permissions

## 4. 남은 위험

- 코덱스 `danger-full-access` 는 그 PC 의 파일 전체에 쓸 수 있다. `/exec` 는 Bearer 토큰(또는 PC 로컬)이 있어야 닿으므로 토큰 관리가 곧 이 권한의 경계다. `.office_bridge.secret` 을 공유·노출하지 않는다.
- 실행 모드에서는 그록이 띄운 명령도 사용자 권한으로 돈다(중단 버튼은 프로세스 트리를 함께 죽인다).
