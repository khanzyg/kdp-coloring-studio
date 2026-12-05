# 피클 데스크 단톡방 — 연결 설명서

앱만 열면 대화는 되지만, AI가 답하려면 두 갈래를 이어 줘야 합니다.
**① 시트(뭉치)** 와 **② PC 오피스(4대장)** 입니다. 둘 다 3분이면 끝나요.

> **2026-12-05 v1.2.0 — ⚡ 뭉치 대리·초안 추가**
> 이미 Apps Script를 배포해 둔 경우, 아래 ①의 코드를 새로 붙여넣고 **반드시 새 버전으로 다시 배포**해야
> `proxy_poll` / `proxy_claim` / `proxy_reply` 가 동작합니다. (저장만 하면 반영되지 않아요.)
> 시트 `Tasks` 에 **J `proxy_reply` · K `proxy_by` · L `proxy_lock_at` · M `final_by`** 열이 자동으로
> 추가되고(A~I 는 그대로), **`MungchiDigest`** 탭이 없으면 뭉치 최근 맥락 17줄로 만들어집니다.
> v1.1.0 의 `feed` / `notes_list` / `notes_save` / `notes_delete` 는 그대로입니다.
>
> **대리 초안은 PC가 켜져 있어야 합니다.** PC 오피스 ⚙ 연결 정보에 같은 릴레이 URL·키를 저장하면
> `start_office.bat` 이 `desk_proxy_worker.py`(코덱스 read-only)를 함께 띄웁니다. PC가 꺼져 있으면
> 초안 없이 20초 뒤 「대리 초안 대기 중 · 본체가 곧 확인해요」만 조용히 표시되고, 뭉치가 5분 안에 봅니다.

---

## ① 뭉치 — Google Sheet + Apps Script (3분)

뭉치는 채팅에 바로 붙어 있지 않고 **작업함 시트**를 5분마다 확인합니다.
그래서 답장은 최대 5분쯤 걸릴 수 있어요. (시트에 쌓이므로 기록도 남습니다.)

1. 시트 열기: 드라이브의 **Pickle Desk 작업함**
   (시트 주소는 이 저장소에 남기지 않습니다. 뭉치가 보내 드린 링크를 쓰거나, 드라이브에서 이름으로 찾으세요.)
2. `확장 프로그램 → Apps Script`
3. 편집기의 기본 코드를 지우고 `apps-script/Code.gs` 내용을 붙여넣기
   (앱 `설정 → 시트 연결 3분 설정 → 코드 복사` 버튼으로 복사할 수 있어요)
4. `배포 → 새 배포`
   - 유형: **웹 앱**
   - 실행 계정: **나**
   - 액세스: **모든 사용자**
   → `배포` → 나온 **웹 앱 URL**(`https://script.google.com/macros/s/…/exec`) 복사

   > 이미 배포한 적이 있으면 `배포 → 배포 관리 → 연필(수정) → 버전 '새 버전' → 배포`.
   > 기존 `/exec` 주소는 그대로 씁니다. **저장만 하면 새 코드가 반영되지 않습니다.**
5. 앱 `⚙ 설정` → **Apps Script 웹앱 URL**에 붙여넣기 → **연결 테스트** → `✅ 시트 연결됨`

> 릴레이 키는 `Code.gs` 맨 위 `KEY` 값과 앱 설정의 `릴레이 키`가 같아야 합니다(기본 `pickle-desk-0903`).

### 뭉치 답장이 오는 길

1. 앱이 `Tasks` 탭에 `status=pending` 한 줄을 추가
2. `📬-피클데스크-시트-확인` 스케줄이 5분마다 확인
3. 뭉치가 `H reply` 에 답장, `G status=done`
4. 앱이 15초마다 폴링해 채팅에 표시

### 📱 모바일 피드 · 📝 메모장이 쓰는 탭

| 탭 | 열 | 쓰는 곳 |
| --- | --- | --- |
| `MobileFeed` | `id` · `created_at` · `sender` · `text` · `tag` | 앱이 15초마다 읽어 모바일 뭉치 방에 표시. `tag=cmd` 면 고정폭·복사용 |
| `Notes` | `id` · `updated_at` · `title` · `content` · `pinned` | 메모장이 읽고/쓰고/지움. `pinned=TRUE` 면 위에 고정 |

두 탭의 머리글은 앱이 비어 있으면 자동으로 만들지만, 미리 만들어 두면 색·너비가 예쁘게 유지됩니다.

### 브리지 토큰을 시트 쪽에 숨기기 (권장)

Apps Script `프로젝트 설정 → 스크립트 속성`에 추가:

| 속성 | 값 |
| --- | --- |
| `BRIDGE_URL` | `https://judo-schilling-carport.ngrok-free.dev` |
| `BRIDGE_TOKEN` | PC 오피스 고정 토큰 |

이렇게 하면 4대장 호출도 시트를 거쳐 가서, **브라우저에 토큰이 남지 않습니다.**

---

## ② 4대장 — PC Office Bridge

용민 님 PC에서 `start_office.bat` 을 실행하면 브리지 서버와 ngrok 터널이 뜹니다.
(이미 돌고 있다면 그대로 두면 됩니다.)

- 주소: `https://judo-schilling-carport.ngrok-free.dev`
- 상태 확인: `…/health` → `{"ok":true, "agents":["codex","claude","gemini","grok"]}`

### A. 릴레이 경유 (권장)

위 ①의 스크립트 속성에 `BRIDGE_URL`·`BRIDGE_TOKEN`을 넣으면 끝입니다.
앱 → Apps Script → PC 브리지 순서로 호출합니다.

### B. 브리지 직접 호출

앱 `설정`에서 **PC 오피스 주소**와 **브리지 토큰**을 넣고 `브리지 직접 호출`을 켭니다.
이 모드는 브라우저가 PC를 직접 부르므로 두 가지가 필요합니다.

1. **CORS 허용** — 브리지가 `Access-Control-Allow-Origin` 을 돌려줘야 합니다.
   (PR `feat: bridge CORS for 피클 데스크` 참고. `start_office.bat` 으로 재시작하면 반영)
2. **ngrok 경고 건너뛰기** — 앱이 `ngrok-skip-browser-warning` 헤더를 보냅니다.

> 릴레이(A)를 쓰면 이 두 가지가 필요 없습니다.

---

## ⚡ 대리 초안 레인 (v1.2.0)

```
[용민 님] 메시지 → Tasks pending
   ├─ PC 워커(10초 폴링) → 코덱스 read-only 20~40초 → 「뭉치 대리·초안」 (회색/연노랑 · 점선)
   └─ 뭉치 5분 레인 → H reply + G done → 「뭉치 확정」으로 같은 말풍선을 제자리 교체
```

- 저장 위치: `J proxy_reply` · `K proxy_by` · `L proxy_lock_at`. **`M final_by` 는 뭉치만 씁니다**
  (대리는 `final_by` 를 쓸 수 없습니다 — 최종 권위는 언제나 뭉치).
- 외부 실행·금전 문장(`보내·결제·예약·지워·삭제·취소·메일·송금·이체·주문·구매·로그인·비밀번호·카드` 등)은
  정규식 하드 가드로 **초안을 만들지 않고** `proxy_by=guard:…` 만 남깁니다. 상태는 `pending` 그대로라
  뭉치가 5분 레인에서 반드시 봅니다.
- PC 설정(1회): PC 오피스 대시보드 `⚙ 연결 정보` → 릴레이 URL·키 저장
  (또는 `POST /api/desk-relay-config "{\"relay_url\":\"…/exec\",\"relay_key\":\"pickle-desk-0903\"}"` — PC 로컬 전용).
  저장 파일은 `.office_desk_relay.json`(0600, gitignore).
- 로그: `.office_desk_proxy_worker.log` · `start_office.bat --no-proxy` 로만 끌 수 있습니다.

## 문제가 생기면

| 증상 | 확인 |
| --- | --- |
| `❌ 시트: …` | 배포 액세스가 '모든 사용자'인지, URL이 `/exec` 로 끝나는지 |
| `❌ 시트: bad_key` | `Code.gs` 의 `KEY` 와 앱의 릴레이 키가 같은지 |
| `❌ PC: bridge_unauthorized` | 브리지 토큰 불일치 (`work/pc_office_bridge.json`) |
| 뭉치 답장이 안 옴 | `📬-피클데스크-시트-확인` 스케줄이 등록돼 있는지, 시트 `Tasks` 에 pending 행이 있는지 |
| 답장이 느림 | 뭉치는 5분 주기, 4대장은 CLI 실행 시간(30~150초) |
| 대리 초안이 안 뜸 | ① PC 오피스 로그에 `대리 초안 워커: 켜짐` 인지 ② `.office_desk_relay.json` 저장됐는지 ③ Apps Script v1.2.0 재배포 ④ `.office_desk_proxy_worker.log` |
| `replies` 에 초안이 안 옴 | Apps Script 를 **새 버전으로 배포**했는지(저장만 하면 v1.1.0 그대로) |

## 파일 백업 / 초기화

`설정 → 대화 내보내기` 로 JSON 저장. `설정 → 이 기기 데이터 지우기` 는 대화·설정·PIN을 모두 지웁니다(시트는 그대로).
