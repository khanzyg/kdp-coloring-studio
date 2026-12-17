읽은 스킬 — design-system, design-taste-frontend, verification-before-completion. 담당 모델: 제미나이 4 네온(높음).

# P1-S3 · 디자인 토큰 정본 (`design-tokens.json` + `tokens.css`) — R2 재작업 반영판

- 작성: 2026-12-17 KST · `t3` / `t3f` · 제미나이(`gemini-4-neon`, 높음) · `job_e706ba9248a7`
- 정본 기준: `docs/03-plans/2026-12-17-uiux-master-spec.md` §1, §5-1, §5-2, §5-3, §5-4, §5-5, §5-6, §9
- 범위 준수: 기존 `ai-office-mini/chef.css`, `ai-office-mini/v5.css`, `ai-office-mini/index.html` 무수정(치환은 P2-S8). 서버 재시작·`git push`·`npm install` 없음.
- R2 반려 대응 상세표: `_work/reports/2026-12-17/p1/t3fix/report.md` 참조.

---

## 1. 산출물 및 구조

| 파일 | 역할 | 검증 상태 |
|---|---|---|
| `ai-office-mini/design-tokens.json` | 3계층(`primitive → semantic → component`), 다크·라이트 두 세트, 6톤 상태 매핑 정본 | JSON 파싱·3계층 참조·모션 계약 통과(`errors=0`) |
| `ai-office-mini/tokens.css` | 동일 값의 CSS 변수 정본(`--bg-*`, `--fg-*`, `--border-*`, `--accent-*`, `--id-*`, `--tone-*`, `--space-*`, `--dur-*`, `--ease-*`, `--radius-*`, `--shadow-*`, 컴포넌트 변수) | JSON↔CSS 292쌍 1:1 일치(기존 268쌍 + 신규 semantic 간격 16쌍·모션 8쌍), 비프리미티브 raw hex/rgba 0건, 컴포넌트 `--p-*` 직접 참조 0건 |
| `_work/reports/2026-12-17/p1/t3/verify_tokens.py` | 표준 라이브러리 전용 3계층 참조 강제·정합성·모션/감소모션·WCAG 2.1 대비·`core.js` 대조 자동 검증 스크립트 | `exit 0` (`errors=0`, `checks=9`) |
| `_work/reports/2026-12-17/p1/t3/report.md` | 본 보고서(대비 계산표, `core.js` 대조, raw hex 금지 규칙, 마이그레이션 순서) | 실측 수치와 일치하도록 갱신 완료 |

### 3계층 및 테마 계약
1. **Primitive (`--p-*`)**: 원시 색상·간격(`4/6/8/10/12/16/20/24px`)·타이포(`Pretendard`, `12/13/14/16/20/28px`, 행간 `1.45`, `tabular-nums`)·라운드(`6/10/14/999px`)·그림자·모션(§5-2 기본 척도 `100/160/220/360ms` + §5-6 카탈로그 `120/180ms`, `reduced 120ms`, `cubic-bezier(.23,1,.32,1)`) 정의. **원시 hex·rgba는 이 계층에만 존재한다.**
2. **Semantic**: 공유 시맨틱(`--id-*`, `--font-*`/`--text-*`/`--leading-*`/`--num-tabular`, `--space-*`, `--radius-*`, `--dur-*`/`--ease-*`)과 테마별 시맨틱 — 다크(`:root` 기본값, Warm Midnight Atelier)와 라이트(`:root[data-color-scheme="light"]`, `:root[data-theme="light"]`, `:root[data-theme="day-studio"]`) 각 18개 키를 분리한다. `@media (prefers-color-scheme: light)`는 기존 다크 기본 화면을 의도치 않게 뒤집지 않도록 `:root[data-color-scheme="auto"]` 선택 시에만 적용한다.
3. **Component**: §5-1 레이아웃 그리드(`clamp(280px,21vw,320px)` / `minmax(0,1fr)` / `clamp(320px,25vw,388px)` 등), §5-4 컴포넌트 6종(셰프 배지·주문 티켓·DAG·직원 트리·티키타카 피드·진행 바), §5-5 터치·입력 규격(`44px`, `48px`, `16px`), §5-6 모션(`--ctrl-press-dur: var(--dur-press)` `120ms`, `--ticket-enter-dur: var(--dur-enter)` `180ms`)을 선언한다. **컴포넌트 84개 중 토큰 참조 52개는 전부 Semantic 계층만 거치며(Primitive 직접 참조 0건, raw hex 0건), 나머지 32개는 컴포넌트 고유 치수·그리드 리터럴이다.** 일반 DOM 선택자 규칙은 넣지 않아 P1/P2 병행 로딩 시 기존 `v5.css`·`chef.css`와 충돌하지 않는다.
4. **동작 줄이기 (§5-6)**: `@media (prefers-reduced-motion: reduce)`에서 이동/전환/누름/진입용 `--dur-100`~`--dur-360` 및 `--dur-instant`/`--dur-press`/`--dur-fast`/`--dur-enter`/`--dur-base`/`--dur-slow`를 모두 `0ms`로 낮추고, 불투명도 전용 `--dur-reduced: 120ms`만 유지한다.

