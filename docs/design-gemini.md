# 피클 데스크 — 비주얼 설계 원문 (PC 제미나이 / agy)

> 2026-12-05 10:39 KST, PC Office Bridge `POST /exec` (agent: gemini, agy) 로 받은 디자인 스펙 원문입니다.
> 이 문서의 컬러 토큰·모션 표·아이덴티티·안티패턴을 그대로 `assets/theme.css`·`app.css`·`anim.css` 에 반영했습니다.


카카오톡 PC의 직관적 3단 골격(레일–목록–채팅)과 스카이블루·옐로 시그니처를 유지하되, 고정 크롬 레이어에만 절제된 유리질감·미세 광택·60fps 스프링 모션을 입힌 순수 HTML/CSS/JS 구현 사양서다.

---

## 1. 컬러 토큰

라이트 모드는 카톡 고유의 `#BACEE0` 하늘색 캔버스와 `#FEE500` 말풍선 대비를 살리고, 다크 모드는 순수 검정(`#000000`) 대신 블루 틴트 옵시디언과 명도를 한 단계 누른 옐로(`#E5CE00`)로 야간 눈부심을 방지한다.

```css
:root {
  /* 배경 (Backgrounds) */
  --bg-app: #F4F6F9;
  --bg-rail: #ECEFF4;
  --bg-panel: #FFFFFF;
  --bg-panel-elevated: #F8FAFC;
  --bg-input: #FFFFFF;
  --bg-hover: #F1F4F8;
  --bg-active: #E6ECF5;

  /* 카톡 시그니처 & 스카이블루 채팅 캔버스 */
  --kakao-yellow: #FEE500;
  --kakao-yellow-hover: #F5DC00;
  --kakao-yellow-active: #E6CE00;
  --kakao-yellow-text: #191600;
  --chat-bg: #BACEE0;
  --chat-bg-start: #C5D9EC;
  --chat-bg-end: #AEC6DC;

  /* 말풍선 (Bubbles) */
  --bubble-me-bg: #FEE500;
  --bubble-me-text: #191600;
  --bubble-me-border: #EDD400;
  --bubble-other-bg: #FFFFFF;
  --bubble-other-text: #16181D;
  --bubble-other-border: #E2E9F1;
  --chat-meta-text: #445668;
  --chat-unread-num: #B88200;
  --system-pill-bg: rgba(23, 35, 52, 0.16);
  --system-pill-text: #1F2D3D;

  /* 텍스트 1 / 2 / 3 */
  --text-1: #14171F;
  --text-2: #525B6B;
  --text-3: #8892A4;

  /* 보더 & 유리 광택 */
  --border-subtle: #E4E8EF;
  --border-strong: #CBD3DF;
  --glass-bg: rgba(255, 255, 255, 0.72);
  --glass-chat-bar: rgba(244, 248, 252, 0.76);
  --glass-border: rgba(255, 255, 255, 0.65);
  --glass-highlight: rgba(255, 255, 255, 0.85);

  /* 그림자 3단계 */
  --shadow-1: 0 1px 2px rgba(15, 23, 42, 0.08), 0 1px 1px rgba(15, 23, 42, 0.04);
  --shadow-2: 0 6px 20px rgba(15, 23, 42, 0.10), 0 2px 6px rgba(15, 23, 42, 0.06);
  --shadow-3: 0 18px 44px rgba(15, 23, 42, 0.18), 0 4px 12px rgba(15, 23, 42, 0.08);

  /* 상태색 5종 */
  --status-online: #16A34A;   /* 온라인 / 연결됨 */
  --status-typing: #2563EB;   /* AI 응답 생성 / 타이핑 */
  --status-unread: #EF4444;   /* 안읽음 배지 / 강조 알림 */
  --status-warn: #D97706;     /* 자리비움 / PIN 경고 */
  --status-offline: #94A3B8;  /* 오프라인 / 퇴장 */
}

[data-theme="dark"] {
  /* 배경 (Backgrounds) */
  --bg-app: #0E1117;
  --bg-rail: #121620;
  --bg-panel: #161B26;
  --bg-panel-elevated: #1D2433;
  --bg-input: #1E2534;
  --bg-hover: #21293A;
  --bg-active: #273248;

  /* 카톡 시그니처 & 나이트 스카이블루 채팅 캔버스 */
  --kakao-yellow: #E5CE00;
  --kakao-yellow-hover: #F2DA00;
  --kakao-yellow-active: #CBB700;
  --kakao-yellow-text: #171400;
  --chat-bg: #182130;
  --chat-bg-start: #1C2739;
  --chat-bg-end: #131B28;

  /* 말풍선 (Bubbles) */
  --bubble-me-bg: #E5CE00;
  --bubble-me-text: #171400;
  --bubble-me-border: #C9B400;
  --bubble-other-bg: #242D3F;
  --bubble-other-text: #F1F5F9;
  --bubble-other-border: #323E55;
  --chat-meta-text: #8E9EB5;
  --chat-unread-num: #FEE500;
  --system-pill-bg: rgba(255, 255, 255, 0.10);
  --system-pill-text: #CBD5E1;

  /* 텍스트 1 / 2 / 3 */
  --text-1: #F2F5FA;
  --text-2: #A0ACC0;
  --text-3: #68758C;

  /* 보더 & 유리 광택 */
  --border-subtle: #242C3D;
  --border-strong: #364259;
  --glass-bg: rgba(22, 27, 38, 0.76);
  --glass-chat-bar: rgba(24, 33, 48, 0.78);
  --glass-border: rgba(255, 255, 255, 0.10);
  --glass-highlight: rgba(255, 255, 255, 0.14);

  /* 그림자 3단계 */
  --shadow-1: 0 1px 3px rgba(0, 0, 0, 0.36), 0 1px 1px rgba(0, 0, 0, 0.24);
  --shadow-2: 0 8px 24px rgba(0, 0, 0, 0.44), 0 2px 8px rgba(0, 0, 0, 0.28);
  --shadow-3: 0 22px 52px rgba(0, 0, 0, 0.62), 0 6px 16px rgba(0, 0, 0, 0.38);

  /* 상태색 5종 */
  --status-online: #22C55E;
  --status-typing: #60A5FA;
  --status-unread: #F87171;
  --status-warn: #FBBF24;
  --status-offline: #64748B;
}
```

