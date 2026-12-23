
- 2026-12-04 KST · 덱스 · 1·2권 색상칸 80장 가로 간격 · [비교 화면과 수치](../docs/05-reviews/2026-12-04-codex-color-row-spacing-review.md) · 검토용 PDF 검증, 채택 대기
- 2026-12-04 KST · 뭉치·덱스 · [대표 두 장 시각 검토](https://github.com/khanzyg/kdp-coloring-studio/pull/13#issuecomment-7396581844) · 교정본 채택 권고, 회장 결정 대기
- 2026-12-05 KST · 코덱스 · [PC 오피스 결함 12건 수정 및 회귀 검증](reports/2026-12-05/codex_오피스_결함수정.md) · 윈도우 단위 테스트 153개 통과, Edge 프로젝트 전환 및 서버 재시작 복구 확인 · 수정 브랜치 검증 완료
- 2026-12-06 KST · 뭉치 · [KDP 마케팅 4대장 회의](docs/01-meeting-notes/2026-12-06-mungchi-kdp-marketing-council.md) · 4/4·390초, 회장 결정 3건 요청([결정 요청](docs/04-decisions/2026-12-06-mungchi-kdp-marketing-decision-request.md)) · 야간 소재 생성기 `scripts/make_social_assets.py` 첫 출력(5핀+1영상 21초, `samples/2026-12-06-marketing-assets/`)
- 2026-12-10 KST · 클로드 · [/exec 단건 지시 실시간 표시 수정](reports/2026-12-10/claude_exec_live_status.md) · 기본 테스트 78 통과, 오피스 테스트 155 중 기존 환경 오류 2(Python 3.12) 외 통과, 8799 화면 검증 · 브리지 재시작 후 적용
- 2026-12-10 KST · 클로드 · [백엔드 P1 3건: 인박스 초대 안건·저장 fsync/손상 보존·릴레이 기본 키 제거](reports/2026-12-10/claude_backend_p1_inbox_fsync_relaykey.md) · 관련 파이썬 테스트 202건 통과(105+97), 옛 소스 대조 시 새 테스트 17건 실패 확인 · 엔진 완료 / 화면 안내 문구 미연결, 브리지 재시작 후 적용
- 2026-12-10 KST · 클로드 · [/api/live rev 정수 단조 복원](reports/2026-12-10/claude_live_rev_integer.md) · 브리지 테스트 67건·무대 테스트 29건 통과, 기존 실패 5건은 깨끗한 HEAD에서도 동일 · 브리지 재시작 후 적용, 미커밋
- 2026-12-11 KST · 코덱스 서버 담당 · [작업 기록 복원·라이브 좌석·선택 작업 응답 수](reports/2026-12-11/codex_office_jobs_server.md) · 자체 파이썬 7건·무대 31건 통과 · 통합 판정 대기
- 2026-12-11 KST · 코덱스 검증 담당 · [작업 복원과 무대 독립 검사](reports/2026-12-11/codex_office_jobs_qa.md) · 신규 Python 7건·Node 무대 31건 통과, 전체 399건에서 기저 실패·오류 13건 재현, 임시 브리지 화면 확인 · 운영 반영 확인 필요
- 2026-12-12 KST · 코덱스 인계 담당 · [발언 인용과 비용·납기 인계](reports/2026-12-12/codex_council_handoff_writer.md) · 가짜 대본과 자체 시험 72/72
- 2026-12-12 KST · 코덱스 취소 담당 · [러너·어댑터 트리 수명 검사](reports/2026-12-12/codex_council_cancel.md) · 윈도우 임시 브리지 10/10, 런타임 8/8
- 2026-12-12 KST · 코덱스 통합 담당 · [설치·문서·두 경로 회귀](reports/2026-12-12/codex_council_polish_integration.md) · 설치 자체 시험 72/72, 윈도우·리눅스 각각 두 경로 10/10, 설치 40/40·보호 76/76 · 최종 인계문 `~/council-loop-artifacts/polish-20261212-1624/final/demo/HANDOFF.md`, 화면 `final/demo/HANDOFF.png`
- 2026-12-12 KST · 코덱스 수정·실호출·배포 담당 · [회장 인계 선택지 누락 검증](reports/2026-12-12/codex_council_empty_options_release.md) · 선택지 안내 2건 재현, 설치·소스 각각 73/73, 격리 HTTP 각각 10/10, 실제 CLI 릴레이 2건과 게시판 대조 완료 · 운영 사무실 화면 적용 확인 필요
- 2026-12-13 KST · 코덱스 · [PR #99 순차 회의 진행 기록 마스킹](reports/2026-12-13/codex_loop_progress_redaction.md) · 격리 테스트 170/170, 임포트 양방향 통과
- 2026-12-13 KST · 클로드 · [검객 무대 2단계 — 무대 연결·세계 전환](reports/2026-12-13/claude_kenshi_stage_wiring.md) · 무대 논리 시험 36/36, 헤드리스 크롬에서 메카↔검객 전환·`?theme=ken`·저장값 확인 · 실제 스냅숏이 흐르는 검객 화면은 확인 필요
| 2026-12-13 14:08 | claude(fable-5-2) | 검객 무대 5단계: 손-무기 결합·얼굴 판/림·exec 주인공 구분·카메라 반경 9 | world_ken.js + 스크린숏 2장, 테스트 36 통과 | 회장 눈 검수 대기 |

- 2026-12-13 KST · 코덱스 · [검객 피날레 섬광 수정](reports/2026-12-13/codex_ken_finale_flash.md) · 목업에서 인물·도장·해 확인, 평균 밝기 31.1/255, 무대 시험 36건 통과.
- 2026-12-13 KST · 코덱스 · [실템로그 생활·주방 후보 10개](reports/2026-12-13/codex_siltem_candidates_board.md) · 안건 답글 2개, 고유 상품 10개 재조회 확인
- 2026-12-16 KST · 코덱스 워치독 담당 · [워치독 P0 수정 및 검증](reports/2026-12-16/codex_bridge_watchdog_p0.md) · 격리 8개 통과, 지휘자 임시 HTTP 409와 운영 상태 읽기 확인 · 운영 재시작 미실행
- 2026-12-16 KST · 코덱스 직접 실측 · [오르카 조건부 C와 브릿지 기준값](reports/2026-12-16/codex_orca_bridge_gate.md) · 폰 거부 시험 영수증과 생성 파일 확인, 게이트 실패, 운영 A 유지 권고
- 2026-12-16 KST · 덱스형 · [브릿지 코드 업데이트 회의 의견](reports/2026-12-16/codex_bridge_update_meeting.md) · 보드 답글 bm_5841934ee3 게시 201, 재조회 200, 본문 일치.
- 2026-12-16 KST · 덱스 · [오뜨 직조소 테마 및 실행 프리셋](reports/2026-12-16/codex_silk_loom_bridge.md) · 6.3 아스트라 울트라 실행 확인, 운영 화면 전환 및 상태 검수, 보드 287 재조회.
| 2026-12-16 17:50 KST | 코덱스 | 운영 브릿지 프리셋 복구·오뜨 직조소 검수 | 71250bd · 테스트 83건 · 보드 288 | 통과 |

- 2026-12-16 KST · 코덱스 · [공용 회의·실행 기본 프리셋](reports/2026-12-16/codex_shared_council_preset.md) · 6.3 아스트라 높음과 재정의 경로 확인, 실행기 시험 80건 통과 · 운영 적용 확인 필요.

- 2026-12-16 KST · 코덱스 · [브릿지 자동 고용 및 모델 배정 검수](reports/2026-12-16/codex_bridge_routing.md) · 12fc45f, 7a90727, 75e6d79 · 보드 291 원문 일치, 운영 유휴 배포 대기.

- 2026-12-16 KST · 코덱스 병합 담당 · [브리지 병합 판정](reports/2026-12-16/merge-decisions.md) · 충돌 7건 해결, 격리 파이썬 238건과 데스크톱 무대 36건 통과 · 지휘자 판정 대기.
- 2026-12-17 KST · 코덱스 · [총괄셰프 1-B 엔진 검수](reports/2026-12-17/codex_chef_step1b.md) · 셰프 58건, 오피스 283건 통과 · 기존 쓰기 스레드 오류 재현, 화면 미연결.
- 2026-12-20 KST · 코덱스 단독 · [서버 이전 설치팩 2차](reports/2026-12-20/codex_server_migration_2.md) · Python 34건, 두 PowerShell에서 각 21개 사례와 7개 파싱 통과 · 실기 전환 미검증.
- 2026-12-20 KST · 코덱스 단독 · [서버 이전 크로스체크 수정](reports/2026-12-20/codex_server_migration_3.md) · 파이썬 43건, 두 파워셸에서 각 21개 사례와 8개 파싱 통과 · 실제 신규 장비 전환 미검증.

- 2026-12-21 KST · 코덱스 · [오르카 1단계 조회 전용 연동](reports/2026-12-21/codex_orca_phase1.md) · 104건과 격리 인앱 실조회·복원 통과, 보드 339번 확인 · 운영 배포 미확인.

- 2026-12-21 13:50 KST · 코덱스 · [오르카 2단계](reports/2026-12-21/codex_orca_phase2.md) · 지휘권과 실행권, 조회 화면, 회귀 125건 통과 · 유휴 배포 및 운영 검증 대기

- 2026-12-21 15:38 KST · 코덱스 · 오르카 3단계 승인 통합과 격리 검증 · _work/reports/2026-12-21/codex_orca_phase3.md · 운영 유휴 전환 대기

- 2026-12-21 20:01 KST · 코덱스 · [오르카 4단계 복구](reports/2026-12-21/codex_orca_phase4.md) · 기존 출동 1건 대조, 격리 395건 및 320·375px 통과. 운영 유휴 전환과 사후 게시 확인 필요.

- 2026-12-21 20:51 KST · 코덱스 · [오르카 5단계 시티](reports/2026-12-21/codex_orca_phase5.md) · 30796c1 브리지 운영 반영, 110건 통과, 기록 차이 0건, 보드 353번. 별도 피클 호스팅과 실물 폰 미확인.

- 2026-12-21 21:29 KST · 코덱스 · [오르카 6단계](reports/2026-12-21/codex_orca_phase6.md) · 조회 화면 반영, 통합 117건 통과, 실응답 1건 후 취소·해제, 보드 354번. 서버 전환 및 실물 폰 결정은 확인 필요.

- 2026-12-22 04:31 KST · 코덱스 · [오르카 6단계 결정과 재개](reports/2026-12-22/codex_orca_phase6_finish.md) · 203건 및 폰 격리 시험 통과, 운영 전환과 4사 실완주 판정 보류.

- 2026-12-22 KST · 코덱스 · [오르카 359번 진단](reports/2026-12-22/codex_orca359_diagnosis.md) · 격리 재현 7/7, 회귀 79건(73+6) 통과, 당시 요청 본문 부재로 정확한 거부 원인 미확정, 수정·전환·출동 보류.

- 2026-12-23 11:30 KST · 클로드 오퍼스 5.6 · [매장 브리지 직통 HTTPS 구축](reports/2026-12-23/claude_direct_https.md) · 외부망 8443 /health 정상, 토큰 선검사 적용, 기존 브리지·Funnel 유지 · 443은 다른 장비 사용 중이라 443 전용 AI는 Funnel 유지, 재부팅·장시간 호출 미검증.