---

## 2. 신원색 `core.js` 실코드 대조 결과

과제 지시 경로인 `desktop/stage/core.js`는 **저장소에 존재하지 않는다(`[확인]`)**. 정본 명세 §1이 인용한 `core.js:15–18`의 실제 경로는 **`scripts/office_ui/js/core.js:15–19`**이며, 데스크톱 무대와 인앱 JS 전체를 함께 대조한 결과는 다음과 같다.

| 에이전트 | 토큰 | 명세 정본 | `scripts/office_ui/js/core.js:15–19` | `desktop/stage/world3d.js` · `world_ken.js` · `bubbles.js` | `desktop/stage/stage.js` · `scene.js` | 현행 `ai-office-mini/v5.js:18–23` · `ken.js:35–40` |
|---|---|---|---|---|---|---|
| 코덱스 | `--id-codex` | `#2dd4a7` | `#2dd4a7` (일치) | `#2dd4a7` (일치) | `#2dd4a7` (일치) | `#7BD88F` (**불일치**) |
| 클로드 | `--id-claude` | `#fb923c` | `#fb923c` (일치) | `#fb923c` (일치) | `#fb923c` (일치) | `#FF8F70` (**불일치**) |
| 제미나이 | `--id-gemini` | `#7c9dff` | `#7c9dff` (일치) | `#7c9dff` (일치) | `#7c9dff` (일치) | `#A78BFA` (**불일치**) |
| 그록 | `--id-grok` | `#c084fc` | `#c084fc` (일치) | `#c084fc` (일치) | `#c084fc` (일치) | `#38BDF8` (**불일치 — 뭉치색 혼용**) |
| 뭉치 | `--id-mungchi` | `#38bdf8` | `#38bdf8` (일치) | `#38bdf8` (일치) | `#38bdf8` (일치) | `#FFB347` (**불일치**) |
| 말랑이(뮤즈) | `--id-muse` | `#ff7ac8` | **미정의** (§9 명시) | `#ff7ac8` (일치) | **미정의** | `#8B9DFF` (**불일치**) |

- **판정**: `scripts/office_ui/js/core.js`의 5인 색상은 정본과 100% 일치하며, `muse`(`#ff7ac8`)는 `core.js`에 없고 `desktop/stage/world3d.js`·`world_ken.js`·`bubbles.js`에 정본과 동일하게 들어가 있다.
- **인계 메모**: 현행 `ai-office-mini/v5.js`와 `ken.js`는 6인 전원의 신원색이 정본과 다르며 특히 그록에 뭉치색(`#38BDF8`)이 배정돼 있다. P2-S6(2.5D) 및 P3-S10(3D 방) 교체 시 `getComputedStyle(document.documentElement).getPropertyValue('--id-*')` 또는 `design-tokens.json` 단일 정본으로 일괄 치환해야 한다.

---

## 3. WCAG 2.1 대비 검증 결과표

`_work/reports/2026-12-17/p1/t3/verify_tokens.py` 실행 결과다(WCAG 2.1 상대 휘도 공식, sRGB 선형화 임계치 `0.04045`, 반투명 색상은 각 배경 면에 알파 합성 후 계산).
- 판정 표기: `PASS`(대상 기준 충족), `UI-3.0`(4.5:1 본문 기준 미만이나 3.0:1 아이콘·큰 글씨·경계 기준 충족), `FAIL`(3.0:1 미만).

### 3-1. 다크 테마 (Dark)