---

## 2. 타이포그래피

### 폰트 스택
- **기본 UI/본문**: `'Pretendard Variable', 'Pretendard', -apple-system, BlinkMacSystemFont, 'Apple SD Gothic Neo', 'Malgun Gothic', sans-serif`
- **코드 블록 / `@멘션` 칩 보조**: `'JetBrains Mono', 'D2Coding', ui-monospace, SFMono-Regular, monospace`
- **숫자 정렬 규칙**: 타임스탬프, 안읽음 카운터, PIN 키패드에는 `font-variant-numeric: tabular-nums;` 필수 적용.

### 타입 스케일

| 토큰 | 크기 | 행간 (line-height) | 자간 (letter-spacing) | 굵기 | 사용처 |
| --- | --- | --- | --- | --- | --- |
| `type-display` | `24px` | `32px` (1.33) | `-0.03em` | `700` | PIN 잠금 화면 제목, 숫자 키패드 |
| `type-header` | `16px` | `22px` (1.38) | `-0.02em` | `700` | 채팅방 상단 방 제목, 모달 헤더 |
| `type-title` | `14px` | `20px` (1.43) | `-0.015em` | `600` | 채팅 목록 방 이름, 친구 이름, 초대 모달 행 |
| `type-body` | `14px` | `21px` (1.50) | `-0.01em` | `400` | 말풍선 본문, 메시지 입력창 |
| `type-sender` | `12.5px` | `17px` (1.36) | `-0.01em` | `600` | 말풍선 위 AI 이름표, `@멘션` 자동완성 이름 |
| `type-sub` | `12px` | `17px` (1.42) | `-0.005em` | `400` | 채팅 목록 마지막 메시지 미리보기, 상태문구, 시스템 필 |
| `type-badge` | `11px` | `14px` (1.27) | `0em` | `600` | AI 역할 배지, 안읽음 숫자 배지, 이모티콘 탭 라벨 |
| `type-micro` | `10.5px` | `13px` (1.24) | `0.01em` | `500` | 말풍선 옆 시간(`오전 10:39`), 읽음 숫자(`1`), 단축키 힌트 |

