읽은 스킬 — astra-playbook, threejs-scene-setup, gsap-core, pixelfx, game-feel, design-taste-frontend, verification-before-completion, debugging-and-error-recovery, fp-check. 요청 모델은 지피티 6.3 아스트라, 실제 세부 모델·추론 강도는 미확인.

# P2-S7 일반 사무실 복구 검증 · 2026-12-18

코덱스 단독 작업. threejs와 gsap 단일 이름 폴더가 없어 설치된 세부 스킬을 참조했다. 새 라이브러리·효과 없이 기존 Room25D를 사용했다. 기준은 `docs/03-plans/2026-12-17-uiux-master-spec.md:54-63,127-140,256`이다.

진입은 `ai-office-mini/index.html` 상단 일반 사무실, 하단 작전실. 자동 복구가 끝나면 일반 사무실 상단 진단에서 3D 다시 시도를 누른다. [390 화면](390.png) · [1440 화면](1440.png)

## 상태 전이

| 상태 | 조건과 동작 | 근거 (ai-office-mini 기준) |
|---|---|---|
| probe | 첫 rAF 이후 가시 조건을 확인한다. 숨김·셰프·비3D에서는 생성하지 않는다. | v5.js:550-567,609-632 |
| boot | AA 켬·끔 순서로 생성하고 첫 프레임까지 검사한다. | v5.js:649-690 |
| live | 첫 프레임 성공 시 방을 해제하고 재시도 단계를 초기화한다. WebGL2에서는 이전 GPU 작업 완료 전 새 프레임 제출을 건너뛴다. | v5.js:684-689,1463-1484,1606-1607 |
| degraded | 생성·렌더·리사이즈 실패나 손실 시 루프를 끈다. 입체방을 마운트하고 여섯 명과 선택을 전달한 뒤 holo:state를 발행한다. | v5.js:614-620,692-740,1463-1474,1613-1618 |
| cooldown | 방을 유지한 채 한 개의 타이머로 남은 시간만 기다린다. 탭·모드 왕복에는 기한과 단계를 보존한다. | v5.js:591-599,614-631,712-736 |
| giveup | 120초 대기 뒤에도 실패하면 예약을 중지한다. 수동 버튼만 다시 시작한다. | v5.js:601-607,712-736, webgl-diag.js:42-56,92-110 |

## 8대 규격 회귀 대조

| 규격 | 결과와 근거 |
|---|---|
| 1 | 생성 옵션에 canvas 없음. 성공 렌더러마다 append 1회. 최초·손실 복구·셰프 복귀 누계 1·2·3회. v5.js:649-677 |
| 2 | 조상 display:none 및 너비 1px 각각 getContext(WebGL) 0회. 조건 해제 후 정상 시도. v5.js:557-567,609-631 |
| 3 | kenshi-dojo에서 KEN.active=true, WebGL 호출 0회. v5.js:545-555 |
| 4 | powerPreference 미지정, alpha=false 고정. AA 실패 주입 시 두 번째 옵션 성공. 둘 다 실패하면 Room25D 표시. v5.js:649-667,723-740 |
| 5 | 메서드와 DOM 제거 계측 순서는 forceContextLoss(), dispose(), remove(). 유효한 컨텍스트에서 예외가 나면 즉시 숨기고 두 번째 rAF에서 해제한다. 이미 잃은 컨텍스트와 suspend는 즉시 정리한다. v5.js:641-647,699-712,750-763 |
| 6 | 아래 가속 시계 로그와 실제 5초 복구 참조. v5.js:545,591-631,712-736 |
| 7 | 셰프 시작 WebGL 0회. 모드 버튼 일반·셰프·일반에서 활성 컨텍스트 1·0·1개, 최대 1개. chef.js:730-750, v5.js:581-599 |
| 8 | 진단에서 로컬 미니앱 THREE.REVISION 160, width=364 height=504.390625, display:none 없음, 시도 옵션·오류 전문 표시. 350자 반복 문자열과 끝 표시 보존 확인. webgl-diag.js:80-110,118-155,183-226 |

## 가속 시계 원문

Date.now를 각 대기 시간보다 1ms 더 전진시킨 뒤 resize로 재평가했다. UTC 가상 시각이며 실제 185초 대기 시험은 아니다.

```text
2026-12-18T01:11:19.358Z  step=1 delayMs=5000
2026-12-18T01:11:24.991Z  step=2 delayMs=15000
2026-12-18T01:11:40.174Z  step=3 delayMs=45000
2026-12-18T01:12:25.361Z  step=4 delayMs=120000
2026-12-18T01:14:25.547Z  step=4 delayMs=null giveup
reason (5/5): renderer — Error: #1 Error: Error creating WebGL context. / #2 Error: Error creating WebGL context.
THREE.WebGLRenderer: Error creating WebGL context.
webglcontextcreationerror: disabled by enterprise policy or commandline switch
```

