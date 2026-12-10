# office_ui — 협업 사무실 화면 조각

`scripts/pc_office_ui.html` 의 원본입니다. **여기 조각을 고친 뒤 반드시 다시 조립하세요.**

```bash
python scripts/build_office_ui.py           # 조립 → scripts/pc_office_ui.html
python scripts/build_office_ui.py --check   # 조립 결과가 커밋된 파일과 같은지만 검사
```

- 서버(`pc_office_server.py`)는 지금처럼 `pc_office_ui.html` 한 파일만 내보냅니다. 조각은 서버가 읽지 않습니다.
- `pc_office_ui.html` 을 직접 고치지 마세요. 조립하면 덮어써지고, `test_office_ui_build.py` 가 실패합니다.
- 조각과 조립 결과는 **같은 커밋**에 함께 넣습니다(자체 업데이트가 `git pull` 로 파일을 받기 때문).

| 폴더 | 내용 |
| --- | --- |
| `index.html` | 뼈대. 조각이 들어갈 자리(`@part`)와 `<!--OFFICE_CONFIG-->` 표시 |
| `styles/base.css` | 상단 바·무대·캐릭터·우측 패널 공통 스타일 |
| `styles/themes/` | 테마별 스타일 (야간 방송국, AI 조직도, 4대장, 스카이라인 아틀리에, 심해 발광 관제소) |
| `parts/` | 상단 바, 우측 패널, 모달 |
| `parts/stages/` | 테마별 무대 화면 |
| `js/` | 스크립트. 모두 뼈대의 즉시 실행 함수 하나 안에 **뼈대에 적힌 순서대로** 이어 붙습니다 |

스크립트 조각은 `state`, `$`, `api` 같은 변수를 함께 씁니다. 조각 순서를 바꾸거나 따로 떼어 실행하지 마세요.
스카이라인 아틀리에 배경 사진은 `{{b64:assets/office/nano-studio/office-art.jpg}}` 로 조립할 때 넣습니다.

2026-12-10 첫 분리는 순수 이동입니다. 조립 결과가 분리 전 파일과 바이트 단위로 같습니다.