---

## 3. 레이아웃 수치

### 영역 치수 & 브레이크포인트

| 요소 | 데스크톱 (`>= 1024px`) | 태블릿 (`768~1023px`) | 모바일 (`390px`) |
| --- | --- | --- | --- |
| 좌측 레일 폭 | `68px` | `60px` | 하단 고정 탭바 (높이 `56px` + `env(safe-area-inset-bottom)`) |
| 목록 패널 폭 | `300px` | `256px` | `100%` (목록↔채팅 `translateX` 슬라이드 전환) |
| 메인 채팅 영역 | `1fr` (최소 `420px`) | `1fr` | `100%` (채팅 진입 시 목록 좌측 `-28%` 패럴랙스 퇴장) |
| 상단 헤더 높이 | `56px` | `56px` | `52px` |
| 입력 컴포저 높이 | 최소 `56px` / 최대 `148px` | 최소 `56px` / 최대 `140px` | 최소 `52px` / 최대 `120px` |
| 이모티콘 피커 크기 | `360px × 380px` (팝오버) | `340px × 360px` | `100% × 310px` (바텀 시트) |
| 초대 모달 / PIN 카드 | 초대 `400px` / PIN `320px` | 초대 `380px` / PIN `320px` | `calc(100% - 32px)` |

### 말풍선 & 꼬리 규격
- **최대 폭**: 데스크톱 `min(460px, 68%)` / 모바일 390px `74%`
- **내부 패딩**: `9px 13px` (이모티콘 단독 전송 시 패딩 `0`, 배경·보더 투명)
- **기본 라운드**: `16px`
- **그룹 첫 말풍선(꼬리 부착)**:
  - 내 말풍선: `border-radius: 16px 4px 16px 16px;` + 우상단 SVG 꼬리 `8px × 10px` (`right: -6px; top: 0;`)
  - 남 말풍선: `border-radius: 4px 16px 16px 16px;` + 좌상단 SVG 꼬리 `8px × 10px` (`left: -6px; top: 0;`)
- **동일 화자 1분 이내 연속 말풍선**: 꼬리 생략, 아바타/이름표 생략, `border-radius: 16px`, 수직 간격 `4px`
- **화자 변경 간격**: `16px` / **날짜 구분선 상하 간격**: `20px`

### 아바타 크기 (카톡 스쿼클 비율 적용)
- 채팅 목록 아바타: `44px × 44px`, `border-radius: 16px` (4인 이상 단톡방은 내부 `20px × 20px` 2×2 격자, `gap: 2px`, `radius: 7px`)
- 채팅방 메시지 아바타: `38px × 38px`, `border-radius: 14px`
- 레일 내 프로필 아바타: `36px × 36px`, `border-radius: 13px`
- 초대 모달 / `@멘션` 팝업 / 상단 참여자 스택: `32px × 32px`, `border-radius: 11px`

### 간격 스케일 (4px 배수)
- `--space-1: 4px` (연속 말풍선 간격, 배지 내부 패딩)
- `--space-2: 8px` (아바타–말풍선 간격, 아이콘–텍스트)
- `--space-3: 12px` (목록 아이템 상하 패딩, 카드 내부 여백)
- `--space-4: 16px` (화자 변경 간격, 헤더 좌우 패딩, 모바일 화면 여백)
- `--space-5: 20px` (모달 내부 패딩, 날짜 구분선 여백)
- `--space-6: 24px` (PIN 카드 내부 섹션 간격)
- `--space-8: 32px` (빈 상태 일러스트–텍스트 간격)