| 토큰 | 값 | 용도 기준 | on `--bg-canvas` (`#091619`) | on `--bg-panel` (`#102429`) | on `--bg-elevated` (`#173239`) |
|---|---|---|---:|---:|---:|
| `--fg-primary` | `#f4efe6` | 본문 4.5:1 | 16.08:1 (PASS) | 14.04:1 (PASS) | 11.82:1 (PASS) |
| `--fg-muted` | `#9fb5b8` | 본문 4.5:1 | 8.57:1 (PASS) | 7.48:1 (PASS) | 6.30:1 (PASS) |
| `--accent-copper` | `#d47d42` | 본문 4.5 / UI 3.0 | 5.97:1 (PASS) | 5.21:1 (PASS) | 4.39:1 (UI-3.0) |
| `--border-subtle` | `rgba(244,239,230,.14)` | 장식 구분선 / 경계 3.0 | 1.45:1 (FAIL) | 1.49:1 (FAIL) | 1.50:1 (FAIL) |
| `--border-strong` | `rgba(244,239,230,.40)` | 조작 경계 3.0:1 | 3.48:1 (PASS) | 3.40:1 (PASS) | 3.19:1 (PASS) |
| `--tone-idle` | `#8fa3a6` | 본문 4.5 / 아이콘 3.0 | 6.98:1 (PASS) | 6.09:1 (PASS) | 5.13:1 (PASS) |
| `--tone-running` | `#f59e0b` | 본문 4.5 / 아이콘 3.0 | 8.57:1 (PASS) | 7.48:1 (PASS) | 6.30:1 (PASS) |
| `--tone-reviewing` | `#60a5fa` | 본문 4.5 / 아이콘 3.0 | 7.24:1 (PASS) | 6.32:1 (PASS) | 5.32:1 (PASS) |
| `--tone-done` | `#34d399` | 본문 4.5 / 아이콘 3.0 | 9.58:1 (PASS) | 8.36:1 (PASS) | 7.04:1 (PASS) |
| `--tone-failed` | `#f87171` | 본문 4.5 / 아이콘 3.0 | 6.66:1 (PASS) | 5.81:1 (PASS) | 4.89:1 (PASS) |
| `--tone-approval` | `#fbbf24` | 본문 4.5 / 아이콘 3.0 | 11.03:1 (PASS) | 9.63:1 (PASS) | 8.11:1 (PASS) |
| `--id-codex` | `#2dd4a7` | 신원색 3.0 / 4.5 | 9.72:1 (PASS) | 8.49:1 (PASS) | 7.14:1 (PASS) |
| `--id-claude` | `#fb923c` | 신원색 3.0 / 4.5 | 8.14:1 (PASS) | 7.10:1 (PASS) | 5.98:1 (PASS) |
| `--id-gemini` | `#7c9dff` | 신원색 3.0 / 4.5 | 7.12:1 (PASS) | 6.22:1 (PASS) | 5.24:1 (PASS) |
| `--id-grok` | `#c084fc` | 신원색 3.0 / 4.5 | 6.97:1 (PASS) | 6.08:1 (PASS) | 5.12:1 (PASS) |
| `--id-mungchi` | `#38bdf8` | 신원색 3.0 / 4.5 | 8.60:1 (PASS) | 7.50:1 (PASS) | 6.32:1 (PASS) |
| `--id-muse` | `#ff7ac8` | 신원색 3.0 / 4.5 | 7.78:1 (PASS) | 6.79:1 (PASS) | 5.72:1 (PASS) |

- 강조 버튼 전경: `--fg-on-accent` (`#091619`) on `--accent-copper` (`#d47d42`) = **5.97:1 (PASS)**.

### 3-2. 라이트 테마 (Light)

