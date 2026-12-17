읽은 스킬 — design-system, design-taste-frontend, verification-before-completion. 담당 모델: 제미나이 4 네온(높음).

# P1-S3 토큰 재작업 보고서 (`t3f` — R2 반려 대응)

- 작성: 2026-12-17 KST · `t3f` · 제미나이(`gemini-4-neon`, 높음) · `job_e706ba9248a7`
- 정본 명세: `docs/03-plans/2026-12-17-uiux-master-spec.md` (§1, §5-1, §5-2, §5-3, §5-4, §5-5, §5-6, §9)
- 이전 판정 원문: `job_41c91d524952` `_work/reports/2026-12-17/p1/r2/review.json` · `r2/report.md` (`verdict: "fail"`)
- 쓰기 범위 준수: `ai-office-mini/design-tokens.json`, `ai-office-mini/tokens.css`, `_work/reports/2026-12-17/p1/t3/`, `_work/reports/2026-12-17/p1/t3fix/` 외 수정 0건. 기존 화면 CSS(`chef.css`, `v5.css`, `index.html`) 무수정, 8765·8770 서버 제어·`git push`·`npm install` 없음.

---

## 1. R2 반려 사유 대응표 (줄번호 · 변경 전 → 후)

`r2/review.json`의 재작업 항목 2건(`R2-01`, `R2-02`)과 미확인 항목 1건(`R2-03`)을 모두 점검하고 수정·실측했다.

| 이슈 ID | 정본 근거 | 대상 파일 | 변경 전 (원본 줄번호 → 값) | 변경 후 (수정본 줄번호 → 값) | 비고 |
|---|---|---|---|---|---|
| **R2-01** | §5-2 (153행, `primitive → semantic → component`) | `ai-office-mini/design-tokens.json` | `semantic.shared.space` 없음 | **L143–152**: `semantic.shared.space` 8종(`4/6/8/10/12/16/20/24` → `{primitive.space.*}`) 신설 | 공통 시맨틱 간격 계층 도입 |
| **R2-01** | §5-2 (153행) | `ai-office-mini/design-tokens.json` | **L241**: `"grid-gap": "{primitive.space.12}"` | **L258**: `"grid-gap": "{semantic.shared.space.12}"` | 최종값 `12px` 동일, 직접 참조 제거 |
| **R2-01** | §5-2 (153행) | `ai-office-mini/design-tokens.json` | **L242**: `"grid-pad": "{primitive.space.12}"` | **L259**: `"grid-pad": "{semantic.shared.space.12}"` | 최종값 `12px` 동일, 직접 참조 제거 |
| **R2-01** | §5-2 (153행) | `ai-office-mini/design-tokens.json` | **L308**: `"indent": "{primitive.space.16}"` | **L325**: `"indent": "{semantic.shared.space.16}"` | 최종값 `16px` 동일, 직접 참조 제거 |
| **R2-01** | §5-2 (153행) | `ai-office-mini/tokens.css` | `--space-*` 시맨틱 변수 없음 | **L119–127**: `--space-4` ~ `--space-24: var(--p-space-*)` 8종 신설 | JSON `semantic.shared.space`와 1:1 |
| **R2-01** | §5-2 (153행) | `ai-office-mini/tokens.css` | **L175**: `--layout-grid-gap: var(--p-space-12);` | **L193**: `--layout-grid-gap: var(--space-12);` | 참조 사슬 JSON과 동일 |
| **R2-01** | §5-2 (153행) | `ai-office-mini/tokens.css` | **L176**: `--layout-grid-pad: var(--p-space-12);` | **L194**: `--layout-grid-pad: var(--space-12);` | 참조 사슬 JSON과 동일 |
| **R2-01** | §5-2 (153행) | `ai-office-mini/tokens.css` | **L238**: `--tree-indent: var(--p-space-16);` | **L256**: `--tree-indent: var(--space-16);` | 참조 사슬 JSON과 동일 |
| **R2-01** | 실측 설명 정합 (`r2/report.md:15`) | `ai-office-mini/tokens.css`, `_work/reports/2026-12-17/p1/t3/report.md` | `tokens.css:166` "References semantic tokens only" / `t3/report.md:23` "모두 Semantic 변수 참조로만 선언" | `tokens.css:183–184` & `t3/report.md:24` "컴포넌트 84개 중 토큰 참조 52개 전부 Semantic 경유(Primitive 직접 참조 0건), 나머지 32개는 고유 치수 리터럴" | 실측(52 semantic / 0 primitive / 32 literal)과 완전 일치 |
| **R2-02** | §5-6 (196–197행, press 120ms · 티켓 진입 180ms) | `ai-office-mini/design-tokens.json` | **L104–110** `100/160/220/360/reduced`; **L256** `press-dur: {semantic.shared.motion.dur-100}` (`100ms`); **L291** `enter-dur: {semantic.shared.motion.dur-160}` (`160ms`) | **L106–112** `120`/`180` 추가(§5-2 기본 척도 보존); **L160–172** `dur-120`/`dur-180`/`dur-press`/`dur-enter` 추가; **L273** `press-dur: {semantic.shared.motion.dur-press}` (`120ms`); **L308** `enter-dur: {semantic.shared.motion.dur-enter}` (`180ms`) | §5-2 기본 척도(`100/160/220/360ms`) 무손실 보존 + §5-6 값 정렬 |
| **R2-02** | §5-6 (196–197행, 모션 감소 시 0ms · opacity 120ms) | `ai-office-mini/tokens.css` | **L84–88** `--p-dur-100/160/220/360/reduced`; **L190** `--ctrl-press-dur: var(--dur-100)`; **L223** `--ticket-enter-dur: var(--dur-160)`; **L335–347** reduced motion | **L85–91** `--p-dur-120`/`--p-dur-180` 추가; **L136–148** `--dur-120`/`--dur-180`/`--dur-press`/`--dur-enter` 추가; **L208** `--ctrl-press-dur: var(--dur-press)`; **L241** `--ticket-enter-dur: var(--dur-enter)`; **L353–369** `prefers-reduced-motion`에서 `--dur-120`/`--dur-180`/`--dur-press`/`--dur-enter` 포함 전 이동·누름·진입 `0ms`, `--dur-reduced: 120ms` 유지 | JSON↔CSS 참조 사슬 1:1 일치 |
| **R2-03** | §7 (252행, 390/1440px 넘침 0) | 헤드리스 Chrome 실측 (임시 `127.0.0.1` 에페메랄 포트, 읽기 전용) | R2에서 브라우저 미실행(미확인) | 수정본 `tokens.css` 로드 상태로 **1440×900 / 390×844 다크·라이트 + 감소모션** 5조건 실측: 가로 넘침 전원 `0px`, `pageErrors: []` | 아래 §3 실측표 참조 |

