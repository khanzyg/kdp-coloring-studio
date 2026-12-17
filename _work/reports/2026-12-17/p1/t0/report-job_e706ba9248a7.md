읽은 스킬 — astra-playbook, threejs-scene-setup, gsap-core, pixelfx, game-feel, design-taste-frontend, verification-before-completion. 담당 코덱스 1명. 요청 모델은 지피티 6.3 아스트라, 실제 세부 모델과 추론 강도는 미확인.

# P1 계약·복구 2차 승계 기록 · t0 · 2026-12-17 KST

**t0 이관 통과.** 코드 8개와 보고서·검증 자료 18개 모두 원본과 일치했다. 누락 0개. P1 종결 판정은 남아 있다.

- 기준은 [정본 명세](../../../../../docs/03-plans/2026-12-17-uiux-master-spec.md) §2, §5, §6, §7 P1-S1~S5, §8이다. 이번 작업은 구현 변경 없이 파일을 승계했다.
- 원본은 저장소 기준 `_work/chef/jobs/job_41c91d524952/worktrees/shared/`이다. 차선 작업본을 섞지 않았다. 대상은 `_work/chef/jobs/job_e706ba9248a7/worktrees/shared/`이다.
- S1 진단, S2 초기화, S4 톡, S5 셰프와 t0·t1·t2·t4·t5·r1 폴더 전체를 복사했다. [t4 보고서](../t4/report.md)의 보드 프록시 수정 기록 및 SHA-256과 대조해 `app.py`도 포함했다.
- 기존 t0 본문은 [직전 작업 보고서](report-job_41c91d524952.md)로 보존했다. [최초 승계 기록](report-job_53506ec5fbee.md)도 포함했다. 새 보고서는 해시 비교 대상에서 제외했다.
- 포괄적 완료 조건과 충돌하는 항목은 세부 지시 ①·④와 쓰기 범위를 따랐다. S3의 `design-tokens.json`·`tokens.css`와 t3·t3fix·r2 폴더는 이관하지 않았다. 해당 JSON 파싱과 3계층 검증도 이번 판정에 포함하지 않았다.

## 이번 작업 트리에서 코덱스가 직접 확인한 결과

| 검사 | 관측값 | 판정 |
|---|---|---|
| 원본과 저장본의 SHA-256 별도 계산 | 26개 중 26개 일치 | 통과 |
| Node.js v24.19.0 `node --check` | webgl-diag.js, v5.js, talk-schema.js, chef.js 모두 종료 코드 0 | 통과 |
| 파이썬 `ast.parse` | app.py, scripts/office_board.py 두 파일 구문 정상. 서버 모듈 실행 없음 | 통과 |
| JSON 파싱 | 이관 대상 JSON 1개인 [r1/review.json](../r1/review.json) 파싱 성공. 기존 S1·S2 판정 `pass` 확인 | 통과 |
| chef.css 색상 | 전체 파일에서 # 뒤 3~8자리 16진 색상 리터럴 0건 | 통과 |
| index.html 변경 | 1815행 `<div id="webgl-diag"></div>`, 5157행 `<script src="webgl-diag.js"></script>` 각 1줄 추가. 5158행 v5.js 로드. 다른 차이 없음 | 통과 |
| `node _work/reports/2026-12-17/p1/t4/verify_talk.cjs` | 합성 입력 100건, 병합 92건, 중복 0건, 정렬 역전 0건, 시각 불일치 2건, 신뢰하지 않는 글 24건. 종료 코드 0 | 통과 |

복사 전 원본 HTML에서 위 두 줄만 메모리에서 제외한 바이트열이 대상의 기존 HTML과 같았다. 복사 후 같은 방식으로 복원한 SHA-256도 이관 전 값 `d6f4b58ce2e4b2124c0de54ccbb59f3eb4f0723fe02f5f139f368f8e9e4e4969`와 일치했다.

## 파일별 SHA-256

모든 경로는 각 작업 트리 기준이다. 대상의 동일 표기는 원본과 상대 경로가 같다는 뜻이다.