### 그림자 3단계 사용처
1. `--shadow-1`: 말풍선, 아바타 미세 입체감, 시스템 필, 입력창 포커스 전 기본 깊이
2. `--shadow-2`: 상단 유리 헤더 하단 경계, 스크롤-투-바텀 버튼, `@멘션` 자동완성 팝업, 툴팁
3. `--shadow-3`: 이모티콘 피커, 친구 초대 모달, 내보내기 확인 다이얼로그, PIN 잠금 카드

---

## 4. AI 5명 아이덴티티

아바타는 32px~44px 소형 크기에서도 즉각 식별되도록 색상환을 5등분(에메랄드·코발트·앰버·바이올렛·크림슨)하고, 이름표 색상은 라이트(`#BACEE0` 하늘색 캔버스 위)와 다크(`#182130` 캔버스 위) 모두 WCAG AA(4.5:1 이상) 대비를 충족하도록 분리한다.

| AI | 아바타 배경 (2색 그라디언트) | 심볼 | 역할 배지 (텍스트 / 배경 라이트 · 다크) | 말풍선 이름표 색 (라이트 · 다크) | 상태문구 예시 |
| --- | --- | --- | --- | --- | --- |
| **뭉치 (Pickle)** | `linear-gradient(135deg, #34D399 0%, #059669 100%)` | 🥒 | **비서** · `#047857 / #DCFCE7` · `#6EE7B7 / rgba(16,185,129,0.20)` | `#065F46` · `#6EE7B7` | 오늘 할 일 3건 정리 끝. 호출하시면 바로 뜁니다 |
| **코덱스 (Codex)** | `linear-gradient(135deg, #38BDF8 0%, #2563EB 100%)` | ⚙️ | **개발** · `#1D4ED8 / #DBEAFE` · `#93C5FD / rgba(59,130,246,0.22)` | `#1E40AF` · `#7DD3FC` | 빌드 초록불. 버그 로그 던져주시면 바로 잡습니다 |
| **클로드 (Claude)** | `linear-gradient(135deg, #F59E0B 0%, #D95B38 100%)` | 🪶 | **기획** · `#B45309 / #FEF3C7` · `#FCD34D / rgba(245,158,11,0.22)` | `#9A3412` · `#FDBA74` | 문장 군더더기 덜어내는 중. 구조부터 깔끔하게 |
| **제미나이 (Gemini)** | `linear-gradient(135deg, #A855F7 0%, #4F46E5 100%)` | ✨ | **리서치** · `#6D28D9 / #EDE9FE` · `#C4B5FD / rgba(139,92,246,0.24)` | `#5B21B6` · `#C4B5FD` | 레퍼런스 12건 스캔 완료. 비교표 바로 꺼내드릴게요 |
| **그록 (Grok)** | `linear-gradient(135deg, #FB7185 0%, #BE123C 100%)` | ⚡ | **팩트체크** · `#BE123C / #FFE4E6` · `#FDA4AF / rgba(244,63,94,0.22)` | `#9F1239` · `#FDA4AF` | 돌려 말하기 금지. 지금 팩트가 뭔지부터 짚죠 |

- **아바타 내부 공통 마감**: `box-shadow: inset 0 1px 1px rgba(255,255,255,0.45), inset 0 -1px 2px rgba(0,0,0,0.18);`
- **배지 규격**: 높이 `18px`, 패딩 `0 6px`, `border-radius: 999px`, 이름표 오른쪽 `6px` 간격.

---

## 5. 모션 스펙 표

모든 UI 모션은 GPU 컴포지터 속성(`transform`, `opacity`, `clip-path`)만 사용하고, `scale(0)` 시작과 `ease-in` 커브를 금지한다. 호버 효과는 `@media (hover: hover) and (pointer: fine)` 내부에만 선언한다.

