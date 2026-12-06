---
date: 2026-12-06
agent: mungchi
topic: "아마존 KDP 광고·마케팅·매출 극대화 4대장 회의 — 무과금 유기 채널·아마존 내부 전환·Amazon Ads·야간 자동화 파이프라인"
status: council-minutes
method: "PC 오피스 브리지 POST /run (agents: codex·claude·gemini·grok, project kdp-coloring-studio, timeout 900s)"
job_id: job_80551a690a76
started_kst: 2026-12-06T08:46:16+09:00
finished_kst: 2026-12-06T08:52:46+09:00
elapsed_s: 390.5
success: 4/4
attendees: [codex, claude, gemini, grok]
decides_pending: "회장 선택 — ① SNS 2채널 개설·매일 10분 게시 ② 광고 시험 $70 승인 시점 ③ 저자용 책 1부 주문(실물 촬영)"
sources:
  - "PC 오피스 브리지 GET /jobs/job_80551a690a76 (4대장 원문)"
  - docs/04-decisions/2026-12-04-kdp-v1-v2-publish-ledger.md (정가·로열티 $3.15·£2.64·인쇄비 $2.84)
  - docs/02-market-research/2026-12-05-mungchi-kdp-blue-ocean-market-research.md (`bold and easy` 60,000+ 포화·Tiny Gardens BSR #3,439)
  - "KDP 인쇄비·인세: kdp.amazon.com/en_US/help/topic/G201834340 · G201834330 [확인]"
  - "Amazon Ads 저자 가이드·KDP 광고 도움말: advertising.amazon.com/library/guides/authors-guide-to-sponsored-products · kdp.amazon.com/en_US/help/topic/G201499010 [확인]"
  - "A+ Content 모듈·규격: kdp.amazon.com/en_US/help/topic/GCKLH8V7ULLD5EXY · G4WB7VPPEAREHAAD [확인]"
  - "TikTok 프로필 링크 조건(1,000 팔로워 또는 Verified Business Account): TikTok Help 'Link a website or social media account' [확인]"
  - "Pinterest 핀 목적지 아마존 링크·제휴 표기: create.pinterest.com/blog/affiliate-marketing-link-basics/ · policy.pinterest.com/en/commercial-and-branded-content-guidelines [확인]"
---

# 4대장 회의 — Warm Page Press 아마존 KDP 광고·마케팅 (2026-12-06 08:46~08:52 KST)

회장 지시: **"광고는 니가 밤새 할꼬냐" → "사대장 회의 해"**.

- 방식: PC(용민 님 PC) 오피스 브리지 `POST /run`, 4대장 **무과금 구독 CLI** 병렬. 4/4 응답, 390.5초. 최상위 모델 고정(`gpt-6.2-astra`·`claude-fable-5-2`·`gemini-4-neon`·`grok-4.7`).
- 안건에 붙인 자료: 현재 상태(1·2권 In review, $9.99, 인쇄비 $2.84, 순로열티 $3.15, 시범 3권), 냉정한 제약 4개(SNS 미로그인·본문 수정 불가·광고는 승인 후·리뷰 조작 금지), 여섯 문항, 1,200단어·숫자·`확인 필요` 표기 규칙.
- 회의록 원문은 §2~§5에 **가공 없이** 싣고, 종합·판정은 §1·§6~§8(뭉치 정리)이다.

## 1. 한눈에 — 네 명의 답

| 항목 | 코덱스 | 클로드 | 제미나이 | 그록 |
| --- | --- | --- | --- | --- |
| 유기 Top 2 | **핀터레스트 · 릴스** | **핀터레스트 · 틱톡**(7일 미국 노출 없으면 릴스로 교체) | **핀터레스트 · 틱톡** | **핀터레스트 · 틱톡** |
| 핀터레스트 하루 | 1핀 | 5핀 | 3~5핀 | 5~6핀 |
| 광고 켜는 시점 | Live D+8 · 리뷰 3 · 자연판매 10부 | Live D+14 · 리뷰 5(평점 4.0+) | Live D+7 · 리뷰 3 · A+ 적용 완료 | Live D+14 · 리뷰 8 · 직전 7일 10부 |
| 캠페인 구조 | Manual 정확 15개만 | Auto $3 + Manual $2 | Auto $2 + Manual $3 | Manual 1개(8개 활성) |
| 예산 | 일 $5 · 14일 $70 | 일 $5 · 14일 $70 | 일 $5 · 14일 $70 | 일 $5 · 14일 $70 |
| 시작 입찰 | $0.15 | $0.22~0.25 | $0.18~0.22 | $0.16 |
| 손익분기 ACOS | 31.53% | 31.5% | 31.5% | 31.5% |
| 가격 | $9.99 유지 | $9.99 유지 | $9.99 유지 | $9.99 유지 |
| UK 광고 | 보류 | 끔 | 끔 | 끔 |
| 야간 파이프라인 | 22/00/06 3교대 | 22/00/06 3교대 | 22/00/06 3교대 | 22/00/06 3교대 |
| 가장 자신 없는 것 | 2순위가 릴스라는 판단 | 플랫폼 규칙 수치 전부 | 틱톡 무과금 초기 전환 | 전환율 10/8/5% 가정 |

**만장일치 4건**: ① **핀터레스트 1순위**(핀마다 아마존 직링크·팔로워 조건 없음) ② **자동 업로드 전제 반려**(SNS 게시는 회장 폰 10~30분) ③ **$9.99 유지** ④ **지금은 광고를 켜지 않는다**(리뷰 먼저·회장 승인 후).
**만장일치 계산**: 손익분기 ACOS **31.5%**($3.15÷$9.99), CPC 상한 **$0.32 / $0.25 / $0.16**(전환율 10 / 8 / 5%).

## 2. 코덱스 (Codex) — 87.4초 · 6,081자 (원문)

① **미국 구매 전환 시험은 핀터레스트 1순위, 인스타그램 릴스 2순위**로 한다. 채널별 실구매율은 확인 필요.  
② **미국 광고는 1권 Live D+8 이후, 자연판매 10부·자발적 리뷰 3개를 모두 넘기거나 달성하면 회장 승인 후 뭉치가 켠다.** 수치는 시험 기준이다.  
③ **먼저 만들 것은 아침 게시 큐다.** 뭉치가 검수한 소재·영문 카피·목적지 URL을 묶으면 회장은 폰에서 5분 안에 게시한다.

### ① 무과금 채널 Top 2

아래 시간·빈도·생산량은 **추정 시험값**이다. 12월 미국 동부시간 기준이며 최적 시간은 2주 뒤 계정 실적으로 정한다.

| 항목 | 핀터레스트 | 인스타그램 릴스 |
|---|---|---|
| 선정 이유 | 도안·배색을 찾는 사람에게 완성 예시와 해당 책 구매 경로를 한 핀에 제시 | 같은 도안의 채색 과정을 보여주고 프로필에서 책으로 연결 |
| 소재 | 1000×1500 PNG. 위에 완성 꽃, 아래에 선화와 색연필 3색. 무음, 첫 화면에 훅 | 1080×1920 MP4, 15초. 정면 근접 구도. 완성본 1초, 선화, 꽃잎·잎 채색, 표지 순서. 원음이 있으면 연필 소리, 무음본도 출력 |
| 첫 1.5초 훅 3개 | “Which pink would you pick?” / “Save this three-pencil palette.” / “One bloom, two color palettes.” | “Watch the last petal.” / “Can three pencils finish this flower?” / “Would you leave the leaves blue?” |
| 게시 | 매일 1핀, 20:00 ET = 다음 날 10:00 KST | 주 3회, 20:00 ET = 다음 날 10:00 KST |
| 카피·링크 | 검색어가 든 제목 → 색 이름 → 책명. 태그 0~2개. 핀별 목적지에 해당 권 미국 상품 URL | 질문 → 사용한 색 → `Find One Bloom at a Time in our bio.` → `#AdultColoring #ColoredPencils`. 프로필 첫 링크에 해당 권 배치 |
| 회장 개설 10분씩 | 가입 3분, 브랜드명·심볼 2분, 영문 소개·꽃 배색 보드 3분, 목적지 입력란 확인 2분 | 가입 3분, 동일 이름·심볼 2분, 영문 소개 2분, 프로필 링크·공개 상태 확인 3분 |

**링크 조건**은 안건에 핀별 URL·인스타 프로필 링크가 명시됐다. 두 채널의 팔로워 하한과 틱톡의 통상 안내치인 1,000명·등록 비즈니스 계정 예외의 미국 적용 여부는 **확인 필요**. Live 후 회장 폰에서 해당 판본까지 눌러본다.

뭉치는 승인된 1권 꽃 도안 한 장으로 **하루 핀 1개와 릴스 최대 1편**을 만든다. 자막 64px, 중앙 상단, 좌우 100px 여백. 디지털 채색이면 `Digital coloring demo`로 표시한다.

- 틱톡은 신규 계정의 구매 링크 자격이 불확실하다.
- 유튜브 쇼츠는 현 자료에서 클릭 가능한 구매 경로가 확인되지 않았다.
- 스레드는 배색 자료를 검색·저장하려는 수요의 근거가 없다.
- X는 미국 구매자 도달 근거가 없다.
- 페이스북 그룹은 그룹별 홍보 허용 여부를 확인하는 데 회장 시간이 든다.

### ② 아마존 내부 전환

| 순서 | 담당·소요 추정 | 완료 조건 |
|---|---|---|
| 1. D+0 상품 확인 | 뭉치 10분, 회장 3분 | 권별 미국 상품에서 표지·판본·$9.99·구매 가능 여부 확인. 제출 ID로 URL을 조립하지 않는다. |
| 2. D+0 무료 Author Central | 뭉치 초안 5분, 회장 10분 | 실제 저자명으로 책 연결, 소개·프로필 이미지 입력. Follow는 후속 신간 재접점이다. 알림 도달률·매출 효과는 확인 필요. |
| 3. D+1 A+ | 뭉치 30분, 회장 10분 | 페이퍼백용 A+ 초안을 준비한다. 제공 자료만으로 해당 판본 사용 자격을 확정할 수 없어 미국 A+ 관리자에서 ASIN 선택·규격 확인 후 제출한다. |
| 4. D+2 검색 항목 | 뭉치 20분, 회장 10분 | 기존 7칸·경쟁작을 대조하고 승인한 변경만 제출한다. |
| 5. D+3 반영 확인 | 뭉치 10분, 회장 5분 | 심사 중·공개를 구분하고 모바일 상품 화면을 확인한다. |

**A+ 모듈 3개.** 아래 px는 제작 초안이다. 권별 최종 내지에 실제 수록된 것만 쓴다.

1. 헤더 970×600px, 1권 선화 확대 — “Color one bloom at a time.”
2. 이미지 3장 각 300×300px, 색 시험면·배색·완성 예시 — “Try your colors before the first petal.”
3. 헤더 970×600px, 시범권 `Scene Walk` — “Follow the scene, one detail at a time.” 미니 아트프린트 수록 권은 실제 지면과 “A little print to color and keep.” 사용. 시범권 특징을 1·2권에 붙이지 않는다.

**1권 키워드 7칸 교체 후보** — `botanical line art` / `single sided floral designs` / `colored pencil pastime` / `quiet evening activity` / `beginner petal shading` / `nature inspired hobby` / `screen free creative break`. 기존 제목·7칸과 중복되는 표현은 교체 전 제거한다. 2권 소재 적합성은 확인 필요.

**카테고리 후보 3개**는 현행 Flowers & Landscapes, Coloring Books for Grown-Ups › General, Crafts & Hobbies › General이다. 12월 5일 `bold and easy` 60,000+건과 `Tiny Gardens` BSR #3,439만으로 이동을 결정할 수 없다. 후보별 유사 페이퍼백 5권의 리뷰 수·BSR 중앙값과 실제 선택 경로를 확인할 때까지 유지한다.

**리뷰 문구**는 다음 승인 개정본 말미에 넣는다.

> Thank you for coloring with us.  
> If you’d like, please share an honest review on Amazon.  
> We’d love to hear about your experience.

ARC·선물본은 리뷰 의무 없이 제공하고, 게시 시 무료 제공 사실을 밝히도록 안내한다. 금지 3개는 지인에게 요청하기, 보상·환급 약속하기, 별점·긍정 평가 요구하기다.

**가격은 $9.99 유지.** 안건 기준 권당 $3.15다. $9.98에서 50%가 적용된다는 가정이면 `$9.98×0.50−$2.84=$2.15`다. 같은 이익에 약 47% 더 팔아야 한다. 하위 요율은 확인 필요. 시범 3권은 출간 후 시리즈 페이지 자격부터 확인한다. 실물 합본은 별도 인쇄비·가격 승인 때 판단한다.

### ③ Amazon Ads

**손익분기 ACOS는 31.53%**다. 광고비/귀속매출은 `$3.15÷$9.99`, 광고비/귀속로열티는 100%다. 전환율 10%·8%·5%의 손익분기 CPC는 각각 **$0.315·$0.252·$0.1575**다. 초기에 반드시 적자인 것은 아니다. 예를 들어 CPC $0.20·전환율 5%면 주문당 광고비 $4로 **권당 $0.85 적자**다.

1. **미국 1권만** 수동 Sponsored Products 1캠페인·1그룹·정확 일치 15개. 시작 입찰 $0.15, 하향 전용, 게재위치 가산 0%. 자동 캠페인은 보류한다. 일 $5×14일=$70 선택, $10안은 $140. 승인 총액 $70을 지킬 중지 수단 확인 후 집행한다. UK는 현지 순로열티·전환율 확인까지 보류한다.
2. **키워드 15개** — `adult flower coloring book`, `beginner floral coloring book`, `simple flower coloring pages`, `single sided flower coloring book`, `botanical coloring for adults`, `easy petal coloring book`, `floral pencil coloring book`, `garden flower coloring book`, `adult botanical coloring pages`, `easy floral line art`, `flower coloring for beginners`, `relaxing floral coloring book`, `single bloom coloring book`, `nature coloring for beginners`, `flower coloring gift for adults`.
3. **제외 구문 10개** — `free pdf`, `printable download`, `digital download`, `coloring app`, `kindle edition`, `toddler`, `preschool`, `sticker book`, `paint by number`, `watercolor tutorial`.

| 광고 시작 후 | 판정 기준 제안 |
|---|---|
| 7일 | 노출 0·지출 $0이면 자격·타기팅 확인. 15클릭 또는 $3.15 지출에 주문 0이면 해당 키워드 일시정지 후 귀속 주문 재확인. |
| 14일 | 귀속 대기분 제외 후 ACOS >50% 중지, 31.53~50% 입찰 20% 인하, ≤31.53% 유지. 주문 1건만으로 증액하지 않는다. |

### ④ 실행 로드맵

| 단계 | 할 일 | 담당·분/일 추정 | 계정·도구 |
|---|---|---|---|
| 지금·심사 중 | 계정 개설, 소재·광고 초안 | 뭉치 45 / 회장 20 | PC 브리지 CLI·폰 |
| Live D+0 | 상품·프로필 연결, 첫 핀 | 뭉치 20 / 회장 18 | 미국 Amazon·Author Central·폰 |
| D+1~7 | A+·키워드 순차 검토, 큐 게시 | 뭉치 40 / 회장 5~15 | KDP·SNS |
| D+8~14 | 판매·리뷰·예산 조건 확인, 승인 시 광고 개시 | 뭉치 25 / 회장 5~15 | KDP Reports·Amazon Ads |

### ⑤ 뭉치 야간 파이프라인

| KST | 산출물과 통과 조건 |
|---|---|
| 22:00 | 권별 심사·판매 상태, 접근 가능한 보고서 시각 기록. 로그인 만료는 `확인 필요`. |
| 00:00 | 승인 도안으로 핀·릴스·카피 제작. 기존 구독·로컬 도구만 사용. |
| 06:00 | 폰용 묶음 검수. 상품 URL·권명이 맞고 파일이 열리면 게시 큐로 이동. 심사 중이면 보관. |

경로는 `output/marketing/YYYY-MM-DD/`, 파일명은 `YYYYMMDD-book01-pin-01-v1.png` 방식이다. 같은 날짜·권·채널·번호는 재실행해도 중복 등록하지 않는다.

**아침 5분 리포트** ① 권별 상태 ② 오늘 올릴 파일 ③ 복사할 카피·URL ④ 전일 클릭·판매 ⑤ 회장 결정 한 건. **주간 지표**는 채널별 외부 클릭, 미국 권별 판매·순로열티, 동일 시각 BSR, 광고비·귀속주문·ACOS다. 채널별 구매 귀속은 확인 필요.

**자동화 불가**는 SNS 로그인·폰 게시, 인증 해결, 회장 예산 승인, KDP 등록·가격 변경이다. 야간 루틴은 설계안이며 예약 실행은 미검증이다.

### ⑥ 간부별 쟁점

1. **코덱스** — 핀터레스트 우선, 조건부 소액 광고, $9.99 유지. 실제 세부 모델·추론 강도는 확인 필요. 직원 배정 없음.
2. **클로드** — 릴스 우선 여부에 대한 실제 회신 확인 필요.
3. **제미나이** — 조기 자동광고 시험 여부에 대한 실제 회신 확인 필요.
4. **그록** — 가격 인하에 필요한 판매 증가율을 달성할 수 있는지 실제 회신 확인 필요.

**위험 3개** — ① 다른 권의 내지를 광고하는 오류 ② 보고 지연으로 광고를 성급하게 중지할 위험 ③ SNS 클릭과 같은 날 판매를 같은 구매로 오인할 위험.

**내가 이 안에서 가장 자신 없는 부분 1개** — 미국 실구매 전환 2위가 인스타그램이라는 판단이다. 현재 자료에는 채널별 구매 실측이 없다.

## 3. 클로드 (Claude) — 131.3초 · 6,732자 (원문)

① **Top 2 채널**: Pinterest(1순위)·TikTok(2순위 — 7일 안에 미국 노출이 안 잡히면 Instagram Reels로 교체)
② **광고 켜는 시점**: 리뷰 5개 이상(평균 4.0+)이면서 Live D+14 이후, 둘 다 충족하고 회장이 승인했을 때
③ **가장 큰 실행**: 오늘 밤부터 핀 10장·세로 영상 3편을 매일 큐에 쌓고, Live 당일 회장이 저자용 책을 주문한다(실물 촬영 소재 확보)

플랫폼 규칙·시세는 참고 자료에 없어 제 기억 기준이며, 해당 항목에 `확인 필요`·`추정`을 붙였습니다.

## ① 무과금 채널

| 채널 | 판정 | 이유 |
|---|---|---|
| Pinterest | 채택 | 핀마다 아마존 URL을 직접 걸고, 정지 이미지로 충분하며 검색형이라 수명이 길다 |
| TikTok | 채택 | 팔로워 0에서도 도달이 나온다. 단 한국 계정 지역 배포는 `확인 필요` |
| Reels | 예비 | 같은 mp4 재사용, 바이오 링크 즉시 가능. 신규 계정 도달은 약함(`추정`) |
| Shorts | 버림 | 설명·댓글 링크가 클릭되지 않는다(`확인 필요`) |
| Threads·X | 버림 | 글 중심이라 구매 의도가 낮다 |
| Facebook 그룹 | 버림 | 홍보 금지 규칙이 많고 수작업 시간이 크다 |

| 항목 | Pinterest | TikTok |
|---|---|---|
| 포맷 | 1000×1500 정지 핀 + 6~10초 영상 핀, 제목 오버레이 | 1080×1920, 9~12초 루프, 자막 7단어 이내, 소리는 앱에서 회장이 선택 |
| 훅 | "40 easy flowers. One calm evening." / "Thick lines, big petals, no tiny details." / "The coloring book for nights you can't focus." | "POV: a coloring page you can actually finish tonight." / "Stop buying coloring books with tiny details." / "One flower. Ten minutes. Brain off." |
| 빈도·시간 | 하루 5핀, 동부 20~23시 = KST 10~13시(`추정`). 예약 기능으로 주 1회 몰아 올리기(`확인 필요`) | 하루 1편, 동부 19~21시 = KST 09~11시(`추정`) |
| 캡션 | 키워드 문장 2줄 + 보드 3개(Easy Flower Coloring / Cozy Coloring / Gifts for Mom) | 한 줄 + 해시태그 4개(#coloringbook #adultcoloring #cozyhobby #coloringtok) |
| 링크 | 핀별 아마존 상품 URL, 팔로워 조건 없음. 단축 URL 금지(`확인 필요`) | 개인 계정 바이오 링크는 팔로워 1,000명부터, 비즈니스 계정은 즉시(`확인 필요`). 그 전엔 프로필에 책 제목 표기 |
| 10분 세팅 | 비즈니스 계정, 이름 "Warm Page Press \| Easy Coloring Books", 로고, 보드 3개, 국가 US | 계정명 @warmpagepress, 로고, 바이오 "Easy, cozy coloring books. Search 'One Bloom at a Time' on Amazon." |

**야간 소재 규격**
- 영상: mp4, H.264, 30fps, 무음 마스터. 자막은 64px 이상, 상단 250px·하단 450px는 비운다.
- 내용: 도안 선화를 디지털로 채우는 영상(큰 면 → 꽃잎 → 중심 순). 실물 색칠이 아니므로 "digital preview"로 표기한다.
- 생산량: 하룻밤 영상 3편 + 핀 10장(`추정`).
- 실물 영상은 저자용 책이 도착한 뒤 회장이 30초만 촬영한다.

## ② 아마존 내부 전환(0원)

| 순서 | 할 일 | 분 | 담당 |
|---|---|---|---|
| D+0 | 상세페이지 캡처·오탈자·Look Inside 확인 | 10 | 뭉치 |
| D+0 | 저자용 책 주문 | 5 | 회장 |
| D+0 | Author Central 가입, 두 권 연결, 소개·사진 등록 | 15 | 회장(문안은 뭉치) |
| D+1 | 시리즈 페이지에 1·2권 묶기 | 5 | 회장 |
| D+1 | A+ 5모듈 제출 | 10 | 회장(이미지는 뭉치) |
| D+2 | 키워드 교체 | 5 | 회장 |
| D+3 | 카테고리 순위·BSR 기준선 기록 | 0 | 뭉치 |

- **Follow 버튼**: 신간이 나오면 아마존이 팔로워에게 알림을 보낸다. 시범 3권 출간 때 효과가 난다(발송 보장 여부 `확인 필요`). 저자명 표기는 `확인 필요`.
- **A+ Content**: KDP 종이책에서 가능하다(KDP Marketing 메뉴). 아래 px는 모두 `확인 필요`.
  1. 헤더 970×600 — "One calm page at a time."
  2. 3이미지 300×300 — "Single-sided. Thick lines. Big shapes."
  3. 오버레이 970×300 — "Test your colors first on the swatch page."
  4. 4이미지 220×220 — "40 designs, from first bloom to full bouquet."
  5. 비교표 150×300 — 1권 대 2권
- **주의**: `Scene Walk`·미니 아트프린트가 1·2권 내지에 실제로 있는지 `확인 필요`. 없으면 넣지 않는다(허위 표시로 반려).
- **키워드 교체안(1권)**: 현재 7칸 전체를 못 봐서 중복 대조는 `확인 필요`. 2권 주제어도 `확인 필요`.
  1. `simple flower designs for seniors beginners`
  2. `thick lines single sided pages`
  3. `cozy relaxing stress relief gift for women`
  4. `birthday mothers day gift mom grandma`
  5. `colored pencil marker swatch test page`
  6. `botanical floral garden spring easy`
  7. `mindful calm anxiety relief activity`
- **카테고리**: Flowers & Landscapes는 유지한다. 나머지 둘의 교체 근거(리뷰 수·BSR)는 자료에 없어 `확인 필요`. 뭉치가 후보별 1위·20위 BSR을 잰 뒤 정한다.
- **리뷰 요청 문구**(재업로드하면 재심사. 시범 3권은 처음부터 삽입):
  > Thank you for coloring with us.
  > If this book gave you a calm moment, an honest Amazon review helps other colorists find it.
  > We read every one, kind or critical.
- **증정**: 리뷰를 조건으로 걸지 않는다.
- **절대 금지**: 대가 제공 리뷰 / 가족·지인·본인 계정 리뷰 / 리뷰 교환이나 "별 5개만" 유도.
- **가격**: $9.99 유지. 번들은 KDP 종이책에서 안 되므로 시리즈 페이지로 대신한다.

| 가격 | 로열티율 | 권당 로열티 |
|---|---|---|
| $9.99 | 60% | $3.15 |
| $8.99 | 50%(`확인 필요`) | $1.66 |
| $10.99 | 60% | $3.75 |

  $8.99로 내리면 1.9배를 팔아야 본전이다. 인상은 리뷰 20개 이후에 검토한다.

## ③ Amazon Ads

- **시점**: 리뷰 0개일 때 전환율은 5% 미만(`추정`)이라 CPC 상한이 $0.16이다. 시세($0.3~0.7, `추정`)보다 낮아서 그 전에 켜면 적자다.
- **손익분기 ACOS**: 매출 대비 31.5%($3.15 ÷ $9.99), 로열티 대비 100%. 운영 목표는 20%(판매당 광고비 $2.00).

| 전환율 | CPC 상한(본전) | 목표 CPC |
|---|---|---|
| 10% | $0.32 | $0.20 |
| 8% | $0.25 | $0.16 |
| 5% | $0.16 | $0.10 |

- **예산**: 일 $5, 2주 상한 $70, 1권만.
- **구조**: 캠페인 2개. Auto 1개(일 $3, 입찰 $0.25, 하향 전용). Manual 1개(일 $2, 광고그룹 1개, 구문 일치 15개, 입찰 $0.22).
- **키워드 15개**: flower coloring book for adults / easy flower coloring book / large print coloring book for adults / simple coloring book for seniors / bold and easy coloring book(입찰 $0.15) / coloring book for women relaxation / floral coloring book / botanical coloring book / single sided coloring book adults / cozy coloring book for adults / stress relief coloring book women / beginner coloring book adults / garden coloring book for adults / relaxing flower coloring book / coloring book gift for mom
- **네거티브 10개**: kids, toddlers, children, free, printable, pdf, kindle, mandala, swear, markers

| 시점 | 조건 | 조치 |
|---|---|---|
| 7일 | 노출 1,000 미만 | 입찰 +$0.05(상한 $0.32) |
| 7일 | 노출 2,000 이상인데 CTR 0.2% 미만 | 키워드 중지, 표지·제목 점검 |
| 수시 | 클릭 15회에 주문 0 | 해당 키워드 중지 |
| 14일 | ACOS 50% 초과 | 중지 |
| 14일 | ACOS 31.5~50% | 입찰 −20% |
| 14일 | ACOS 31.5% 미만 | 예산 +$2 |
| 14일 | 지출 $20 이상인데 주문 0 | 전체 중지 |

- **UK**: 켜지 않는다. £7.99의 인쇄비와 로열티가 `확인 필요`.

## ④ 로드맵(회장 하루 30분 이내)

| 구간 | 할 일 | 담당 | 분 | 도구 |
|---|---|---|---|---|
| 지금 | Pinterest·TikTok 계정 개설 | 회장 | 20 | 폰 |
| 지금 | 핀·영상 큐, A+ 이미지, Author Central 문안 | 뭉치 | 0 | PC |
| D+0 | ②의 D+0 항목 + 첫 핀 5개·영상 1편 | 회장 | 30 | KDP·폰 |
| D+1~7 | 매일 핀 5개 + 영상 1편, A+·시리즈·키워드 | 회장 | 15~25 | 폰 |
| D+8~14 | 게시 지속, 실물 촬영(도착 시), 광고 승인 판단 | 회장 | 15 | 폰 |

## ⑤ 뭉치 야간 파이프라인

| 시각 | 작업 | 쌓는 곳 |
|---|---|---|
| 22:00 | KDP 상태·판매·BSR·리뷰 수 기록, 경쟁작 5종 조사 | `docs/02-market-research/YYYY-MM-DD-mungchi-kdp-daily.md` |
| 00:00 | 영상 3편·핀 10장 렌더 + 규격 검사 | `output/marketing/YYYY-MM-DD/` (커밋 안 함) |
| 06:00 | 캡션·해시태그·URL 큐와 아침 리포트 | `docs/03-plans/YYYY-MM-DD-mungchi-marketing-queue.md` |

- **파일명**: `YYYYMMDD_<pin|tt>_<b01|b02>_NN_<훅슬러그>.<png|mp4>`
- **아침 리포트 5줄**: ① 심사·판매·BSR ② 오늘 올릴 것(파일명·캡션) ③ 어제 조회·저장 상위 1개 ④ 회장 결정 1건 ⑤ 이상 징후
- **주간 지표**: 판매 부수·로열티, BSR, 리뷰 수·평점, 핀 저장·아웃바운드 클릭, ACOS(광고 시작 후)
- **자동화 불가**: SNS 업로드·댓글 응대, KDP·A+·Author Central 제출, 광고 켜기와 결제, 실물 촬영
- **배정**: 렌더 직원 1명, 조사 직원 1명으로 나누고, 채택 검수는 지휘자가 한다.

## ⑥ 갈릴 지점

- **TikTok 대 Reels**: 저는 TikTok을 7일 시험한 뒤 판정하자는 쪽.
- **광고 시점**: D+3부터 Auto $3로 검색어 수집(2주 $42)도 일리가 있다. 저는 리뷰 5개를 기다리는 쪽.
- **가격**: 인하에 반대(계산상 손해).
- **디지털 채색 영상**: 저는 표기하고 쓰는 쪽. 실물만 쓰자는 반론이 예상된다.
- **`bold and easy`**: 저는 백엔드 키워드에서 빼고 광고에서만 저가 시험하는 쪽.

## 위험 3개

1. 리뷰 0개가 길어지면 유기 유입도 전환되지 않는다. 합법 경로만으로는 속도가 느리다.
2. 한국에서 만든 TikTok 계정이 미국에 배포되지 않으면 2순위 채널이 통째로 무효다.
3. 디지털 채색 영상과 실물 책의 차이, A+에 없는 기능 표기는 반품·저평점·반려로 이어진다.

## 가장 자신 없는 부분 1개

플랫폼 규칙 수치 전부입니다(TikTok 링크 조건, A+ px, $9.99 미만 50%, CPC 시세). 이번에 외부 확인 없이 기억으로 썼으므로, 실행 전에 조사 직원이 공식 문서로 대조해야 합니다.

## 4. 제미나이 (Gemini) — 90.5초 · 7,619자 (원문)

① Top 2 채널: **Pinterest + TikTok** (미국 성인 여성 구매 전환·0원 도달 최적화)
② 광고 켜는 시점: **Live D+7 이후 · 리뷰 3개 이상 · A+ Content 적용 완료 시** (회장 승인 후 집행)
③ 가장 큰 실행 1개: **In review 중인 오늘부터 A+ 4모듈 이미지 + Pinterest/TikTok 14일치 소재 큐를 야간 자동 생산해 Live D+0 일괄 배포**

---

### ① 무과금 유기 트래픽 Top 2

**선정: Pinterest(1순위·검색 구매) + TikTok(2순위·바이럴 충동구매)**
- **제외 5개**: Instagram Reels(신규 계정 유기 도달 낮음·추후 틱톡 재활용), YouTube Shorts(쇼츠 외부 링크 비활성화), Threads(텍스트 중심·도안 소구 약함), X(미국 성인 여성 힐링 타겟 비중 낮음), Facebook 그룹(자가홍보 밴 위험·큐 자동화 부적합).

| 항목 | Pinterest | TikTok |
| --- | --- | --- |
| 포맷 | 정적 핀 1000×1500 PNG(2:3) + 비디오 핀 9~15초·상단 20% 훅 자막·무음 호환 | 세로 1080×1920 mp4·9~13초·도안 채색 타임랩스·자막 중앙 안전영역·**무음본 필수**(앱 트렌드 음원 덧입힘) |
| 1.5초 훅 3개 | 1) "One page. 15 calm minutes." 2) "No bleed-through. Single-sided botanicals." 3) "Too tired for tiny details? Try this." | 1) "POV: your phone is off and it’s just one bloom." 2) "Stop buying coloring books with thin paper." 3) "I made a 15-minute anxiety reset book." |
| 빈도·시간(EST→KST) | 일 3~5핀 / EST 20~22시(**KST 익일 10~12시**) | 일 1~2편 / EST 18~21시(**KST 익일 08~11시**) |
| 캡션·태그 | 영문 검색형 1~2문장 + 보드 키워드(태그 0~3개) | 1줄 감정 문장 + `#colortok #adultcoloring #cozycoloring #coloringbook #stressrelief` |
| 링크 규칙 | **팔로워 0명부터 핀별 아마존 직링크 가능** | 개인 계정 **팔로워 1,000명**부터 바이오 링크(비즈니스 계정 사업자 인증 시 0명 가능 여부는 `확인 필요`). 미달 시 바이오·댓글에 `"Search 'One Bloom at a Time' on Amazon"` 안내 |

