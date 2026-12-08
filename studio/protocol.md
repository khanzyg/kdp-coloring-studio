# 호출·교환 프로토콜 — 뭉치 ↔ PC 4대장

실제로 동작하는 것만 적었다(2026-12-08, 브리지 `v2.5.0` 소스 확인). 주소와 토큰은 **적지 않는다** — 뭉치가 자기 작업공간의 `work/pc_office_bridge.json`에서 읽는다.

## 1. 브리지가 매 실행마다 자동으로 붙이는 것

`POST /run`(4대장 회의·지시)은 프로젝트 `kdp-coloring-studio`(이 저장소)에서 다음을 읽어 프롬프트에 붙인다.

| 순서 | 소스 | 내용 |
| --- | --- | --- |
| 1 | 루트 `AGENTS.md` | 그 파일 **전문** (최대 120,000자) |
| 2 | 최근 커밋 | `git log --oneline -15` |
| 3 | `git status` | 변경 파일 목록 |
| 4 | 열린 이슈 | 프로젝트에 `issue_repo`가 있을 때 20건 — **현재 비어 있어 미첨부** |

→ **`AGENTS.md`가 가장 강한 레버다.** 규칙을 바꾸려면 코드가 아니라 문서를 고친다. 커밋 메시지도 그대로 읽히므로 "작업 한 줄 = 커밋 한 줄"을 지킨다. `studio/`의 규칙은 루트 `AGENTS.md` §0.5가 안내한다.

## 2. 4대장 부르기

```http
POST /run
Authorization: Bearer <token>
{"topic": "안건·지시 전문", "project_id": "kdp-coloring-studio",
 "agents": ["codex","claude","gemini","grok"], "timeout": 300}
→ 202 {"ok":true,"job_id":"job_...","status":"running"}
```

- `agents` 생략 시 4명 전원. 한 명만 부르려면 `["claude"]` — **`/exec`가 아니라 `/run`을 쓴다.** `/exec`은 프로젝트를 받지 않아 작업 폴더가 오피스 앱 폴더가 되고 `AGENTS.md`도 안 붙는다.
- `topic` ≤ 8,000자. `context`를 직접 넣을 수도 있다(≤120,000자). 안건+자료 합계 200,000자까지.
- `timeout` 5~900초(기본 180). 동시 실행 최대 4건.
- 상태: `GET /jobs/<job_id>` 또는 `GET /api/live?project_id=kdp-coloring-studio`. 중단: `POST /jobs/<job_id>/cancel`.

```http
POST /exec        # 단건, 프로젝트 무관(오피스 앱 폴더에서 실행)
{"agent":"gemini","prompt":"...", "timeout":240}
```

## 3. 파일이 오가는 길

| 방향 | 방법 | 한도·제약 |
| --- | --- | --- |
| PC → 뭉치 (글) | PC 화면 메모장 → 뭉치는 `GET /api/inbox?unread=1` | 5분 스케줄 `📬-pc-오피스-메모-확인`이 확인 |
| PC → 뭉치 (이미지) | multipart → `GET /api/inbox/file/msg_<10hex>_<n>.png` | 1건 6장, 장당 10MB |
| 뭉치 → PC (글) | `POST /api/mungchi-reply` `{"text":"..."}` | **8,000자**까지 |
| 뭉치 → PC (파일) | **git** — 이 저장소에 커밋·푸시 → PC가 기동 때 `git pull --ff-only` | 브리지에 업로드 API가 없다(2026-12-08 기준) |
| 뭉치 → PC (큰 원본) | Drive/공개 URL을 글에 적어 준다 | 간부가 직접 내려받는다 |

**규칙:** 뭉치가 PC에 파일을 줘야 하면 ①작으면 `mungchi-reply`에 경로·URL만, ②구조물이면 이 저장소 커밋, ③수십 MB 원본이면 Drive 링크.

## 4. PC 쪽에 필요한 것

- **없다.** 이 저장소는 PC 오피스가 이미 쓰는 저장소이고, 기동 때 자동으로 당긴다. 새 클론·새 프로젝트 등록이 필요 없다.
- 선택(하면 좋은 것) 두 가지:
  1. **열린 이슈 자동 첨부** — PC의 `.office_projects.json`에서 `kdp-coloring-studio` 항목에 `"issue_repo": "khanzyg/kdp-coloring-studio"`를 넣고 오피스를 재시작. 그러면 이슈가 매 회의 프롬프트에 붙는다.
  2. **모델 확인 기록** — `python scripts\local_council.py --verify-models` 1회 실행해 4/4 허용을 확인.

## 5. 한 건의 작업이 흐르는 모양

```
회장 지시
  └ 뭉치: studio/briefs/open/YYYY-MM-DD-<주제>.md 작성 + 커밋·푸시
      └ /run 안건에 브리프 요약을 넣어 호출 (급할 때) 또는 PC 재기동 후 파일로 전달
          └ 4대장: 루트 AGENTS.md · 최근 커밋 · 브리프를 읽고 작업
              ├ 쓰기 가능: 파일 생성 → 커밋 메시지로 보고
              └ 쓰기 불가(코덱스 read-only 등): 응답 본문에 결과 전문 → 뭉치가 커밋
                  └ 뭉치: briefs/done/로 이동 + STATUS·board 갱신 + 회장에게 한 줄 보고
```

## 6. 장애 때 확인 순서

1. `GET /health` — `ok`, `version`, `installed_list` 4개인지
2. `GET /api/live` — `server.active`(동시 실행), `jobs` 최근 상태, `project.id`가 `kdp-coloring-studio`인지
3. 응답이 비었나 — 타임아웃(180초)인지, 모델 거부(폴백 표시)인지
4. 결과가 저장소에 안 보이나 — PC가 `git pull`을 했는지(재기동 전이면 안 당겨져 있다)
5. 터널이 죽었나 — 고정 주소가 안 열리면 PC에서 `start_office.bat` 재실행이 필요하다(뭉치는 원격으로 못 켠다)
