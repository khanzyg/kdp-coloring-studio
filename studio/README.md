# 🧑‍💻 studio/ — 뭉치 + 4대장 작업실

뭉치와 PC 4대장(**코덱스 · 클로드 · 제미나이 · 그록**)이 기획·자료·카피·상품·자산을 주고받는 방이다.
도안·PDF를 찍는 곳은 저장소 루트(`books/` `scripts/`)이고, **여기는 "무엇을 왜 어떻게 팔지"를 다루는 곳**이다.

> 회장(용민 님)이 결정하고, 뭉치가 운영하고, 간부들이 여기서 읽고 여기에 쓴다.
> **이 저장소는 Public이다.** 개인정보·계정·토큰은 절대 넣지 않는다. ([AGENTS.md](AGENTS.md) §7)

## 30초

1. **지금 상태** → [STATUS.md](STATUS.md)
2. **할 일** → [board.md](board.md), [briefs/open/](briefs/open/)
3. **규칙** → [AGENTS.md](AGENTS.md) · **호출 방법** → [protocol.md](protocol.md)

## 방 구조

| | 무엇이 있나 |
| --- | --- |
| [STATUS.md](STATUS.md) | 오늘 기준 상태·열린 일·최근 결정 |
| [board.md](board.md) | P0~P2 우선순위 보드 |
| [roles.md](roles.md) | 누가 무엇을 잘하나, 겹칠 때 양보 |
| [protocol.md](protocol.md) | 브리지 `/run` 호출, 파일이 오가는 길, 장애 확인 순서 |
| [briefs/](briefs/) | 작업 지시서 — [템플릿](briefs/TEMPLATE.md) · `open/` · `done/` |
| [products/](products/) | 상품DB 49건+3선 ([catalog.md](products/catalog.md) · [catalog.csv](products/catalog.csv)) |
| [copy/](copy/) | [스레드 톤](copy/threads-tone.md) · [후킹 8종](copy/hooks.md) · [광고 카피 이력](copy/ad-copy-log.md) |
| [prompts/](prompts/) | [회의 안건 쓰는 법](prompts/council.md) · [이미지 엔진 규칙](prompts/image-gen.md) |
| [social/](social/) | [채널](social/channels.md) · [발행 캘린더](social/calendar.md) · [발행 기록](social/posted-log.md) |
| [assets/INDEX.md](assets/INDEX.md) | 저장소·미니앱·노션·도구 색인 |
| [agents/](agents/) | 간부별 작업 노트 |
| [decisions/](decisions/) | 결정 기록 |

## 지금 하고 있는 일 (2026-12-08)

- **실템로그(@siltem.log)** — 쿠팡 파트너스 큐레이션. 스레드 하루 3회(07:40·08:10·21:20) 자동 발행. 12/8 2건 발행 완료.
- **Warm Page Press (KDP)** — 1·2권 판매 중, 3권(Lv.1~3) 도안 작업. 광고 v2/v3 확정.
- **인스타 허브** — 프로필 링크용 상품 모음(GitHub Pages) 배포 중.

## PC에서 어떻게 붙나

**추가 설정 없음.** PC 오피스(`start_office.bat`)는 이 저장소를 켤 때마다 `git pull --ff-only`로 이미 당긴다.
프로젝트 id는 `kdp-coloring-studio` 하나이고, 브리지는 매 회의에 루트 `AGENTS.md` + 최근 커밋 + git status를 붙인다.
→ 뭉치가 여기 커밋하면 다음 기동 때 간부들이 읽는다. 급하면 뭉치가 `/run` 안건에 내용을 직접 넣는다.
