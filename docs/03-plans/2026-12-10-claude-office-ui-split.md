# 협업 사무실 화면 파일 분리 1단계 (2026-12-10 · claude)

## 무엇을 했나
- `scripts/pc_office_ui.html`(8,522줄)을 `scripts/office_ui/` 아래 조각 33개(스타일 11 · 화면 11 · 스크립트 11)와 뼈대 `index.html` 로 옮겼다.
- `scripts/build_office_ui.py` 가 조각을 다시 한 파일로 조립한다. 서버는 지금처럼 `pc_office_ui.html` 한 파일만 내보낸다.
- `scripts/test_office_ui_build.py` 를 추가했다. 조각만 고치고 조립을 잊으면 실패한다.

## 확인한 것
- [확인] 조립 결과가 분리 전 파일과 바이트 단위로 같다(sha256 일치). 순수 이동이다.
- [확인] 서버(`pc_office_server.py`)와 브리지 API(/health, /run, /exec, /jobs, /api/inbox)는 손대지 않았다.
- [확인] `python -m unittest discover -s scripts` 277개 통과, 1개 건너뜀(원래 건너뛰는 테스트).
- 확인 필요: Windows PC에서 실제 화면을 띄운 눈 검사(결과 파일이 같으므로 달라질 이유는 없다).

## 다음 행동
1. 테마 목록(메뉴 · `THEME 8` 숫자 · `THEME_IDS`)을 한 곳에서 만들도록 정리.
2. 글꼴 · 색 변수 공통화(`tokens.css`), 우측 패널 공통 스킨.
3. 작은 사용성 수정: Ctrl+Enter 안내, 릴레이 키 안내 문구 제거, 테마 메뉴 `aria-checked`.

사용법은 `scripts/office_ui/README.md`.