| 원본 | 대상 | 원본 SHA-256 | 대상 SHA-256 | 판정 |
|---|---|---|---|---|
| `ai-office-mini/webgl-diag.js` | 동일 | `3089bb023017668f14e5821b07d1923a86616970eb176ecc13e4704b5fb995d0` | `3089bb023017668f14e5821b07d1923a86616970eb176ecc13e4704b5fb995d0` | 일치 |
| `ai-office-mini/index.html` | 동일 | `72d490fcdefaf6eebe5ef2a4367ae62e69a9fc2e7e635823e432bf5b9e0fd269` | `72d490fcdefaf6eebe5ef2a4367ae62e69a9fc2e7e635823e432bf5b9e0fd269` | 일치 |
| `ai-office-mini/v5.js` | 동일 | `1a1a52029243e71d26587665ed44ab87510402dfa85c864f41c2e21cb1ec9cc0` | `1a1a52029243e71d26587665ed44ab87510402dfa85c864f41c2e21cb1ec9cc0` | 일치 |
| `ai-office-mini/talk-schema.js` | 동일 | `b03ec1665b53e1ac5bde5e16f9300669b023aa07e2c8f2460357072dfc123d49` | `b03ec1665b53e1ac5bde5e16f9300669b023aa07e2c8f2460357072dfc123d49` | 일치 |
| `ai-office-mini/app.py` | 동일 | `cfc9523b2c0c4fa707c555739a9b0f5987041ed28affe82f14c70e9a03b72b37` | `cfc9523b2c0c4fa707c555739a9b0f5987041ed28affe82f14c70e9a03b72b37` | 일치 |
| `ai-office-mini/chef.css` | 동일 | `8a910e7bf7c895423c0f3595e8530550a220f4f74315292b20a91dc3038a0653` | `8a910e7bf7c895423c0f3595e8530550a220f4f74315292b20a91dc3038a0653` | 일치 |
| `ai-office-mini/chef.js` | 동일 | `04ee1eccc50085c7e5ea1998acb9ffe10b5c3cb8b84f5932ac1d72d1c7c41f9f` | `04ee1eccc50085c7e5ea1998acb9ffe10b5c3cb8b84f5932ac1d72d1c7c41f9f` | 일치 |
| `scripts/office_board.py` | 동일 | `33bcbaf60f15b52984ff0622e4f4f84462ec29a9087a731c4b147848f9f9009a` | `33bcbaf60f15b52984ff0622e4f4f84462ec29a9087a731c4b147848f9f9009a` | 일치 |
| `_work/reports/2026-12-17/p1/t0/report-job_53506ec5fbee.md` | 동일 | `a5e983b00c1d7fda54e6104b1eddf2452f69429b29d8f5f85e2f83b59a0527db` | `a5e983b00c1d7fda54e6104b1eddf2452f69429b29d8f5f85e2f83b59a0527db` | 일치 |
| `_work/reports/2026-12-17/p1/t0/report.md` | `_work/reports/2026-12-17/p1/t0/report-job_41c91d524952.md` | `d00444a29bd90dda0cbc7e24a11ed7463b373f807ea4e1047eeaaa90c86fa010` | `d00444a29bd90dda0cbc7e24a11ed7463b373f807ea4e1047eeaaa90c86fa010` | 일치 |
| `_work/reports/2026-12-17/p1/t1/entry-390.png` | 동일 | `2785e7b69cb93e344312367b37163270e0ccf2713303e35896891b7f2a415831` | `2785e7b69cb93e344312367b37163270e0ccf2713303e35896891b7f2a415831` | 일치 |
| `_work/reports/2026-12-17/p1/t1/panel-390.png` | 동일 | `80f59a31a7c5c9e963b1f9d203f7b7bc585a5eef949be5a6241c81c028f2e6b5` | `80f59a31a7c5c9e963b1f9d203f7b7bc585a5eef949be5a6241c81c028f2e6b5` | 일치 |
| `_work/reports/2026-12-17/p1/t1/report.md` | 동일 | `9f9eeec8960fd97933766de57e27518b9a30e8875040cb01c543b392ddefb457` | `9f9eeec8960fd97933766de57e27518b9a30e8875040cb01c543b392ddefb457` | 일치 |
| `_work/reports/2026-12-17/p1/t1/webgl-disabled-390.png` | 동일 | `7a5329f145e718ebfd52a3234c24d78f0ca4ac702129c3944543a856e516c777` | `7a5329f145e718ebfd52a3234c24d78f0ca4ac702129c3944543a856e516c777` | 일치 |
| `_work/reports/2026-12-17/p1/t2/report.md` | 동일 | `64cb11d18914bf95ef82f3c91a50ab45a28abaddf9cdd953ace15538a31383f9` | `64cb11d18914bf95ef82f3c91a50ab45a28abaddf9cdd953ace15538a31383f9` | 일치 |
| `_work/reports/2026-12-17/p1/t4/report.md` | 동일 | `7bbf50d8e7bed969868e61a2180d7abc88c7890740a24116fbab4d3317a334b9` | `7bbf50d8e7bed969868e61a2180d7abc88c7890740a24116fbab4d3317a334b9` | 일치 |
| `_work/reports/2026-12-17/p1/t4/verify_proxy.py` | 동일 | `17aee05d6c54751d08868b4fce8acd11c71ad2e4b1321101ef05d49e1ab5276f` | `17aee05d6c54751d08868b4fce8acd11c71ad2e4b1321101ef05d49e1ab5276f` | 일치 |
| `_work/reports/2026-12-17/p1/t4/verify_talk.cjs` | 동일 | `5e2a158eddbb14cba48e415d9b361fd2a637b56c2c4b7ed60d8a54a486138070` | `5e2a158eddbb14cba48e415d9b361fd2a637b56c2c4b7ed60d8a54a486138070` | 일치 |
| `_work/reports/2026-12-17/p1/t5/1440.png` | 동일 | `216219f55061536363a86a33edda83afe9ce8908f4bd466d33e5c383503e0804` | `216219f55061536363a86a33edda83afe9ce8908f4bd466d33e5c383503e0804` | 일치 |
| `_work/reports/2026-12-17/p1/t5/390-sheet.png` | 동일 | `6b83d476cf787b8b9a82e9180c1cd759837c79d9639b3b49e00db133d454d038` | `6b83d476cf787b8b9a82e9180c1cd759837c79d9639b3b49e00db133d454d038` | 일치 |
| `_work/reports/2026-12-17/p1/t5/390.png` | 동일 | `be6c7007d8b8822ddc4c7f743d5d6d7705cad028d971e126064f177b0a6cf663` | `be6c7007d8b8822ddc4c7f743d5d6d7705cad028d971e126064f177b0a6cf663` | 일치 |
| `_work/reports/2026-12-17/p1/t5/768.png` | 동일 | `8b9cf68cf8396194fcd429d769a25d74d0d0826d7499d2ab29da92b5c6c4c1d9` | `8b9cf68cf8396194fcd429d769a25d74d0d0826d7499d2ab29da92b5c6c4c1d9` | 일치 |
| `_work/reports/2026-12-17/p1/t5/report.md` | 동일 | `e1bce65de1fc7b538c3aa48c50e3cb9663b588a0913aa7e78e0d2a4828a4c8dd` | `e1bce65de1fc7b538c3aa48c50e3cb9663b588a0913aa7e78e0d2a4828a4c8dd` | 일치 |
| `_work/reports/2026-12-17/p1/t5/verify_chef.mjs` | 동일 | `7a70edcdc6feadc2ae12fe4d88cd9b60a54879825a37eff7146b4bbeab505ad8` | `7a70edcdc6feadc2ae12fe4d88cd9b60a54879825a37eff7146b4bbeab505ad8` | 일치 |
| `_work/reports/2026-12-17/p1/r1/report.md` | 동일 | `2e672eaf58bb6277e507a344ebccc54bc71f129cddb3f48e5fab18de5c3d8efc` | `2e672eaf58bb6277e507a344ebccc54bc71f129cddb3f48e5fab18de5c3d8efc` | 일치 |
| `_work/reports/2026-12-17/p1/r1/review.json` | 동일 | `d24d70f61e54c1f95ce1576b987f4bdae8ef816eb42d45614c10c8b54b0d1c1d` | `d24d70f61e54c1f95ce1576b987f4bdae8ef816eb42d45614c10c8b54b0d1c1d` | 일치 |

