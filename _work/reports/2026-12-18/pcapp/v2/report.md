# V2 최종 검수 보고서 — 터널 1→2→3, B1·B2 수정 검증

- 검수: 클로드 (요청 모델 `claude-fable-5-2`, 세션 표시도 같은 값 · 추론 강도는 확인 못 함)
- 읽은 스킬: 없음(짧은 검수라 저장소 코드와 앞 판정문만 기준으로 삼음)
- 일시: 2026-12-18 12:0x KST
- 대상: `job_0c6191c0fdd6` 작업 트리(기준 커밋 `adebbc2`), 앞 판정 `job_67bba5e6d70c/.../u2/review.json`
- 산출물 코드는 고치지 않았다. 쓴 파일은 이 폴더의 `review.json`, `report.md` 둘뿐이다.

## 판정: pass

앞 검수의 차단 2건은 둘 다 해결됐고 회귀 113건이 모두 통과했다. 남은 것은 비차단 권고 2건과 미확인 2건이다.

## 1. B1 — Tailscale 실행 파일 탐지

- `scripts/office_tunnel_failover.py` `find_tailscale()`: `shutil.which` 가 실패하면 Windows 에서 `%ProgramFiles%`, `%ProgramFiles(x86)%`, `%LOCALAPPDATA%` 아래 `Tailscale\tailscale.exe` 를 차례로 본다. `tailscale_url()` 이 이 헬퍼를 쓴다.
- `scripts/launch_office.py` `find_tailscale()`, `find_tailscale_funnel()`: 같은 헬퍼를 함수 안에서 늦게 import 해 위임한다. 탐지 방식이 한 군데뿐이다.
- 모사(which=None, 기본 경로만 존재, `subprocess.run` 가짜):

```text
sim find: C:\Program Files\Tailscale\tailscale.exe | launcher: C:\Program Files\Tailscale\tailscale.exe
sim url: https://yg-zephrus.tail55ce92.ts.net | cmd: [['C:\\Program Files\\Tailscale\\tailscale.exe', 'status', '--json']]
sim funnel 8765: https://yg-zephrus.tail55ce92.ts.net | 9999: ''
none anywhere: None ''
```

- 이 PC 실측(읽기 전용): `shutil.which('tailscale')` 는 `None` 인데 `find_tailscale()` 은 `C:\Program Files\Tailscale\tailscale.exe`, `tailscale_url()` 은 `https://yg-zephrus.tail55ce92.ts.net` 을 돌려준다.
- import: `office_tunnel_failover` 를 불러도 `launch_office` 는 로드되지 않는다(순환 없음). `import scripts.launch_office`(패키지 모드)도 된다.

## 2. B2 — selfcheck 경로

- `scripts/office_tunnel.py:160` 이 `target + "/health?lite=1"` 을 호출한다.
- 가짜 fetch 로 잡은 요청: `('https://yg-zephrus.tail55ce92.ts.net/health?lite=1', 3.0)`. 스킴 없는 호스트에 끝 슬래시가 붙어도 같은 URL 이다.
- 판정은 그대로다: 200+`{"ok": true}` → 성공, 비JSON 200 → 실패, 500 → 실패.

## 3. 요구 사항 — 우선순위와 mismatch 해소

| 상황 | 결과 |
| --- | --- |
| 기대 주소 `.ts.net`, ngrok 은 자기 주소를 연 상태 | `state ok`, `match true`, `provider tailscale`, ngrok probe 0회 |
| 기대 주소 `.ts.net`, 공개 경로 타임아웃 | `state unknown`, `match null` (mismatch 아님) |
| ngrok 기대 주소 일치 / 불일치 | `ok` / `mismatch` (기존과 동일) |
| failover: Tailscale·ngrok 둘 다 응답 | tailscale 선택 |
| failover: Tailscale 응답, ngrok 꺼짐 | tailscale 선택, ngrok 복구 1회, Cloudflare 안 띄움 |
| failover: Tailscale 죽음, ngrok 응답 | ngrok 선택, `.ts.net` 주소 즉시 제거 |
| failover: 둘 다 죽음 | cloudflared 선택 |