| 토큰 | 값 | 용도 기준 | on `--bg-canvas` (`#f5f2eb`) | on `--bg-panel` (`#ffffff`) | on `--bg-elevated` (`#ece7dc`) |
|---|---|---|---:|---:|---:|
| `--fg-primary` | `#0b1f22` | 본문 4.5:1 | 15.23:1 (PASS) | 17.03:1 (PASS) | 13.81:1 (PASS) |
| `--fg-muted` | `#465c60` | 본문 4.5:1 | 6.35:1 (PASS) | 7.09:1 (PASS) | 5.75:1 (PASS) |
| `--accent-copper` | `#a45622` | 본문 4.5 / UI 3.0 | 4.78:1 (PASS) | 5.34:1 (PASS) | 4.33:1 (UI-3.0) |
| `--border-subtle` | `rgba(11,31,34,.14)` | 장식 구분선 / 경계 3.0 | 1.33:1 (FAIL) | 1.33:1 (FAIL) | 1.32:1 (FAIL) |
| `--border-strong` | `rgba(11,31,34,.50)` | 조작 경계 3.0:1 | 3.23:1 (PASS) | 3.32:1 (PASS) | 3.15:1 (PASS) |
| `--tone-idle` | `#526669` | 본문 4.5 / 아이콘 3.0 | 5.42:1 (PASS) | 6.06:1 (PASS) | 4.92:1 (PASS) |
| `--tone-running` | `#b45309` | 본문 4.5 / 아이콘 3.0 | 4.49:1 (UI-3.0) | 5.02:1 (PASS) | 4.07:1 (UI-3.0) |
| `--tone-reviewing` | `#1d4ed8` | 본문 4.5 / 아이콘 3.0 | 5.99:1 (PASS) | 6.70:1 (PASS) | 5.43:1 (PASS) |
| `--tone-done` | `#047857` | 본문 4.5 / 아이콘 3.0 | 4.90:1 (PASS) | 5.48:1 (PASS) | 4.45:1 (UI-3.0) |
| `--tone-failed` | `#b91c1c` | 본문 4.5 / 아이콘 3.0 | 5.79:1 (PASS) | 6.47:1 (PASS) | 5.25:1 (PASS) |
| `--tone-approval` | `#a16207` | 본문 4.5 / 아이콘 3.0 | 4.40:1 (UI-3.0) | 4.92:1 (PASS) | 3.99:1 (UI-3.0) |
| `--id-codex` | `#2dd4a7` | 신원색 3.0 / 4.5 | 1.69:1 (FAIL) | 1.89:1 (FAIL) | 1.54:1 (FAIL) |
| `--id-claude` | `#fb923c` | 신원색 3.0 / 4.5 | 2.02:1 (FAIL) | 2.26:1 (FAIL) | 1.84:1 (FAIL) |
| `--id-gemini` | `#7c9dff` | 신원색 3.0 / 4.5 | 2.31:1 (FAIL) | 2.58:1 (FAIL) | 2.10:1 (FAIL) |
| `--id-grok` | `#c084fc` | 신원색 3.0 / 4.5 | 2.36:1 (FAIL) | 2.64:1 (FAIL) | 2.14:1 (FAIL) |
| `--id-mungchi` | `#38bdf8` | 신원색 3.0 / 4.5 | 1.92:1 (FAIL) | 2.14:1 (FAIL) | 1.74:1 (FAIL) |
| `--id-muse` | `#ff7ac8` | 신원색 3.0 / 4.5 | 2.12:1 (FAIL) | 2.37:1 (FAIL) | 1.92:1 (FAIL) |

- 강조 버튼 전경: `--fg-on-accent` (`#ffffff`) on `--accent-copper` (`#a45622`) = **5.34:1 (PASS)**.
- 라이트 신원 배지 전경: `--fg-on-id` (`#0b1f22`) on `--id-*` 채움 칩 = codex **8.99:1**, claude **7.52:1**, gemini **6.59:1**, grok **6.44:1**, mungchi **7.95:1**, muse **7.19:1** (전원 4.5:1 PASS).

### 3-3. 실측 판정 및 사용 규칙 (명세 원값 보존)
정본 §5-2·§5-3·§1 값을 임의로 변조하지 않고 그대로 유지하되, 실측에서 확인된 경계 조건을 다음과 같이 사용 규칙으로 고정한다.
1. **다크 6톤·신원색**: 모든 면(`canvas`/`panel`/`elevated`)에서 본문 4.5:1 이상 통과(4.89~11.03:1). 단 `--accent-copper`(`#d47d42`)는 `--bg-elevated` 위에서 4.39:1이므로 소형 본문 텍스트로 쓰지 않고 아이콘·강조선·버튼 채움(`--fg-on-accent` 조합 5.97:1)으로 사용한다.
2. **라이트 6톤**: `--bg-panel`(`#ffffff`) 위에서는 6종 전부 4.5:1 이상 통과(4.92~6.70:1)하며, 모든 면에서 아이콘·경계 3.0:1 이상을 통과한다(최저 3.99:1). `--bg-canvas`·`--bg-elevated` 위에서는 `--tone-running`(4.49 / 4.07), `--tone-approval`(4.40 / 3.99), `--tone-done`(4.45 on elevated)이 4.5:1을 소폭 하회하므로, 라이트 상태 배지는 `--bg-panel` 카드 위에 배치하거나 3px 좌측 상태선·SVG 아이콘에 톤을 쓰고 라벨 텍스트는 `--fg-primary`를 병기한다(§5-3 색 단독 금지).
3. **라이트 신원색 (`--id-*`)**: 명세 §1이 다크 `core.js` 6색을 단일 신원색으로 채택했기 때문에 라이트 면 위 직접 텍스트·단독 아이콘으로 쓰면 1.54~2.64:1로 미달한다. 라이트 테마에서는 `--id-*`를 **채움 칩 + `--fg-on-id` (`#0b1f22`)** 조합(6.44~8.99:1) 또는 아바타 링·좌측 인디케이터(텍스트는 `--fg-primary`)로만 사용한다.
4. **경계선 분리**: 명세 `--border-subtle`(`.14`)은 1.32~1.50:1로 구역 분리용 장식 헤어라인 전용이다. 입력창·버튼·DAG 간선·체크박스 등 WCAG 1.4.11(3:1) 대상 경계에는 보조 시맨틱 토큰 `--border-strong`(다크 3.19~3.48:1, 라이트 3.15~3.32:1)과 `--border-focus`를 사용한다.