## 화면 근거와 남은 확인

- [인앱 진입 파일](../../../../../ai-office-mini/index.html)에서 일반 사무실 또는 총괄셰프 상단의 진단을 연다. 이전 작업의 [진입 화면](../t1/entry-390.png), [진단 패널](../t1/panel-390.png), [셰프 390px](../t5/390.png), [셰프 1440px](../t5/1440.png)을 승계했다. 이번 작업에서 새로 촬영하거나 화면을 재실행하지 않았다.
- 단일 이름 threejs·gsap이 없어 설치된 threejs-scene-setup·gsap-core의 관련 절을 참조했다. v5.js 631~633행의 컨텍스트 해제 순서와 chef.css 1405행의 동작 줄이기 분기를 확인했다. 효과나 의존성은 추가하지 않았다.
- [기존 r1 보고서](../r1/report.md)의 통과 범위는 S1·S2 코드와 PC 검사다. 아이폰 오류 전문, 재진입 20회, 탭 왕복 30회와 단일 컨텍스트 유지, 실제 서버 쓰기, 새 토큰 적용 후 화면·대비·넘침은 이번에 확인하지 않았다.
- 8765·8770 재시작·종료, 설치, 푸시, 커밋, three 교체, world3d.js 수정은 하지 않았다. 범위 밖 장부와 공용 기억에도 쓰지 않았다.

## 다음 순서

1. t3f 담당자가 직전 원본에서 S3를 읽고 §5-2에 따라 컴포넌트가 의미 토큰을 통해서만 기본값을 참조하도록 수정한다. chef.css 1행이 tokens.css를 가져온다.
2. r2 담당자가 수정본의 참조 단계와 화면을 다시 검수한다. 직전 반려는 이번 이관으로 해소되지 않는다.
3. r3·r4 검수 결과와 남은 실기기 증거를 확인한 뒤 총괄이 P1 종결을 판단한다.