- **계정 세팅 10분 체크리스트(회장)**: ①이메일 1개로 두 채널 Business 계정 생성 ②핸들 `@warmpagepress` 통일 ③프로필에 D안 심볼 로고 ④바이오에 "Calm single-sided coloring books · Available on Amazon" ⑤핀터레스트 보드 4개 생성(Botanical Coloring, Cozy Stress Relief, Coloring Gift Ideas, Warm Page Press).
- **뭉치 야간 소재 규격**: 1080×1920 mp4(30fps, H.264) + 1000×1500 PNG. 40장 중 선이 굵고 시선 집중되는 꽃·소품 도안을 골라 파이썬+FFmpeg로 `빈 선화→부분 채색 4단계→완성 비교` 타임랩스 생성. 자막 56~68pt 굵은 산세리프, 상·하단 250px 회피. **무음본(틱톡용)+무료 BGM본(핀터레스트용)** 동시 출력. 현실 일 생산량: **정적 핀 5장 + 숏폼 2편**(`추정`).

---

### ② 아마존 내부 전환율 (0원)

**Live D+0~D+3 실행 순서**
1. **Author Central 세팅(D+0, 회장 15분 / 초안 뭉치)**: `Warm Page Press` 등록·로고·브랜드 소개·1·2권 도서 클레임. **Follow 버튼** 확보 시 시범 3권 출간 때마다 아마존이 팔로워에게 무료 신간 이메일 자동 발송.
2. **A+ Content 등록(D+0~D+1, 이미지 뭉치 / 업로드 회장 20분)**: **KDP 페이퍼백 무료 사용 가능 확정**. 4모듈 구성(세부 규격 UI 최종 `확인 필요`):
   - 모듈1(`Standard Image Header With Text`, 970×600px): 표지+내지 펼침 목업 — *"40 Calm, Single-Sided Botanical Pages Designed for Unhurried Evenings."*
   - 모듈2(`Standard Four Image & Text`, 220×220px×4): ①`Scene Walk`(시선 동선) ②색 시험면(Color Test Page) ③미니 아트프린트 ④단면 인쇄 — 각 1줄 영문 강점.
   - 모듈3(`Standard Image & Dark Text Overlay`, 970×300px): 내면 도안 3종 실물 크롭 — *"Crisp Black Lines on 8.5×11" Pages—No Cramped Details, No Bleed-Through."*
   - 모듈4(`Standard Comparison Chart`, 150×300px): 1·2권 + 시범 3권 비교표(출간 전 1·2권 비교 우선).