### 공통 이징 토큰
- `--ease-spring`: `cubic-bezier(0.22, 1.24, 0.36, 1)` (경쾌한 미세 오버슈트)
- `--ease-out`: `cubic-bezier(0.23, 1, 0.32, 1)` (즉각 반응 감속)
- `--ease-drawer`: `cubic-bezier(0.32, 0.72, 0, 1)` (iOS식 패널·모달 전환)
- `--ease-in-out`: `cubic-bezier(0.65, 0, 0.35, 1)` (연속 루프·테마 스위칭)

### 마이크로 인터랙션 12종

| 이름 | 트리거 | transform · opacity (및 origin) | duration | easing (`cubic-bezier`) | 지연 (delay) |
| --- | --- | --- | --- | --- | --- |
| **1. 말풍선 입장 스프링** | 메시지 전송/수신 DOM 추가 | `translate3d(0, 12px, 0) scale(0.94)` + `opacity: 0` → `translate3d(0,0,0) scale(1)` + `opacity: 1` (내 말풍선 `origin: right bottom`, 남 `origin: left bottom`) | `260ms` | `cubic-bezier(0.22, 1.24, 0.36, 1)` | `0ms` (다중 수신 시 `45ms` 스태거, 최대 3개) |
| **2. 타이핑 점 3개** | AI 응답 대기 상태 활성 | 점 1·2·3 각각 `translateY(0) scale(0.88)` `opacity: 0.4` ↔ `translateY(-4px) scale(1.08)` `opacity: 1` (무한 루프) | `900ms` | `cubic-bezier(0.45, 0.05, 0.55, 0.95)` | 점 1 `0ms` / 점 2 `140ms` / 점 3 `280ms` |
| **3. 아바타 글로우 펄스** | 해당 AI 타이핑 중 | 아바타 뒤 가상 링(`::after`) `scale(1)` `opacity: 0.55` → `scale(1.26)` `opacity: 0` (AI 고유색 링) | `1400ms` | `cubic-bezier(0.23, 1, 0.32, 1)` | `0ms` (무한 반복, 응답 완료 시 `opacity: 0` 180ms 감쇠) |
| **4. 초대 모달 슬라이드** | 상단 `+초대` 클릭 | 딤 백드롭 `opacity: 0 → 1` (`180ms`), 모달 본체 `translateY(16px) scale(0.96)` `opacity: 0` → `translateY(0) scale(1)` `opacity: 1` (`origin: center`) | 진입 `260ms` / 퇴장 `180ms` | `cubic-bezier(0.32, 0.72, 0, 1)` | 모달 본체 `20ms` |
| **5. 시스템 필 입장** | 초대·퇴장·날짜 변경 이벤트 | `translateY(6px) scale(0.96)` `opacity: 0` → `translateY(0) scale(1)` `opacity: 1` | `220ms` | `cubic-bezier(0.23, 1, 0.32, 1)` | `0ms` |
| **6. 좌측 레일 탭 전환** | 친구/채팅 탭 클릭 | 활성 인디케이터 필 `translateY(var(--tab-y))` 이동 + 목록 뷰 `translateX(8px)` `opacity: 0` → `0` / `1` | 인디케이터 `240ms` / 목록 `180ms` | 인디케이터 `cubic-bezier(0.22, 1.18, 0.36, 1)` / 목록 `cubic-bezier(0.23, 1, 0.32, 1)` | `0ms` |
| **7. 다크모드 전환** | 테마 토글 클릭 | 루트 뷰 스냅샷 `clip-path: circle(0% at var(--tx) var(--ty))` → `circle(150% at var(--tx) var(--ty))` (미지원 브라우저 시 아이콘 `rotate(180deg) scale(0.85 → 1)` + 컬러 `220ms`) | `360ms` | `cubic-bezier(0.65, 0, 0.35, 1)` | `0ms` |
| **8. 이모티콘 피커** | 컴포저 이모티콘 버튼 클릭 | `translateY(10px) scale(0.94)` `opacity: 0` → `translateY(0) scale(1)` `opacity: 1` (`origin: right bottom`, 모바일 `bottom center`) | 진입 `240ms` / 퇴장 `160ms` | `cubic-bezier(0.22, 1.2, 0.36, 1)` | 내부 탭 이모티콘 그리드 `30ms` |
| **9. 전송 버튼 Press** | `:active` 또는 `Enter` 전송 | 버튼 `scale(0.94)` → `scale(1)` + 종이비행기 아이콘 `translate3d(3px, -3px, 0) scale(0.92)` → 원위치 복귀 | 누름 `90ms` / 복귀 `180ms` | `cubic-bezier(0.22, 1.24, 0.36, 1)` | `0ms` |
| **10. 스크롤-투-바텀** | 하단에서 `240px` 이상 스크롤 업 | `translateY(14px) scale(0.9)` `opacity: 0` → `translateY(0) scale(1)` `opacity: 1` (새 메시지 도착 시 배지 `scale(1.12 → 1)`) | 진입 `200ms` / 퇴장 `140ms` | `cubic-bezier(0.23, 1, 0.32, 1)` | `0ms` |
| **11. @멘션 팝업** | 입력창 `@` 타이핑 | `translateY(8px) scale(0.96)` `opacity: 0` → `translateY(0) scale(1)` `opacity: 1` (`origin: left bottom`) | `160ms` | `cubic-bezier(0.23, 1, 0.32, 1)` | `0ms` (키보드 상하 선택 이동은 `0ms` 즉시) |
| **12. PIN 오답 셰이크** | 4자리 PIN 불일치 | PIN 점 4개 컨테이너 `translateX(0 → -8px → 8px → -5px → 5px → 0)` + 점 색상 `--status-unread` | `320ms` | `cubic-bezier(0.36, 0.07, 0.19, 0.97)` | `0ms` (종료 후 `120ms` 뒤 입력 초기화) |

