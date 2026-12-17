읽은 스킬 — astra-playbook, threejs-scene-setup, gsap-core, pixelfx, game-feel, design-taste-frontend, verification-before-completion. 배정은 코덱스 GPT-6.3 아스트라, 실제 세부 모델과 추론 강도는 미확인.

# P1-S2 · 홀로그램 렌더러 초기화와 복구

2026-12-17 KST · t2 코덱스 단독 작업 · 코드 작성 및 문법 검사 통과 · 실기기와 독립 검수 대기

기준은 `docs/03-plans/2026-12-17-uiux-master-spec.md` §2-2·§2-3이다. 변경 파일은 `ai-office-mini/v5.js`와 이 보고서다. 공용 스킬 폴더에 단일 `threejs`·`gsap` 항목이 없어 해당 계열의 장면 초기화와 코어 지침을 적용했다. 효과와 동작은 기존 화면을 유지하고 새 의존성은 추가하지 않았다.

## 규격별 구현 위치

| 규격 | v5.js 함수와 시작 행 | 코드에서 확인한 동작 |
| --- | --- | --- |
| 1 | `boot` 2092, `makeRenderer` 636, `buildScene` 657 | HTML의 빈 캔버스를 제거한다. 생성자에는 옵션만 준다. 성공한 렌더러의 `domElement`에 기존 ID와 접근성 이름을 지정하고 663행에서 한 번만 붙인다. |
| 2 | `requestStage` 601, `syncStage` 606, `visibleHost` 557 | 최초와 재시도 모두 프레임 콜백에서 시작한다. 호스트 폭·높이가 각각 2px 이상이고 호스트부터 루트까지 `display:none`이 없어야 생성한다. 크기 변경과 화면 복귀 시 다시 확인한다. |
| 3 | `stageEnabled` 550, `boot` 2092 | 현재 3D 테마 8종만 허용한다. 검객, 미등록 테마, KEN 활성, 셰프, 다른 탭과 숨은 페이지에서는 생성하지 않는다. 새 3D 테마는 허용 목록에 등록해야 한다. |
| 4 | `makeRenderer` 636, `degrade` 686, `showFallback` 1558, `setStagePhase` 568 | 두 시도 모두 `alpha:false`이며 `antialias`만 참에서 거짓으로 한 번 바꾼다. 전력 옵션과 WebGL1 강제 시도는 제거했다. 두 번 실패하면 `degraded`를 알리고 기존 2D를 유지한다. 2.5D 화면은 P2 범위다. |
| 5 | `teardown3D` 695, `releaseRenderer` 628 | 루프를 취소하고 유실 리스너를 분리한다. 631~633행에서 `forceContextLoss()`, `dispose()`, `domElement.remove()` 순으로 실행한다. 설정 도중 실패한 렌더러도 같은 경로로 정리한다. |
| 6 | `onContextLost` 679, `degrade` 686, `showFallback` 1558, `syncStage` 606 | 생성 실패와 유실 뒤 5·15·45·120초 순으로 대기한다. 이후 120초를 반복한다. 숨을 때 타이머를 취소하고 만료 시각은 보존한다. 첫 렌더와 컨텍스트 확인 성공 뒤 단계를 초기화한다. |
| 7 | `suspend` 579, `parkStage` 589, `resume` 584, `loop` 1403 | 기존 `chef.js` 호출과 연결한다. 셰프 전환 때 예약 프레임과 루프를 멈추고 컨텍스트를 파기한다. 복귀하면 가시성과 재시도 시각을 확인한다. 3D와 기존 폴백은 루프 하나를 공유한다. |

## 진단과 인계

- `index.html` 5157~5158행에서 t1의 `webgl-diag.js`가 먼저 로드된다. 해당 파일의 `instrument`·`observe`·`record`가 생성자 내부 캔버스에서 `webglcontextcreationerror`와 유실 이벤트의 `statusMessage` 원문을 직접 수집한다. 별도 전달 API는 없다. v5의 콘솔 가로채기를 제거했다. 생성 예외에 원문이 없으면 `HOLO.diag()`의 해당 필드는 비어 있을 수 있다. 생성 오류 원문은 진단 패널에서 확인한다.
- P2는 `#holo`에서 버블링하는 `holo:state`를 구독할 수 있다. `detail`에 `phase`(boot, live, degraded, suspended), `fallback`, `reason`, `statusMessage`, `retryAt`(밀리초 단위 절대 시각, 예약 없음은 0)을 담는다.
- 로컬 파일의 리비전 상수는 인앱 r160, 데스크톱 r128이다. Context7에서 r160 지정 조회가 지원되지 않아 공통 API 설명과 로컬 소스를 대조했다. `SRGBColorSpace` 참조 3곳은 존재 여부를 검사한다. `ACESFilmicToneMapping`은 사용하지 않는다.

## 확인 범위

- `node --check ai-office-mini/v5.js` 종료 코드 0. 브라우저 자동화, 패키지 설치, 서버 제어, 커밋과 푸시는 하지 않았다.
- 아래 파일의 SHA-256은 작업 전후 일치했다. 번들 변경과 three 0.187 이행은 없다.

| 파일 | SHA-256 |
| --- | --- |
| `ai-office-mini/vendor/three.min.js` | `13767D37502D7B7B72296EAC9BC699D083743DE85B7BA17557F6842FE789B857` |
| `desktop/stage/vendor/three.min.js` | `7AE04663BB431808BC025280122162029EA3A354EFC5FCCA8BD8F95D1A1933E9` |
| `desktop/stage/world3d.js` | `2D20498B0A8F61643BCC83D08DFE2ADBE5AC15A7FE80A3C3718128BB50B06A53` |

화면 진입 경로는 인앱 일반 사무실의 작전실 탭과 상단 진단 버튼이다. 이번 지시로 실행 검사는 문법에 한정했다. 스크린샷은 없다. 독립 검수에서 아이폰 재진입 20/20, 탭 왕복 30회 실패 0, 활성 컨텍스트 1개와 셰프·검객 전환 시 해제, 실패 원문과 실제 재시도 간격을 확인해야 한다.