3. **백엔드 키워드 7칸 교체안(D+2, 회장 10분, 각 50바이트 이내·제목/포화어 `bold and easy` 제거)**:
   1) `botanical floral coloring book adults women`
   2) `stress relief mindfulness anxiety relaxation gift`
   3) `simple easy large print flower line art`
   4) `single sided pages markers colored pencils`
   5) `cozy aesthetic self care quiet evening hobby`
   6) `mothers day birthday gift for mom grandma`
   7) `garden blooms wish nature therapy calm`
4. **카테고리 3개 재선택안(D+2, 회장 5분)**: 포화된 `General` 대신 `Crafts, Hobbies & Home › Crafts & Hobbies › Papercrafts` / `Arts & Photography › Drawing › Coloring Books for Grown-Ups › Flowers & Landscapes` / `Self-Help › Stress Management` 계열 검토(1위 BSR·리뷰 수 Live 시점 실측 `확인 필요`).
5. **합법 리뷰 확보**:
   - 원고 말미 영문 3줄(개정판·시범 3권 적용): *"Thank you for spending a quiet moment with Warm Page Press. If these pages brought you a little calm, an honest Amazon review helps other readers discover our work. We read every note and truly appreciate your support."*
   - ARC·선물 증정: 외부 독자에게 무상 PDF 제공 시 "정직한 의견(honest review)"만 요청, 조건부 금지.
   - **절대 금지 3개**: ①금전·기프트카드·무료책 대가 리뷰 ②가족·지인·동일 IP/주소 리뷰 ③"별 5개·긍정 리뷰" 유도.