런처 `open_tunnel` 의 시도 순서도 Tailscale → ngrok → cloudflared → ssh 이고, `tunnel_state.PROVIDERS` 는 `('tailscale','ngrok','cloudflared','ssh')` 다. `https://ts.net.evil.com` 같은 위조 호스트는 어느 판정에서도 tailscale 로 잡히지 않는다.

## 4. 비차단 권고 4건 반영 확인

| 항목 | 위치 | 상태 |
| --- | --- | --- |
| README 방향 문구 | `README-PC오피스.txt:79` "위 [ 터널 우선순위 ] 참고" | 반영 |
| 문서 상단 문단 | `docs/03-plans/2026-12-18-tunnel-state-publish.md:9` active_url 우선 + 대체 안내 | 반영 |
| 주석 번호 | `scripts/launch_office.py:668,674,696,717` 1)~4) | 반영 |
| watchdog lost 일관성 | `scripts/bridge_watchdog.ps1:468-469` | 반영 |

PowerShell: pwsh 7 과 Windows PowerShell 5.1 모두 파스 오류 0, BOM 유지. 분기식은 `.ts.net`(끝 슬래시 포함)일 때 lost·mismatch 모두 재오픈하지 않고, ngrok·`ts.net.evil.com`·빈 주소는 재오픈한다.

## 5. 회귀

| 스위트 | 결과 |
| --- | --- |
| `test_office_tunnel.py` | 29 OK |
| `test_tunnel_state.py` | 8 OK |
| `test_office_tunnel_failover.py` | 13 OK |
| `test_ngrok_tunnel.py` | 43 OK (skipped=4) |
| `test_launch_proxy.py` | 4 OK |
| `test_office_hardening.py` | 16 OK |

명령: `python -B -m unittest discover -s scripts -p "<파일>"`. 합계 113건, 실패 0.

위생: `__pycache__`·`*.pyc` 0건. `scripts/pc_office_server.py`, `scripts/office_talk.py`, `scripts/office_ui/` 변경 없음. diff 추가 줄에 토큰·키 값 없음.

## 6. 남은 것

비차단 권고
1. `scripts/bridge_watchdog.ps1:473` — failover 관리 파일(`.office_bridge.failover.json`)이 없는 상태에서 Funnel 이 죽으면 공개 주소 strike 가 쌓여 로컬 브리지 재시작까지 간다. Funnel 장애는 로컬 재시작으로 낫지 않는다. unknown 상태의 기존 동작과 같은 경로라 차단은 아니다. 관리형 failover 를 켜 두면 이 경로를 타지 않는다.
2. `tailscale status --json` 의 주소는 Funnel 이 꺼져 있어도 나온다. 채택 전에 공개 주소 health 를 확인하므로 잘못 고르지는 않는다. `.office_tailscale.json` 에 `funnel_url` 을 적어 두면 tick 마다 도는 status 서브프로세스가 없어진다.

미확인
- 가동 중인 8765 는 예전 코드다(재시작 금지). 라이브 `/health` 의 `tunnel.state ok / match true / provider tailscale` 은 배포 뒤 사람이 확인해야 한다. 화면 변경은 없는 작업이라 스크린샷은 없다(엔진만 검증 / 실서버 미반영).
- macOS·Linux 기본 경로, POSIX 전용 테스트 4건(skip), 커버리지 수치.
- watchdog 재시작 경로가 Funnel 장애 때 실제로 ngrok 으로 내려가는지는 실행해 보지 않았다.

장부: `_work/COLLAB_LOG.md` 는 쓰기 범위 밖이라 손대지 않았다. 코디네이터가 "v2 클로드 최종 검수 pass" 한 줄을 추가해야 한다.
