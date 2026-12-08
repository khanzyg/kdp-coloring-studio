# 자산 색인 — 무엇이 어디에 있나

"그거 어디 있냐"를 없애기 위한 표. 새 자산이 생기면 여기 한 줄 추가한다.
**비밀번호·토큰·계좌·개인정보는 여기 쓰지 않는다.** (금고는 뭉치만 본다)

## 1. GitHub

| 저장소 | 공개 | 무엇 | 상태 |
| --- | --- | --- | --- |
| `khanzyg/mungchi-studio` | 공개 | **이 작업실** — 기획·자료·카피·색인 | 2026-12-08 신설 |
| `khanzyg/kdp-coloring-studio` | 공개 | KDP 제작 파이프라인 + **PC 오피스 브리지·UI·런처** | 운영 중 (PR #15~#67) |
| `khanzyg/building-merge-toss` | 공개 | 《100억 건물주 만들기》 앱인토스 머지 게임 | 프로토타입 |
| `khanzyg/mungchi-secretary-room` | 공개 | 뭉치 비서실 웹앱 | 운영 |
| `khanzyg/yg-brain` | 비공개 | 옵시디언 볼트 동기화 | – |
| `khanzyg/cozy-movie-parody` | 비공개 | 코지·보리 영화 패러디 제작실 | – |
| `khanzyg/avengers-dashboard` | 비공개 | 멀티 AI 협업 Windows 대시보드 | – |
| `khanzyg/ttak-cut` | 비공개 | 뙇컷 영상 자동 편집기 | – |
| `khanzyg/mq4-diagnostics` | 비공개 | 쏘렌토 MQ4 헤드유닛 진단 기록 | – |

## 2. 미니앱 (앱 안 화면)

| 미니앱 | id | 무엇 |
| --- | --- | --- |
| 🏢 AI 협업 사무실 | `c4344d41-40ab-4174-b439-f89c35e56e67` | 5인 방·회의록·실시간 프록시(폰에서 PC 오피스 보기) |
| 🛒 쿠팡 관제실 | `ba40ecc2-63a7-4900-978e-35ee1b51d272` | 실템로그 발행 타임라인·발행 기록·규칙·아이템 |
| 출판 관제실 · 쌀먹 대시보드 · 이벤트 트래커 · 비서실 | (id는 뭉치 기억) | KDP 진행·적립 현황·응모·비서실 |

## 3. 뭉치 작업공간 (이 저장소 밖, 뭉치만 접근)

| 경로 | 무엇 |
| --- | --- |
| `research/marketing/` | 쿠팡 링크·스레드 회의록·후킹 80·광고 v2v3·블로그 초안 |
| `research/kdp/` | KDP 시장조사 |
| `work/pc_office_bridge.json` | PC 브리지 주소·토큰 (**커밋 금지**) |
| `work/coupang-media/` | 발행용 실물 사진·증빙 스크린샷 |
| `scheduled-actions/` | 자동 실행(스레드 발행·출석·푸시 확인 등) |
| `downloads/` | 생성 원본(도안·PDF·영상) |
| `memory/` | 뭉치 기억(주제·일기·대화 기록) |

## 4. Notion

| 페이지 | id/위치 |
| --- | --- |
| 「피클 자료」 (허브 루트) | `41ec6bd5-994e-8020-8568-dd6b295bc7c0` |
| 「KDP AI 마스터 프롬프트」 + 하위 01~18 | `426c6bd5994e81428552c94f8c5eac05` |
| 「16」 1·2권 최종 내지·표지 PDF | `427c6bd5-994e-81aa-9ff5-f038c8b3d97e` |
| 「17」 타겟 세분화 회의록 | `42cc6bd5-994e-810d-9dc2-e81419b0147e` |
| 「18」 시범 3권 기획·140장 장면표 | `42cc6bd5-994e-81fd-b2d0-e60eae746c31` |

## 5. 코드

| 어디 | 무엇 |
| --- | --- |
| 이 저장소 `scripts/` | 도안 합본·PDF·표지·검수·오피스 런처 (`build_kdp_pdf.py`, `build_cover.py`, `pc_office_server.py` …) |
| 이 저장소 `tests/` | 윈도우 단위 테스트 |
| 뭉치 작업공간 `*/mini-app`, `*-mini/` | 미니앱 소스(비서실·쿠팡 관제실·출판 관제실·쌀먹) |
| `khanzyg/building-merge-toss` | 게임 프로토타입 |

새 코드는 **어디에 넣을지 먼저 정한다**: 도안·PDF면 `scripts/`, 미니앱이면 뭉치 작업공간, 공용 도구면 `studio/`에 두지 말고 뭉치에게 묻는다(이 폴더는 문서 방이다).

## 6. 도구

| 도구 | 쓰임 |
| --- | --- |
| `gh` / `git` | 저장소·이슈·PR |
| `gog` | Gmail·캘린더·Drive·Docs·Sheets |
| `notion` | 노션 페이지·데이터베이스 |
| `slack` | YG Space |
| 브라우저 도구 | 로그인·게시·예매 (금고 비밀번호 자동 입력) |
| `mini-app` | 미니앱 생성·갱신 |
| `images` | 이미지 생성·편집 |
| `device` | 위치·걸음·캘린더·알림·연락처 |
| PC 브리지 `/run` `/exec` | 코덱스·클로드·제미나이·그록 실행 ([protocol](../protocol.md)) |

## 7. 계정 (핸들만)

GitHub `khanzyg` · Google `yong0032@gmail.com` · 네이버 `gari4548@naver.com` · Notion `KimBrian` 워크스페이스 · Slack `YG Space` · 인스타/스레드 `@siltem.log` · 쿠팡 파트너스 `AF4921824` · 출판사 `Warm Page Press`.
로그인 정보는 뭉치의 **금고(vault)** 에 있고, 저장소·노션에는 쓰지 않는다.