6. **가격·번들 계산**:
   - **$9.99 유지 최적**: 60% 구간 경계($9.99)에서 로열티 `$3.15`. 1센트 내려 **$9.98**로 바꾸면 50% 구간 적용 시 `$9.98×0.50-$2.84 = $2.15`(**-$1.00 손실**), `$8.99`는 `$1.66`.
   - 3권 물리 합본은 인쇄비 급증으로 비추천. 대신 무료 **Amazon Series Page**로 1·2권 + 시범 3권 묶어 교차판매.

---

### ③ Amazon Ads 유료 광고 (회장 승인 후 집행)

- **켜는 시점**: **Live D+7 이후 · 리뷰 3개 이상 · A+ 적용 완료**. 리뷰 0개 시 CVR이 2~4%(`추정`)로 추락해 클릭당 적자 확정.
- **손익분기 계산($9.99 / 로열티 $3.15)**:
  - **매출 대비 ACOS**: `$3.15 ÷ $9.99 = 31.5%` / **로열티 대비**: `100%` (순익 $0).
  - **CPC 상한**: CVR 10% **`$0.31`** · CVR 8% **`$0.25`** · CVR 5% **`$0.15`**.
- **초기 예산**: **일 $5 × 14일 = 총 $70**(1권 단독 검증 후 2권 확장; 일 $10은 데이터 부족 구간 낭비 큼).
- **캠페인 구조**: 2캠페인 각 1광고그룹(`Dynamic Bids - Down Only`).
  - 캠페인A **Auto(일 $2, 입찰 $0.18)**: 신규 검색어 발굴.
  - 캠페인B **Manual Exact(일 $3, 입찰 $0.22, 키워드 15개)**: `botanical coloring book for adults`, `floral coloring book for women`, `simple flower coloring book`, `single sided floral coloring book`, `relaxing flower coloring book`, `large print botanical coloring book`, `mindfulness coloring book adults`, `calming coloring book for anxiety`, `gift coloring book for mom`, `aesthetic floral coloring book`, `cozy botanical coloring book`, `easy garden coloring book`, `colored pencil flower coloring book`, `stress relief nature coloring book`, `quiet time coloring book adults`.
  - **네거티브 10개(Phrase/Exact)**: `kids`, `children`, `toddler`, `free`, `pdf`, `printable`, `bold and easy`, `mandala`, `swear word`, `coloring pencils`.