공통 원문은 한 번만 적었다. 생성 실패 시 HOLO.diag().statusMessage는 빈 문자열이고 진단 패널의 시도별 이벤트에 원문이 있다. 탭과 모드 왕복 전후 retryAt 동일. giveup에서 300초 추가 전진 후 생성자 누계 10회 유지, 수동 클릭 후 12회와 1단계 확인.

## 화면 실측

Node와 Playwright로 헤드리스 크롬 158.0.8127.18을 실행했다. 페이지 요청은 로컬 파일로 응답하고 API는 시험용 데이터로 대체했다. 시각은 performance.now 기준 ms. 390×844와 1440×960을 사용했다. MutationObserver로 마운트 시점에 이미지별 elementtiming 속성을 부여했다. PerformanceObserver의 element 항목에서 WebP 10장의 마지막 renderTime을 사용했다. DOM은 degraded 이벤트, 디코드 후 두 번의 rAF는 보조치다.

- 최종 일반 헤드리스 시험에서 --enable-unsafe-swiftshader만 허용하고 ANGLE 구현과 합성 경로는 강제하지 않았다. 390px live 안정화 후 WEBGL_lose_context.loseContext() 호출부터 손실 이벤트까지 2.4ms, 이벤트부터 DOM 55.1ms, 디코드 후 2 rAF 280.8ms, 10장 이미지 표시 283.2ms. **호출부터 화면 표시 285.6ms, 300ms 통과**. 문서 캔버스 0개. 단일 환경 실측으로 모든 GPU의 상한을 보장하지 않는다.
- 추가 실컨텍스트 손실 시험은 SwiftShader, WEBGL_lose_context. 소프트웨어 합성(--disable-gpu-compositing) 시 호출 후 6.2ms에 이벤트가 왔다. 이벤트부터 DOM 67.7ms, 이미지 132.4ms, 디코드 후 2 rAF 133.8ms. 호출부터 이미지까지 138.6ms. 캔버스 0개. 첫 5초 예약으로 live 복구 후 Room25D.ready()는 false였다.
- 강제 SwiftShader 합성(--use-angle=swiftshader)에서는 GPU 대기열 제한 전 449.6ms, 제한 후 351.3ms도 관측됐다. 디코드 후 2 rAF만으로는 표시를 증명할 수 없다.

- 최종 강제 SwiftShader 합성(--use-angle=swiftshader) 재검사에서 이벤트 전달까지 28.9ms, 이후 DOM 67.0ms, 디코드 후 2 rAF 116.0ms, 이미지 표시 416.5ms였다. 호출부터 이미지까지 445.4ms다. **강제 SwiftShader 합성(--use-angle=swiftshader)의 실제 표시 300ms는 미달**이다. 앞선 강제 SwiftShader 합성(--use-angle=swiftshader) 1회에서는 관측 시간 내 element 항목이 없어 판정에서 제외했다. 소프트웨어 합성 수치는 마지막 HUD 블러 해제 전 측정이다.
- WebGL 불가(--disable-gpu --disable-webgl)에서 boot부터 390은 DOM 29.9ms, 이미지 95.9ms, 디코드 후 2 rAF 123.4ms였다. 1440은 각각 46.3ms, 114.9ms, 138.1ms였다. 두 화면 모두 문서 캔버스 0개, 이미지 10장, 44×44px 버튼 6개 중앙 적중, 코덱스 클릭 후 선택·말풍선 확인, CSS 신원색 6개 일치. 캡처 두 장을 직접 열어 확인했다.
- 합성 손실 이벤트 및 render 예외 주입에서도 degraded와 cooldown을 확인했다. 최종 버전의 예외 주입 화면 표시 속도는 미확인이다.

## 통합과 제한

- index.html:1803-1826,1858,2417-2435,5201-5207. 호스트, 로컬 이미지 선로드, 보조 캔버스 분리·복귀, 버전 갱신. talkroom이 참조하는 OfficeTalk을 위해 talk-schema.js도 먼저 로드했다.
- v5.js:17-24,454-462,939-962,1613-1618,1820-1857. 여섯 명의 신원색과 말랑이 표시, 상태·선택·말풍선 연결. 1440에서 닫힌 팀원 상세창이 세 버튼을 가려 index.html:1702에서 닫힌 동안만 포인터 입력을 해제했다.
- v5.css:19,56의 미사용 선택자는 쓰기 범위 밖이라 남아 있다. 대상 세 파일의 기존 2D 폴백 식별자는 0건이다. 캔버스 수는 문서에 연결된 요소 수다.
- 아이폰 실기기, 실제 PC API·메시지 전송, 클립보드 붙여넣기와 r1·r2 독립 검수는 미확인이다. 지정 범위 밖 공동 장부·메모는 변경하지 않았다. 서버 재시작·푸시·설치·Three 교체는 하지 않았다.