### `prefers-reduced-motion: reduce` 처리 규칙
- 모든 `translate`·`scale`·`rotate`·`clip-path` 모션과 무한 루프(타이핑 점 바운스, 아바타 펄스)를 중단한다.
- 의미 전달용 상태 변화(모달 열림, 말풍선 등장, 탭 전환)만 `opacity 120ms ease-out`으로 치환하고, 타이핑 상태는 정적 3점의 `opacity` 교차(1.6s 완만 페이드) 또는 텍스트 `"입력 중..."`으로 대체한다.

---

## 6. 유리질감 / 광택 규칙

유리질감은 **고정된 상위 플로팅 레이어 4곳에만 제한**한다. 스크롤 영역 내부 요소에 `backdrop-filter`를 쓰지 않아야 60fps를 유지한다.

### 레이어별 수치

| 적용 대상 | `backdrop-filter` (`-webkit-` 병기) | 배경 반투명 레이어 (라이트 / 다크) | 보더 & 내부 광택 (`inset` 하이라이트) |
| --- | --- | --- | --- |
| **채팅방 상단 헤더 / 하단 컴포저** | `blur(14px) saturate(165%)` | `rgba(244,248,252,0.76)` / `rgba(24,33,48,0.78)` | 하단(헤더) 또는 상단(컴포저) `1px solid var(--border-subtle)` + `box-shadow: inset 0 1px 0 var(--glass-highlight);` |
| **이모티콘 피커 / @멘션 팝업** | `blur(18px) saturate(180%)` | `rgba(255,255,255,0.82)` / `rgba(22,27,38,0.84)` | `1px solid var(--glass-border)` + `box-shadow: inset 0 1px 0 var(--glass-highlight), var(--shadow-3);` |
| **초대 모달 / PIN 잠금 오버레이** | 백드롭 `blur(10px)` / 카드 `blur(20px) saturate(180%)` | 백드롭 `rgba(15,23,42,0.28)` / `rgba(4,7,14,0.56)` | 카드 `1px solid var(--glass-border)` + `box-shadow: inset 0 1px 0 var(--glass-highlight), inset 0 -1px 0 rgba(0,0,0,0.06), var(--shadow-3);` |
| **스크롤-투-바텀 / 시스템 필** | `blur(10px) saturate(140%)` | 필 `var(--system-pill-bg)` / 버튼 `var(--glass-bg)` | `1px solid var(--glass-border)` + `box-shadow: inset 0 1px 0 rgba(255,255,255,0.4), var(--shadow-2);` |