- **판정 규칙**:

| 구간 | 조건 | 조치 |
| --- | --- | --- |
| D+7 | 노출 <100·지출 $0 | 입찰가 +$0.03 상향(상한 $0.28) |
| D+7 | 클릭 ≥12·전환 0 | 해당 키워드 OFF·네거티브 등록 |
| D+14 | ACOS >50% | 입찰가 -25% 또는 중지 |
| D+14 | ACOS 32~50% | 입찰가 -15%·A+ 재점검 |
| D+14 | ACOS ≤31.5%·전환 ≥2 | 일 예산 $5→$8 증액(승인 후) |

- **UK £7.99 광고**: **보류(OFF)**. US 전환·키워드 검증 전 예산 분산 손해(UK 60% 경계·인쇄비 `확인 필요`).

---

### ④ 즉시 실행 로드맵 (회장 일 ≤30분)

| 단계 | 할 일 | 담당 | 소요(분) | 계정·도구 |
| --- | --- | --- | --- | --- |
| 지금(In review) | A+ 4모듈 이미지 + 핀/틱톡 14일 큐 생성 / SNS 2개 개설 | 뭉치 / 회장 | 야간 / 10분 | 로컬 Python·FFmpeg / 폰 |
| Live D+0 | Author Central + A+ 업로드 + 첫 핀 3개·틱톡 1편 게시 | 회장(초안 뭉치) | 30분 | KDP·Author Central·폰 |
| D+1~D+7 | 백엔드 7칸·카테고리 수정 + 매일 핀3/틱톡1 게시 + BSR 추적 | 회장 / 뭉치 | 일 15분 / 야간 | KDP·SNS·PC브리지 |
| D+8~D+14 | 리뷰 3개+ 확인 후 광고 승인·$5/일 개시 + 7일차 키워드 컷 | 회장 승인·뭉치 초안 | 일 10분 | Amazon Ads 콘솔 |

---

### ⑤ 뭉치 야간 자동화 파이프라인

- **오케스트레이션(AGENTS.md 8-2)**: 지휘자(최상위 모델)가 주간 전략·판정 설계, 뭉치 하위 워커가 ①소재 렌더 ②아마존 지표 수집 ③아침 큐 패키징을 단일 책임으로 분담.
- **저장 경로**: 레포 최상위 폴더 금지 준수 → `output/marketing-queue/YYYY-MM-DD/` (`.gitignore` 대상).
- **시각표**:
  - `22:00` **수집 워커**: 1·2권 BSR·리뷰 수·경쟁작(`Tiny Gardens` 등) 가격/BSR 스크랩 → `metrics.json`.
  - `00:00` **소재 워커**: 정적 핀 5장 + 틱톡 무음 2편 + 영문 캡션/훅 생성 → `YYYY-MM-DD-pin-01.png`, `YYYY-MM-DD-tt-01-silent.mp4`, `copy.md`.
  - `06:00` **큐 워커**: 회장용 5분 실행팩 + 이상 징후 요약 생성 → `morning-brief.md`.
- **아침 5분 리포트(5항목)**: ①전일 판매/BSR/리뷰 변화 ②오늘 올릴 핀·틱톡 파일 경로+복붙 캡션 ③광고 ACOS·경고 키워드 ④승인 요청 1줄 ⑤시범 3권 연동 체크.
- **주간 측정**: KDP 판매부수·순로열티, BSR 추이, 광고 CTR·CVR·ACOS, 핀 아웃바운드 클릭.
- **자동화 불가 목록**: SNS 로그인·업로드, Amazon Ads 결제·캠페인 ON, KDP 가격·메타 최종 저장, 2FA 본인인증.

---

### ⑥ 의견이 갈릴 지점

1. **Pinterest vs TikTok 비중**: 1순위 **Pinterest** 지지(0명 직링크·에버그린 검색 자산; 틱톡은 링크 장벽).
2. **광고 개시 시점**: **리뷰 3개+ · D+7** 지지(0리뷰 집행은 CPC $0.25+ 시장에서 순적자).
3. **가격 $9.99 유지 vs 초반 $7.99 할인**: **$9.99 유지** 지지($9.98 이하 50% 구간 추락으로 마진 붕괴).
4. **1·2권 vs 시범 3권 투입 비중**: 1·2권은 유기+소액($70) 실험장, **본격 스케일은 시범 3권(D안·Scene Walk)**에 집중.

---

**위험 3개**
1. **리뷰 0개 장기화**: 1·2권이 초기 리뷰 3개를 못 모으면 광고 개시 시점이 무한 지연됨.
2. **가상 타임랩스 신뢰도 하락**: 실제 손·마커 촬영 없이 코드 생성 채색 영상만 쓰면 ColorTok 시청자 이탈 위험.
3. **회장 수동 업로드 피로**: 일 15~30분 루틴이 2주 내 끊기면 야간 큐가 `output/`에 쌓이기만 함.