> **전체 `component` 계층 전수 점검 결과**: `layout`(13), `control`(8), `panel`(4), `popover`(4), `chefBadge`(9), `orderTicket`(10), `dag`(11), `crewTree`(7), `feed`(7), `progress`(6), `chip`(5) — 총 **84개** 중 토큰 참조 **52개 전부**가 `semantic` 계층만 경유한다(`primitive.*` / `--p-*` 직접 참조 **0건**). 나머지 32개는 높이·폭·`clamp()` 등 컴포넌트 고유 치수 리터럴이며 색상 리터럴(raw hex / `rgb()` / `rgba()`)은 **0건**이다.

---

## 2. `verify_tokens.py` 확장 및 실행 결과 (Red-Green 검증)

`_work/reports/2026-12-17/p1/t3/verify_tokens.py`에 다음 검사를 추가하고(총 **9개** 검사군, 기존 3계층·다크/라이트 268쌍·WCAG 2.1 대비·`core.js` 대조 전면 유지), 직전 반려본(`job_41c91d524952`)과 현재 수정본에 대해 Red-Green 검증을 수행했다.

### 추가된 검사 항목
1. **3계층 참조 강제 (JSON + CSS)**: `component`가 `primitive.*` 또는 `--p-*`를 직접 참조하거나 `semantic`이 `component.*`를 참조하면 즉시 실패(`exit 1`).
2. **참조 사슬 1:1 일치 (`chain_pairs`)**: JSON `component`의 `{semantic.*}` 참조 대상과 CSS `var(--*)` 참조 대상이 동일한 시맨틱 변수인지 52쌍 전수 대조.
3. **모션 카탈로그 및 `prefers-reduced-motion` 계약**: §5-2 기본 척도(`100/160/220/360ms`, `cubic-bezier(.23,1,.32,1)`) 보존, §5-6(`--ctrl-press-dur: 120ms`, `--ticket-enter-dur: 180ms`) 일치, `@media (prefers-reduced-motion: reduce)`에서 누름·진입·이동 전부 `0ms` 및 `--dur-reduced: 120ms` 확인.
4. **자동 라이트 테마(`prefers-color-scheme: light`) 18키 일치**, **비프리미티브 raw `rgb()/rgba()` 0건**, **WCAG 필수 하한(본문 4.5:1, 상태 아이콘·조작 경계 3.0:1, `fg-on-accent`/`fg-on-id` 4.5:1) 및 `core.js`·`world3d.js` 신원색 실패 게이트**.

### 실행 결과