### 말풍선 미세 광택 (GPU 비용 0, `backdrop-filter` 미사용)
- **내 말풍선(옐로)**: `background: linear-gradient(180deg, rgba(255,255,255,0.22) 0%, rgba(255,255,255,0) 45%), var(--bubble-me-bg);` + `box-shadow: inset 0 1px 0 rgba(255,255,255,0.48), var(--shadow-1);`
- **남 말풍선**: `box-shadow: inset 0 1px 0 var(--glass-highlight), var(--shadow-1);`
- **상한선**: 어떤 요소도 `blur(20px)` 초과 금지 (Safari GPU 메모리 스파이크 방지).

---

## 7. 이모티콘 300개 톤 가이드

모든 이모티콘은 외부 이미지 없이 **인라인 SVG (`viewBox="0 0 120 120"`)**로 렌더링한다. 피커 그리드는 `56px × 56px`(4열, `gap: 8px`), 채팅창 전송 크기는 `104px × 104px`로 고정한다.

### 4개 탭 스타일 규격

| 탭 (수량) | 캐릭터 / 소재 | 선 두께 (`stroke-width`) | 얼굴·체형 비율 | 컬러 팔레트 규칙 |
| --- | --- | --- | --- | --- |
| **1. 뭉치 (60개)** | 통통한 오이피클 비서 캐릭터 (미니 안경·클립보드·커피 소품) | 외곽 `3.5px`, 내부 디테일 `2.2px`, `stroke-linecap: round; stroke-linejoin: round` | 2등신(머리:몸통 `65:35`), 눈 간격 넓게(`36px`), 볼터치 타원 `10×6px` | 메인 `#34D399` / 음영 `#059669` / 하이라이트 `#A7F3D0` / 선 `#134E4A` / 볼터치 `#FB7185` |
| **2. 카피바라 (60개)** | 무표정 힐링 카피바라 (머리 위 유자·온천 수건·노트북) | 외곽 `3.2px`, 표정선 `2.4px` (둥글고 느긋한 곡선 위주) | 납작 사각타원 머리(가로:세로 `1.25:1`), 반쯤 감긴 눈(`y=54`), 큰 코패드 | 메인 `#C89B6E` / 음영 `#9C6F47` / 코·귀 `#5C3D24` / 유자 `#FACC15` / 선 `#3E2715` |
| **3. 4대장 (60개)** | 코덱스(15)·클로드(15)·제미나이(15)·그록(15) SD 캐릭터 | 외곽 `3px`, 시그니처 소품(기어·깃펜·별·번개) `2px` | 공통 2.2등신 미니 헤더형(머리 `56px` 원형·스쿼클 변주) + 각자 심볼 소품 필수 노출 | 각 AI 섹션 4 그라디언트 2색 + 흰색 하이라이트 `#FFFFFF` + 공통 어두운 윤곽 `#1E293B` |
| **4. 리액션·텍스트콘 (120개)** | 한국어 실전 단톡 멘트 80개(`ㅇㅋ`, `확인!`, `천재`, `잠시만`, `퇴근`, `회의 ㄱ`) + 심볼 리액션 40개(하트·불꽃·박수·물음표) | 텍스트 외곽 스트로크 `4px` (`paint-order: stroke fill`), 배경 스티커 테두리 `2.5px` | 캔버스 `84%` 점유, Pretendard `900` 기울기 `-4deg ~ +4deg` 다이내믹 배치 | 고대비 4세트: 카톡옐로 `#FEE500`+`#191600`, 피클그린 `#34D399`+`#064E3B`, 코랄 `#FB7185`+`#FFFFFF`, 인디고 `#4F46E5`+`#FFFFFF` |