**내가 이 안에서 가장 자신 없는 부분 1개**
- **TikTok 무과금 초기 전환율**: 실제 손 촬영 영상이 아닌 파이썬/FFmpeg 자동 생성 타임랩스가 ColorTok의 실물 마커 ASMR 영상 대비 1.5초 이탈을 막고 팔로워 1,000명(바이오 링크 조건)까지 도달할 수 있을지 실측 근거가 부족함(`추정`).

## 5. 그록 (Grok) — 390.5초 · 7,037자 (원문)

① 결론은 조건부 통과다. 유기 Top 2는 핀터레스트, 다음이 틱톡이다. 자동 업로드 전제는 반려한다.
② 광고는 미국만, 리뷰 8개 이상이고 Live D+14 이후다. 이 기준은 추정이고, 손익분기 ACOS 31.5%는 계산이다.
③ 가장 큰 실행은 밤 큐다. 무음 숏 1개·핀 6장·아침 5줄을 쌓고, 회장은 Live 후에만 10:00 KST에 올린다.

### ① 유기 Top 2

핀터레스트가 1순위다. 핀마다 아마존 목적지 URL이 있고, 저장분이 다음 날도 남으며, 회장 30분에 맞다.
틱톡이 2순위다. 발견은 크지만 구매 링크는 프로필 1개로 줄고, 한국 계정의 미국 도달은 확인 필요.

버림:
- YouTube Shorts: 같은 파일의 재업로드는 나중 일이다. 지금 두면 30분이 갈라진다. 숏츠의 아마존 클릭 조건은 확인 필요.
- Instagram Reels: 링크는 바이오뿐이다. 스티커의 팔로워 하한은 확인 필요. 전환 근거가 자료에 없다.
- Threads: 상품 링크가 약하다. 확인 필요.
- X: 미국 성인 여성의 컬러링 구매 동선이 자료에 없다.
- Facebook 그룹: 홍보 삭제와 리뷰 부탁으로 번져 안건의 합법 조건과 충돌한다.

핀터레스트
1. 1000×1500 PNG, 2:3, 글자는 이미지 상단, 무음. px는 통용값이라 확인 필요.
2. 훅: "One flower for a quiet night." / "Large-print pages for grown-ups." / "Color one page, then stop."
3. Live 후 화–토, 하루 5핀. 10:00 KST = 미국 동부 20:00(전날). 12월은 시차 14시간.
4. 제목에 검색 문장 1개, 설명 2문장, 해시태그 2개 이하. 해시태그 효과는 추정.
5. 핀별 목적지 URL. Live 후 주소창의 10자 ASIN으로 `amazon.com/dp/`를 만든다. 안건의 11자 코드는 쓰지 않는다. 팔로워 하한은 확인 필요.
6. 10분: 비즈니스 계정, 이름 Warm Page Press, 로고, 보드 1개, 웹사이트 칸은 Live 전 비움.

틱톡
1. 1080×1920, 15초, 무음, 영어 자막 번인. 하단 25%는 비운다. 안전영역은 확인 필요.
2. 훅: "One flower. One page. Then close the book." / "I only color one page a night." / "Just a single bloom and a quiet half hour."
3. Live 후 화–토 1편. 같은 10:00 KST.
4. 훅 1문장, 책 1문장, "The book is in my bio." 태그 4개: #adultcoloringbook #flowercoloring #cozynight #largeprint
5. 프로필 링크 1개만. 영상 링크·댓글 URL·팔로워 하한은 확인 필요. 1권 URL만 두고, 2권 Live 뒤에 바꾼다.
6. 10분: 크리에이터 계정, 영문 이름, 로고, 바이오 한 줄. 링크는 Live 당일.

밤새 소재: 숏 1개. 0–1.5초 훅, 1.5–12초 선화 3장(Scene Walk 첫 장면, 꽃 단독, 색 시험면), 12–15초 "link in bio". 손 색칠 영상은 촬영본이 없어 만들지 않는다. 자막은 흰 산세리프·검은 테두리·높이 약 90px·상단 20%(크기·위치는 추정). BGM 없음. 핀 6장. 상한은 숏 1·핀 6이다.

### ② 아마존 전환

심사 중 원고·표지·가격은 고정이다. 키워드 수정 가능 여부는 확인 필요. Live 전에는 건드리지 않는다.

| 순서 | 할 일 | 분 | 담당 |
| --- | --- | --- | --- |
| 1 | 주소창 10자 ASIN, $9.99, 판형 표기 대조 | 10 | 회장. 대조표는 뭉치 |
| 2 | Author Central 연결, 표지와 같은 저자명, 사진, 바이오. Follow 켬 | 15 | 회장. 문안은 뭉치 |
| 3 | A+ 메뉴 유무만 확인. 없으면 제출 안 함 | 5 | 회장 |
| 4 | 바이오 링크 부착 후 첫 큐 게시. D+0이 30분을 넘으면 게시는 D+1 | 10 | 회장 |
| 5 | 백엔드 7칸 교체 | 10 | D+3, 회장 입력 |

Follow의 매출 효과는 자료에 없다. 확인 필요. 목적은 2권 출시 알림 모수다.

A+: 페이퍼백 자격과 공식 px는 확인 필요. 화면 권장 px를 복사한다.
1. 표지 헤더 — "One page. One flower. Then stop."
2. Scene Walk — "Walk one small scene from edge to edge."
3. 색 시험면 — "Test your pencils before the first flower."
4. 미니 아트프린트 — "One small print sits at the back."

1권 백엔드 교체안. 제목의 one, bloom, time은 뺐다.
1. large print floral pages for women
2. cozy garden relaxation gift
3. colored pencil practice swatches
4. mindfulness quiet evening hobby
5. stress relief landscape scenes
6. single sitting flower studies
7. matte paperback adult gift

기존 7칸 전문이 자료에 없어 겹침은 확인 필요. 칸 길이 상한도 확인 필요. 2권은 wish, one, time을 빼고 2번을 quiet pages gift로 바꾼다.

카테고리 재선택: 보류. BSR 근거는 Tiny Gardens #3,439뿐이다. Flowers & Landscapes는 1권 주제와 맞다. 칸이 2개인지 3개인지는 확인 필요.

다음 쇄용 리뷰 문구. 지금 원고에는 넣지 못한다.
If this book gave you a quiet half hour, an honest review helps another reader decide.
On the book's Amazon page, tap Write a review. One or two sentences is enough.
There is no gift for a review. Write only what you think.

증정은 선물로만 한다. 리뷰를 조건으로 달지 않고, 보낸 뒤 리뷰를 묻지 않는다. 정책 원문은 확인 필요.
금지 3가지: 지인·가족 리뷰 부탁. 무료 책·PDF·기프트카드와 리뷰의 교환. 리뷰 매입·상호 리뷰·별점 지정.

가격. 60% 유지 가정, 계산:

| 정가 | 순로열티 |
| --- | --- |
| $9.99 | $3.15 (안건) |
| $8.99 | $2.55 |
| $7.99 | $1.95 |
| $6.99 | $1.35 |

안건대로 $10.99·40%로 보면 순로열티 $1.56이라 인상도 손해다. $9.99 유지. 페이퍼백 60% 경계가 정말 $9.99인지는 확인 필요. 화면 요율표 전에는 가격을 움직이지 않는다. 3권 합본은 새 원고라 이 2주의 일이 아니다. 시리즈 페이지는 2권 Live 후, 경로는 확인 필요.

### ③ 광고

시점: 리뷰 8개 이상, 직전 7일 자연 주문 10부 이상, Live D+14 이후, 회장 승인 다음. 숫자는 추정.
그 전에 켜면 적자인 이유: 리뷰 0의 전환율은 5% 미만으로 보는 것이 안전하다(추정). 허용 CPC가 $0.16보다 낮아지고, 그 위로 사면 부당 광고비가 로열티 $3.15를 넘는다.

- 매출 대비 손익분기 ACOS = 3.15/9.99 = 31.5% (계산)
- 로열티 대비 손익분기 = 100% (계산). 매출 ACOS 31.5%와 같은 지점이다.
- CPC 상한 = 3.15 × 전환율 (계산): 10% $0.32, 8% $0.25, 5% $0.16
- 초기 입찰 $0.16. 검색어 보고서로 8%가 보이기 전에 $0.25로 올리지 않는다.

예산: 일 $5, 14일 $70, 캠페인 1개. 손익에 광고 주문 약 22부(계산). 일 $10은 14일 $140, 약 44부라 초기에 과하다.

구조: Sponsored Products 수동 1개, 미국, 광고그룹 1개(1권), 다운 전용. 메뉴 이름은 확인 필요. 브랜드 광고·디스플레이는 자격 확인 전 사용하지 않는다.
1–8만 활성, 9–15는 일시중지.
1. flower coloring book for adults (phrase)
2. large print coloring book for adults (phrase)
3. adult coloring book flowers (exact)
4. cozy coloring book for women (phrase)
5. garden coloring book adults (phrase)
6. relaxation coloring book for women (phrase)
7. simple flower coloring pages (phrase)
8. floral coloring book for grown ups (exact)
9. stress relief coloring book adults (phrase)
10. mindfulness coloring book flowers (phrase)
11. colored pencil coloring book (phrase)
12. landscape coloring book for adults (phrase)
13. coloring book gift for mom (phrase)
14. easy flower coloring book (phrase)
15. one page a day coloring (exact)

