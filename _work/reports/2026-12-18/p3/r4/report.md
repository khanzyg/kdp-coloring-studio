# P3 교차검수 4 (r4) — room3d 아틀라스 폴백

읽은 스킬: 없음(짧은 diff 읽기 검수라 스킬을 열지 않았다).

- 검수: 클로드 (`claude-fable-5-2`) / 작성: 제미나이 (`gemini-4-neon`, 작성자 보고서 기재값)
- 대상: `ai-office-mini/room3d.js`, `ai-office-mini/index.html` (t1, 보고서 `_work/reports/2026-12-18/p3/s10b/report.md`)
- 판정: **pass** — 차단 결함 없음. 대상 코드는 수정하지 않았다.

## 확인한 것 (코드 논리 추적)

| 초점 | 결과 | 근거 |
| --- | --- | --- |
| manifest 404 → 기본값으로 아틀라스 로드 | 통과 | `room3d.js:1419` 에서 `r.ok` 거짓이면 `null`, `1420` 에서 네트워크·JSON 오류도 `null`, `1425` 에서 `applyAtlasManifest(defaultManifest, gen, false)`. 기본값은 `1413` 의 4×2 · `DEFAULT_POSES`(`:53`), 경로는 `1349` 의 `assets/room3d/atlas/<key>.webp` |
| 기본값이 실제 자산과 맞는가 | 통과 | `assets/room3d/manifest.json` 의 자세 순서·`frame.cols 4`·`rows 2` 가 기본값과 같고, `atlas/` 에 6장이 있다 |
| manifest 존재 시 기존 동작 보존 | 통과 | `1422-1423` 에서 `fromManifest=true`. `atlases`·`agents` 분기는 이전 코드와 같은 로직. 새 `characters` 분기는 실제 manifest 값(`atlas/<key>.webp`)을 이전 기본 경로와 같은 값으로 해석한다 |
| 단일 포즈 폴백 유지 | 통과 | `1396-1409` 미변경. 아틀라스 이미지가 실패하면 `onerror` 무동작(`1315`)이라 폴백 텍스처가 남는다 |
| `index.html` 캐시버스팅 외 변경 없음 | 통과 | diff 변경 줄 2개, `5239` 줄 `?v=1` → `?v=2` 뿐 |
| 회귀 | 발견 없음 | 세대 가드(`1335`, `1288`) 유지, `diagnostics().manifestLoaded`(`2365`) 의미 유지, `node --check` 통과 |

## 비차단 지적 2건

1. `room3d.js:1418-1427` — `.catch` 가 마지막 `.then` 앞에 있어, `applyAtlasManifest` 안에서 예외가 나면 잡히지 않는다(이전 코드는 끝에서 삼켰다). 지금 경로에서는 예외 조건을 찾지 못했다. 제안: 체인 끝에 `.catch(function () {})` 한 줄.
2. `room3d.js:1338-1341`, `1354-1360` — 지시 범위 밖 파싱 확장(`frame.cols/rows`, `characters`)이 함께 들어갔다. 현재 manifest 기준 결과는 이전과 같아 조치 불필요.

## 미확인

- 브라우저 실측(작성자 보고서의 Playwright 케이스 A·B·A2·C)은 다시 돌리지 않았다. 위 판정은 코드 추적과 구문 검사에 근거한다.
- 실제 배포 호스트의 404 응답 형태, 캐시 갱신, 실기기 화면.
- `_work/COLLAB_LOG.md` 한 줄 추가는 `write_scope` 밖이라 하지 않았다. 코디네이터가 추가해야 한다.