### 공통 SVG 애니메이션 6종 (`transform-box: fill-box; transform-origin: center;`)
채팅창 전송 직후 2회 재생 후 정지, 피커에서는 호버 시 재생, `prefers-reduced-motion: reduce` 시 정지.

1. **스퀴시 바운스 (`emo-bounce`)**: `scale(1,1)` → `scale(1.08, 0.92)` → `scale(0.95, 1.07) translateY(-6px)` → `scale(1,1)` (`560ms`, `cubic-bezier(0.22, 1.24, 0.36, 1)`) — 인사·환호·완료
2. **도리도리/끄덕 (`emo-nod`)**: `rotate(0deg)` → `rotate(-8deg)` → `rotate(8deg)` → `rotate(-4deg)` → `rotate(0deg)` (`520ms`, `ease-in-out`) — 동의·고민·거절
3. **두근 펄스 (`emo-pulse`)**: `scale(1)` → `scale(1.12)` → `scale(0.98)` → `scale(1.08)` → `scale(1)` (`640ms`, `cubic-bezier(0.23, 1, 0.32, 1)`) — 하트·감동·응원
4. **둥실 부유 (`emo-float`)**: `translateY(0)` ↔ `translateY(-5px)` (`1400ms`, `cubic-bezier(0.45, 0.05, 0.55, 0.95)`) — 카피바라 힐링·명상·대기
5. **팡 팝인 (`emo-pop`)**: `scale(0.86) rotate(-6deg)` `opacity: 0.4` → `scale(1.06) rotate(2deg)` `opacity: 1` → `scale(1) rotate(0deg)` (`320ms`, `cubic-bezier(0.22, 1.28, 0.36, 1)`) — 텍스트콘·충격·정답
6. **반짝 샤인 (`emo-sparkle`)**: 보조 별/광택 레이어만 `scale(0.6) rotate(0deg) opacity: 0.3` ↔ `scale(1.15) rotate(25deg) opacity: 1` (`800ms`, `ease-out`) — 제미나이·아이디어·칭찬

---

## 8. 안티패턴 3개

1. **스크롤되는 말풍선·채팅 목록 행에 `backdrop-filter` 남발 금지**
   - 수십 개의 말풍선마다 블러 레이어가 합성되면 GPU 필레이트가 폭발해 스크롤이 30fps 이하로 무너진다. `backdrop-filter`는 고정 크롬 4곳(헤더·컴포저·피커·모달)에만 쓰고, 말풍선은 불투명 단색 + 미세 `linear-gradient` + `inset` 보더로 광택을 낸다.
2. **`scale(0)` 시작·`transition: all`·레이아웃 속성(`width`/`height`/`top`/`margin`) 애니메이션 금지**
   - `scale(0)`은 UI가 허공에서 튀어나오는 어색함을 만들고, `width`/`height` 애니메이션은 매 프레임 리플로우를 유발한다. 모든 모션은 `scale(0.92~0.96)` + `opacity`와 `transform`으로 한정하고, `@멘션` 키보드 화살표 탐색 같은 고빈도 조작은 `0ms` 즉각 반응으로 둔다.
3. **다크모드 원색 `#FEE500` 무보정 + 과도한 네온 글로우(`box-shadow` 발광 남발) 금지**
   - 어두운 배경 위 원색 `#FEE500`과 AI별 과한 네온 `box-shadow`는 할레이션(빛 번짐)을 일으켜 카톡 특유의 편안한 채팅 가독성을 파괴한다. 다크모드 내 말풍선은 `#E5CE00`으로 채도·명도를 낮추고, 발광 효과는 타이핑 중인 AI 아바타 펄스 1곳에만 제한한다.