네거티브 10: kids, children, toddler, unicorn, pokemon, disney, anime, free, printable, swear.
`bold and easy`는 입찰도 네거티브도 하지 않는다. 60,000+ 포화라 1주차 $5로 못 이긴다.

| 시점 | 기준 | 조치 |
| --- | --- | --- |
| 7일 | 노출 0, 입찰 이미 $0.16 | 키워드 중지 |
| 7일 | 클릭 8+, 주문 0 | 키워드 중지 |
| 7일 | 지출 $15+, 주문 0 | 캠페인 중지. 증액 없음 |
| 7일 | ACOS 50% 초과, 지출 $10+ | 키워드 중지 |
| 14일 | 주문 0, 지출 $35+ | 캠페인 종료 |
| 14일 | ACOS 31.5% 초과, 키워드 지출 $8+ | 키워드 중지 |
| 14일 | ACOS 25% 이하, 주문 3+ | 유지. 증액은 재승인, 일 $8 상한 |

UK는 끈다. 영국 순로열티가 없다. 미국 인쇄비 $2.84를 파운드에 대입하지 않는다. 미국 ACOS 14일 25% 이하·주문 5부 이상일 때만 재논의.

### ④ 로드맵

| 구간 | 할 일 | 담당 | 분 | 도구 |
| --- | --- | --- | --- | --- |
| 지금 | 계정 2개만 개설. 게시 안 함. 큐만 생산 | 회장 1회, 뭉치 매일 | 10 | 핀, 틱톡, 로컬 폴더 |
| Live D+0 | ASIN 대조, Author Central, 링크 부착 | 회장 | 30 | KDP, Author Central |
| D+1~D+7 | 10:00 KST 숏 1·핀 5. D+3 키워드 | 회장 | 20–30 | 폰 |
| D+8~D+14 | 같은 게시. 리뷰 8·자연주문 10이면 승인 요청. 승인 후에만 광고 | 회장 승인, 뭉치가 초안대로 켬 | 20+5 | Amazon Ads |

### ⑤ 야간

| 시각 | 산출 | 위치 |
| --- | --- | --- |
| 22:00 | 무음 mp4 1, 핀 6, 캡션 | `output/social/YYYY-MM-DD/`, `docs/02-market-research/YYYY-MM-DD-mungchi-queue.md` |
| 00:00 | 공개 페이지의 가격·리뷰·BSR 차이 | `docs/02-market-research/YYYY-MM-DD-mungchi-listing-diff.md` |
| 06:00 | 아침 5줄 | `docs/02-market-research/YYYY-MM-DD-mungchi-morning.md` |

파일명: `tiktok-01-<slug>-15s-silent.mp4`, `pin-01-<slug>.png`. output은 커밋하지 않는다. 최상위 폴더는 만들지 않는다.
아침 5줄: 상태·리뷰·BSR, 오늘 파일 경로, 광고 수치 또는 "없음", 올릴 순서, 막힘 1개.
주간: 판매 부수·로열티, 두 책 BSR 최저·최고, 광고 지출·주문·ACOS 대 31.5%, 생산 수 대 게시 수, 리뷰 순증. KDP 리포트는 로그인 세션이 있을 때만. 없으면 비우고 회장 확인. 세션 유지 여부는 확인 필요.

자동화 불가: SNS 업로드, 손 색칠 촬영, 심사 중 원고·표지·가격, 승인 전 광고 활성화, 리뷰 요청 발송, KDP 등록 클릭, 결제 프로필 생성.

배정: 이 답은 그록 4.7 간부 판단만이다. 모델은 내리지 않았고 파일은 만들지 않았다. 채택되면 직원 1명에게 큐 폴더와 아침 양식만 맡긴다.

### ⑥ 갈림

다른 세 간부의 실제 표는 자료에 없다. 반대편은 갈림이지 그들의 발언이 아니다.
1. 채널. 그록은 핀터레스트. 반대편은 틱톡 1순위.
2. 광고 시점. 그록은 D+14·리뷰 8. 반대편은 D+3, 일 $5 자동 캠페인으로 검색어를 산다.
3. 가격. 그록은 $9.99 유지. 반대편은 $7.99로 순위를 산다.
4. 카테고리. 그록은 보류. 반대편은 Live 당일 더 좁은 칸으로 바꾼다.

### 위험 3개
1. 한국 번호·한국 IP 틱톡은 미국 For You가 약할 수 있다. 확인 필요. 우회 계정은 만들지 않는다.
2. 리뷰 0에서 광고를 켜면 14일에 $70을 쓰고 주문이 0일 수 있다. 부당 로열티는 $3.15뿐이다.
3. 선 굵기 확인 없이 bold, easy, thick paper를 훅·키워드에 쓰면 상품과 어긋난다. 선 굵기는 확인 필요.

### 가장 자신 없는 부분
전환율 10%·8%·5%는 이 책의 실측이 아니다. CPC 상한은 그 가정이 틀리면 같이 틀린다. A+ 자격·공식 px, 틱톡 링크의 팔로워 하한도 확인하지 못했다.

## 6. 네 명이 합의한 것 · 갈린 것 (뭉치 정리)

### 합의 (4/4)

1. **핀터레스트가 1순위다.** 네 명의 이유가 같다 — 핀마다 아마존 상품 직링크를 걸 수 있고, 팔로워 하한이 없고, 저장된 핀이 다음 달에도 검색으로 남는다. 정지 이미지 한 장으로 시작할 수 있어 밤에 대량 생산이 된다.
2. **자동 업로드를 전제로 한 계획은 반려.** SNS 로그인·게시는 회장 폰에서 10~30분. 뭉치는 소재·카피·링크·큐까지만 만든다. ("광고는 니가 밤새 할꼬냐"에 대한 실질 답: **광고 집행은 야간 자동화 대상이 아니고, 야간에 만들어 두는 것은 게시 큐와 판정 데이터다.**)
3. **$9.99 유지.** $9.98 이하로 1센트만 내려도 50% 구간이 되어 순로열티가 $3.15 → $2.15(−$1.00). 같은 이익을 내려면 판매량이 47~90% 늘어야 한다. 인상($10.99)도 지금은 검증할 근거가 없다.
4. **지금은 광고를 켜지 않는다.** 리뷰 0개에서의 전환율을 5% 미만으로 보면 허용 CPC가 $0.16이고, 그 위로 사면 클릭 한 번이 로열티를 넘는다. 시점만 갈렸다(아래).
5. **계산은 네 명이 동일하다.** 손익분기 ACOS **31.5%**(광고비÷귀속매출 = $3.15÷$9.99), 로열티 대비로는 100%. CPC 상한 **$0.32 / $0.25 / $0.16**(전환율 10/8/5%). 일 $5 · 14일 **$70** · 1권만. UK 광고는 초기 보류.
6. **아마존 내부는 0원으로 이 순서**: Author Central(무료) → A+ Content → 백엔드 키워드 7칸 교체 → 카테고리는 실측 전 보류. 리뷰 요청은 **다음 쇄·시범 3권 원고 말미**에 넣는다(지금 1·2권은 In review라 수정 불가, 고치면 재심사).
7. **야간 파이프라인은 22:00 수집 → 00:00 소재 → 06:00 아침 큐** 3교대. 네 명이 사실상 같은 시각표를 냈다.

### 갈린 것과 뭉치 판정

| 쟁점 | 갈림 | 뭉치 판정 |
| --- | --- | --- |
| **2순위 채널** | 틱톡 3표(클로드·제미나이·그록) vs 인스타 릴스 1표(코덱스) | **같은 mp4를 틱톡·릴스에 동시 게시**(추가 생산 0, 회장 클릭 2번). 7일 뒤 미국 노출·프로필 방문으로 판정하고, 지는 쪽을 버린다. 한국 계정의 미국 도달은 아직 모른다 — 이게 2순위의 유일한 실측 공백이다. |
| **광고 시점** | D+7·리뷰 3(제미나이) / D+8·리뷰 3·10부(코덱스) / D+14·리뷰 5(클로드) / D+14·리뷰 8·10부(그록) | **D+10, 리뷰 3개 이상 + A+ 적용 완료 + 자연판매 10부**를 조건으로. 2주 안에 리뷰 3개가 안 모이면 그때는 광고가 아니라 소재·표지 문제이므로 광고를 미룬다. |
| **Auto 캠페인** | Manual만(코덱스·그록) vs Auto+Manual 병행(클로드·제미나이) | **Manual Exact $3 + Auto $2**로 시작. 리뷰 0에서 검색어 데이터를 사는 값이 일 $2면 14일에 $28이고, 이건 판정표에서 바로 컷된다. 코덱스·그록의 반대는 "Auto는 낭비"인데, 그 낭비가 검색어 보고서를 만든다. |
| **핀 개수** | 하루 1핀(코덱스) vs 5~6핀(나머지 3) | **하루 5핀**(서로 다른 도안·서로 다른 훅). 핀터레스트는 같은 링크라도 소재가 다르면 검색면이 넓어진다. 하루 1핀은 신규 계정에서 데이터가 안 쌓인다. |
| **카테고리** | 보류(코덱스·그록) / 재선택(제미나이) / 부분(클로드) | **Live 후 7일 BSR을 보고 결정.** 지금 근거는 `Tiny Gardens` #3,439 한 건뿐이라 바꿀 근거가 없다. |
| **실물 촬영** | 저자용 책 주문해 30초 촬영(클로드) / 디지털 타임랩스로 시작(전원, 표기 필수) | **디지털로 시작 + 책 1부 주문**(결정 요청 ③). 제미나이·클로드가 "가상 타임랩스는 ColorTok 실물 ASMR 대비 이탈 위험"을 위험 1순위로 꼽았다. |