| 대상 | 실행 명령 | exit code | errors | 요약 지표 |
|---|---|---:|---:|---|
| **RED (직전 반려본 `job_41c91d524952`)** | `python -B -X utf8 _work/reports/2026-12-17/p1/t3/verify_tokens.py --json <old> --css <old>` | **`1`** | **`11`** | `verified_pairs=268`, `json_comp_refs=(semantic:49, primitive:3, literal:32)`, `css_comp_refs=(semantic:49, primitive:3, literal:32)` — R2-01(7건) + R2-02(4건) 전부 검출 확인 |
| **GREEN (수정본 현재 작업트리)** | `python -B -X utf8 _work/reports/2026-12-17/p1/t3/verify_tokens.py` | **`0`** | **`0`** | `checks=9`, `verified_pairs=292` (기존 268쌍 + 신규 semantic 간격 16쌍·모션 8쌍), `chain_pairs=52`, `json_comp_refs=(semantic:52, primitive:0, literal:32)`, `css_comp_refs=(semantic:52, primitive:0, literal:32)`, `wcag_pairs=110` |

### 수정 산출물 SHA-256

| 파일 | SHA-256 |
|---|---|
| `ai-office-mini/design-tokens.json` | `887bdab02194858ded28351cfa3e2bc1afdf78ffe804e78e2a7ee76decebebe2` |
| `ai-office-mini/tokens.css` | `3949113d37acbda7d951e2f3340d98e3579d68ecd16f2c54453495f3f932fe32` |
| `_work/reports/2026-12-17/p1/t3/verify_tokens.py` | `6c2d2e2081167f00c4eecc1718bad0830c76062120de66f946978a30b9e6f24d` |

---

## 3. 수정본 브라우저 실측 (R2-03 대응: 390/1440px 가로 넘침 및 계산값)

임시 `127.0.0.1` 에페메랄 포트(8765·8770 무접촉) + 헤드리스 Chrome(Playwright)으로 수정본 `ai-office-mini/tokens.css`가 적용된 셰프 화면(`chef.css` `@import url("tokens.css")`)을 직접 측정했다(`pageErrors: []`).

| 조건 | `innerWidth` | `scrollWidth` | 가로 넘침 | `--layout-grid-gap` / `pad` | `--tree-indent` | `--ctrl-press-dur` | `--ticket-enter-dur` | `--dur-100` / `160` | `--dur-reduced` | `--bg-canvas` |
|---|---:|---:|---:|---|---|---|---|---|---|---|
| `1440-dark-normal` | 1440 | 1440 | **0px** | `12px` / `12px` | `16px` | `120ms` | `180ms` | `100ms` / `160ms` | `120ms` | `#091619` |
| `1440-light-normal` | 1440 | 1440 | **0px** | `12px` / `12px` | `16px` | `120ms` | `180ms` | `100ms` / `160ms` | `120ms` | `#f5f2eb` |
| `390-dark-normal` | 390 | 390 | **0px** | `12px` / `12px` | `16px` | `120ms` | `180ms` | `100ms` / `160ms` | `120ms` | `#091619` |
| `390-light-normal` | 390 | 390 | **0px** | `12px` / `12px` | `16px` | `120ms` | `180ms` | `100ms` / `160ms` | `120ms` | `#f5f2eb` |
| `1440-dark-reduced` | 1440 | 1440 | **0px** | `12px` / `12px` | `16px` | **`0ms`** | **`0ms`** | **`0ms` / `0ms`** | **`120ms`** | `#091619` |

- `#ckBody` 실측 `columnGap: 12px`, `paddingLeft: 12px` 확인(이전 `var(--p-space-12)`에서 `var(--space-12)`로 경유 계층을 바로잡은 뒤에도 레이아웃 계산값 100% 동일).

---

## 4. 남은 미확인 항목 및 후속 인계

1. **독립 교차검수 (`r2` 재검수)**: 본 수정본의 최종 통과 판정은 독립 검수자(`r2`)가 직접 검증해야 한다.
2. **실제 iPhone(WKWebView) 실기기 렌더링**: 데스크톱 헤드리스 Chrome에서 390×844 가로 넘침 `0px`과 `prefers-reduced-motion`은 확인했으나, iOS 실기기 `env(safe-area-inset-*)` 및 실제 기기 폰트 렌더링은 실기기 QA에서 확인 필요.
3. **기존 화면 CSS 치환 범위**: 지시에 따라 `ai-office-mini/chef.css`·`v5.css`·`index.html`은 수정하지 않았다(`v5.css`·`index.html` 잔여 raw hex 및 `v5.js`/`ken.js` 구형 신원색 치환은 P2-S6/P2-S8/P3-S10 범위).
4. **직원 트리 연결선(`--tree-connector-color`) 참고**: 직전 `r2/report.md:68`이 언급한 장식선(`--border-subtle`) vs 필수 계층선(`--border-strong`) 구분은 P2-S8 트리 컴포넌트 구현 시 시각 계층 필수 여부에 따라 결정한다(이번 정본 토큰 값은 유지).