### 3-4. 6톤 상태 키 매핑 인계 (P1-S5 완료 연동)
- `design-tokens.json`의 `semantic.shared.toneMap`에 §5-3 표의 18개 명시 상태 키를 그대로 수록했다(`stopped`는 `idle` 그룹 유지, 실패색 금지).
- `chef.js`의 25개(+보조 별칭) 전체 상태 매핑은 `t5/report.md`에서 확정 완료됐다.

---

## 4. Raw Hex 사용 금지 규칙 및 마이그레이션 순서

### 4-1. Raw Hex 사용 금지 규칙 (P1-S4 이후 전 컴포넌트 적용)
1. **원시 hex 허용 구역 단일화**: `#rrggbb` 및 원시 `rgba(...)`는 오직 `ai-office-mini/design-tokens.json`의 `primitive`와 `ai-office-mini/tokens.css`의 `--p-*` 블록에만 작성한다.
2. **컴포넌트 계층 3계층 참조 규칙**: `component` 계층 토큰은 `primitive`를 직접 참조하지 않고 반드시 `semantic` 계층(`--space-*`, `--dur-*`, `--bg-*`, `--fg-*`, `--border-*`, `--accent-*`, `--tone-*`, `--id-*`, `--radius-*`, `--ease-*`)만 참조한다.
3. **투명도 변형 규칙**: 반투명 상태 배경이 필요할 때는 원시 `rgba(r,g,b,a)`를 새로 적지 않고 `color-mix(in srgb, var(--tone-running) 14%, transparent)` 등 토큰 기반 합성만 사용한다.
4. **그림자 제한**: `box-shadow`는 팝오버·바텀시트에만 `var(--shadow-popover)`로 허용하며 일반 카드·배지에는 그림자를 남발하지 않는다(§5-2).
5. **CI/검수 게이트**: `verify_tokens.py`로 3계층 참조·raw hex/rgba 0건·모션/감소모션 계약·JSON↔CSS 정합성을 자동 검증한다.

### 4-2. 단계별 마이그레이션 현황
1. **Step A–B 완료 (P1-S5)**: `ai-office-mini/chef.css` 1행 `@import url("tokens.css");` 연동 및 raw hex 0건 완료.
2. **Step C 완료 (P1-S4)**: `office.talk.v1`의 `author.colorToken`(`--id-codex` 등) 계약 정렬.
3. **Step D–E 예정 (P2-S6 / P2-S8 / P3-S10)**: `v5.css`, `v5.js`, `ken.js`, `index.html` 인라인 스타일의 레거시 팔레트와 구형 신원색 6종을 `tokens.css`·`design-tokens.json` 정본으로 치환.

---

## 5. 자체 검증 증거

- `python -B -X utf8 _work/reports/2026-12-17/p1/t3/verify_tokens.py` 실행 결과: `exit 0`, `STRUCTURE_AND_PARITY: errors=0, checks=9, verified_pairs=292, chain_pairs=52, json_comp_refs=(semantic:52, primitive:0, literal:32), css_comp_refs=(semantic:52, primitive:0, literal:32), wcag_pairs=110`.
- R2 반려 대응 및 헤드리스 Chrome 390/1440px 실측 상세는 `_work/reports/2026-12-17/p1/t3fix/report.md`에 기록.