### 회의에서 바로잡은 것 (근거 있는 정정)

- 그록: "영국 순로열티가 없다" → **틀림.** 출판 원장에 UK £7.99 · 60% · **£2.64**가 있다. UK 손익분기 ACOS는 £2.64÷£7.99 = **33.0%**로 US 31.5%와 거의 같다. UK를 끄는 이유는 마진이 아니라 **예산·검증 집중**이다.
- 클로드: "$8.99는 50% 구간(`확인 필요`)" → 원장·KDP 요율표 기준 **맞다.** $9.99 미만은 50%.
- 제미나이: `Standard Comparison Chart`는 KDP 비교표 모듈이고 **자기 책 ASIN만** 넣을 수 있다(최대 5권). 시범 3권이 Live 전이면 1·2권만.
- 전원 공통: "$0.32 상한"은 **전환율 10% 가정**일 때다. 우리 책 실측 전환율은 아직 0건이다(광고를 안 켰으므로).

## 7. 뭉치 종합 권고 — 회장이 고를 두 안

### 1순위 (권고): 「핀터레스트 엔진 + 0원 내부 최적화 + 조건부 $70 광고」

| 구간 | 뭉치가 하는 일 (야간 포함) | 회장이 하는 일 | 돈 |
| --- | --- | --- | --- |
| **지금 (In review)** | 핀 25장·숏폼 5편·캡션·훅·A+ 4모듈 이미지·Author Central 문안·키워드 7칸 교체안·광고 캠페인 초안을 밤마다 쌓는다 | 핀터레스트·틱톡 계정 2개 개설 + 프로필 세팅 (**20분, 1회**) | 0원 |
| **Live D+0** | ASIN·가격·판형 대조표, 첫 큐 5+1편 | Author Central 연결(10분) → A+ 제출(10분) → 첫 핀 5·숏 1 게시(10분) | 0원 (책 주문은 결정 ③) |
| **D+1~D+9** | 매일 06:00 아침 큐 5줄, 22:00 상태·BSR 기록 | 매일 10:00 KST 핀 5 + 숏 1 (**10~15분**), D+3 키워드 7칸 교체, D+5 시리즈 페이지 | 0원 |
| **D+10 (조건 충족 시)** | 7일 데이터로 캠페인·키워드·입찰 초안, 판정표 적용 | 광고 승인 → 뭉치가 초안대로 켬. 7일·14일 컷은 뭉치가 보고, 회장은 승인만 | 최대 **$70** (14일) |

**왜 이게 1순위인가**: 리뷰 0 → 리뷰 3의 고리를 유기만으로 풀면 첫 달이 0부에 가깝고, 그 사이 시범 3권을 올려도 시리즈 전체가 무명으로 시작한다. $70은 권당 $3.15 기준 **22부어치 로열티**다(그록 계산). 1권 하나의 전환 데이터·검색어·CPC를 사는 값으로 이 정도면, 3권 출간 전에 쓰는 돈으로는 가장 싸다.

### 2순위 (보수안): 「광고 0원, 핀터레스트만」

- 광고 없이 D+14·리뷰 8개 기준(클로드·그록 안)까지 유기만. 핀터레스트 하루 5핀 + 보드 4개, 틱톡은 주 3편.
- 돈은 0원이지만 리뷰가 안 붙으면 판매가 0에 머물고, 그 경우 시범 3권도 같은 출발선에 선다. **광고 예산을 시범 3권(D안·`Scene Walk` 완성품)에 몰아주고 싶을 때 고르는 안.**

### 회장 결정 요청 (3건)

| # | 결정 | 선택지 | 뭉치 권고 | 비용·시간 |
| --- | --- | --- | --- | --- |
| ① | SNS 2채널 개설·매일 게시 | 한다 / 안 한다 | **한다** (핀터레스트 + 틱톡, 릴스 동시 게시) | 0원 · 개설 20분 1회, 하루 10~15분 |
| ② | Amazon Ads 시험 | D+10 조건부 **$70** / 시범 3권 이후로 보류 / 안 함 | **D+10 조건부 $70** (리뷰 3·자연판매 10부·A+ 완료가 조건) | 최대 $70 (약 10만 원), 14일 |
| ③ | 저자용 책 1부 주문 | 주문 / 생략 | **주문** — 도착 후 30초 실물 촬영이 디지털 타임랩스보다 전환에 유리 | $9.99 + 배송 (추정 $15~20, `확인 필요`) |

## 8. 확인한 것 · 확인 못 한 것

### 이번에 공식 문서로 확인한 것 `[확인]`

| 항목 | 확인 내용 | 출처 |
| --- | --- | --- |
| Amazon Ads 최소·권장 예산 | 최소 일 **$1**, Amazon 권장 시작 **$10/일**(미국). 일 $10이면 30일 상한 $300, 하루 최대 25% 초과 가능 | Amazon Ads 저자 가이드 · KDP 광고 도움말 |
| ACOS 정의·귀속 | ACOS = 지출÷광고매출, **광고매출은 정가**(로열티 아님), 클릭 후 **14일** 귀속. "ACOS가 이익률보다 낮아야 이익" | Amazon Ads / KDP Help |
| A+ Content | **최대 5모듈**. RGB JPG/PNG, 2MB 미만, 300dpi 권장. 헤더 **970×600**, 3이미지 **300×300**(권장 600×600), 오버레이 **970×300**(권장 1940×600), 비교표 **150×300**(자기 ASIN 5개까지), 로고 600×180 | KDP A+ 모듈·가이드라인 |
| TikTok 프로필 링크 | **1,000 팔로워 이상 또는 Verified Business Account**. 바이오 본문에 쓴 URL은 클릭 안 됨. IG·YouTube 버튼은 팔로워 조건 없음(지역차) | TikTok Help |
| Pinterest 링크 | 핀 목적지에 아마존 상품 링크 가능(공식 안내). 제휴 링크는 `#ad` 표기·단축 URL 지양. 우리 책은 자사 상품 링크라 제휴 표기는 해당 없음 | Pinterest Create · 정책 |
| US 단가 | $9.99 · 60% · 인쇄비 $2.84 → **순로열티 $3.15** / UK £7.99 · 60% → **£2.64** | 출판 원장(2026-12-04) |

### 확인 못 한 것 (다음 단계의 전제)

1. **심사 결과** — 12-06 08:45 기준 In review. 저콘텐츠 아님 → **72시간(12-07 23:14 KST)**까지가 정상 범위. 승인 메일은 `gari4548@naver.com`으로 온다.
2. **1·2권 A+ 사용 자격** — KDP 페이퍼백은 A+를 쓸 수 있으나, 계정 화면에서 ASIN 선택이 되는지 Live 후 확인.
3. **시범 3권 내지에 `Scene Walk`·미니 아트프린트가 실제로 들어갔는지** — A+·표지 카피에 쓰려면 실제 지면과 맞아야 한다(없으면 허위 표시로 반려).
4. **우리 책의 실측 전환율** — CPC 상한 $0.32/$0.25/$0.16은 전부 가정이다. 광고 첫 14일이 이 값을 실측으로 바꾼다.
5. **한국 계정의 틱톡 미국 노출** — 2순위 채널의 생사가 여기에 걸려 있다.
6. **KDP Reports 야간 접근** — 뭉치가 심사·매출·BSR을 스스로 읽을 수 있는지(세션 유지 여부). 안 되면 아침 리포트에서 그 칸은 비우고 회장 확인으로 둔다.
7. **PC 브리지 자동 저장본** — 회의 시작 시 브리지가 PC 저장소에 `docs/01-meeting-notes/2026-12-06-mungchi-안건-Warm-Page-Press-…-council.md`(한글 파일명)를 자동 저장했다. 이 문서와 내용이 같으니, PC에서 커밋할 때는 **이 문서만** 남기고 그 파일은 지운다(파일명 규칙 위반).
