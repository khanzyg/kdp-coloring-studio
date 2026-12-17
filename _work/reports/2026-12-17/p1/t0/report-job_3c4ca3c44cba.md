읽은 스킬 — astra-playbook, threejs-scene-setup, gsap-core, pixelfx, game-feel, design-taste-frontend, verification-before-completion. 코덱스 단독 수행. 요청 모델은 지피티 6.3 아스트라, 실제 세부 모델과 추론 강도는 미확인.

# P1 계약·복구 3차 승계 · t0 · 2026-12-17 KST

**t0 통과.** 코드·설정 8개와 보고서·검증 자료 18개 모두 원본과 SHA-256이 일치했다. 누락 0개, 불일치 0개. P1 종결은 후속 검수 대기 중이다.

- 기준은 [정본 명세](../../../../../docs/03-plans/2026-12-17-uiux-master-spec.md) §2, §5-2·5-3, §6, §7 P1-S1~S4, §8이다.
- 저장소 기준 원본은 `_work/chef/jobs/job_e706ba9248a7/worktrees/shared/`, 대상은 `_work/chef/jobs/job_3c4ca3c44cba/worktrees/shared/`이다.
- S1 진단, S2 초기화, S3 재작업본, S4 톡 관련 파일과 t0·t1·t2·t3·t3fix·t4·r1·r3 전체를 이관했다. [직전 t0 원문](report-job_e706ba9248a7.md)은 새 보고서와 경로가 겹쳐 파일명만 구분했다. 새 보고서는 이관 수량에서 제외했다.
- threejs와 gsap은 설치된 세부 스킬을 참고했다. 기존 렌더러·모션·효과·스타일을 유지하고 구현을 추가하지 않았다. `chef.css`, `chef.js`, t5·t5fix·r2·r4는 이관에서 제외했다.
- 8765·8770 서버 제어, 푸시, 설치, three 교체, `world3d.js` 수정은 수행하지 않았다.

## 이번 작업 트리에서 확인한 내용

| 항목 | 확인 방법과 결과 | 판정 |
|---|---|---|
| 원본 일치 | 코덱스가 복사 후 양쪽 파일을 다시 읽어 SHA-256 대조, 26/26 일치 | 통과 |
| S3 재작업본 | [t3fix](../t3fix/report.md) 기재 해시와 JSON·CSS·검증 스크립트 3/3 일치 | 통과 |
| 자바스크립트 | `ai-office-mini/` 아래 `webgl-diag.js`, `v5.js`, `talk-schema.js` 각각 `node --check` 종료 코드 0 | 통과 |
| 파이썬 | `app.py`와 `scripts/office_board.py`를 실행 없이 `ast.parse`로 구문 검사 | 통과 |
| JSON | `python -B -X utf8 -c`에서 `json.load` 성공, primitive·semantic·component 계층 확인 | 통과 |
| 3계층 | component 11개 그룹만 직렬화해 `rg --no-config -i primitive` 검색, 일치 0건(종료 코드 1). semantic 참조 52회, 색상 hex 리터럴 0건 | 통과 |
| CSS | 주석을 제거하고 선언명 중복을 제외해 `--tone-*` 6종과 `--id-*` 6종 확인 | 통과 |
| 기존 교차검수 | [r1](../r1/review.json)과 [r3](../r3/review.json)의 verdict가 각각 pass임을 확인 | 기록 승계 |

## 미확인 항목과 인계

- 이전 [t1 보고서](../t1/report.md)의 진입점은 `ai-office-mini/index.html` 일반 사무실 또는 총괄셰프 상단 진단 버튼이다. [진입 화면](../t1/entry-390.png), [진단 패널](../t1/panel-390.png), [WebGL 비활성 화면](../t1/webgl-disabled-390.png)은 이전 PC 크롬 390×844 증거다.
- 이번에는 화면 실행, 아이폰 오류 전문·재진입 20회·탭 왕복 30회, 390/1440 레이아웃·대비, 톡 병합 및 실서버 연동을 재검증하지 않았다.
- t5f에서 원본 S5의 숨김 탭 폴링을 수정한다. r2에서 S3 재작업본을, r4에서 S5 수정본을 재검수한 뒤 P1 종결 여부를 판단한다.

## SHA-256 대조표

코드·설정 경로는 각 작업 트리 기준이다. 보고서와 검증 자료 경로는 각각 `_work/reports/2026-12-17/p1/`을 생략했다.

| 원본 경로 | 대상 경로 | 원본 SHA-256 | 대상 SHA-256 | 판정 |
|---|---|---|---|---|
| `ai-office-mini/webgl-diag.js` | `ai-office-mini/webgl-diag.js` | `3089bb023017668f14e5821b07d1923a86616970eb176ecc13e4704b5fb995d0` | `3089bb023017668f14e5821b07d1923a86616970eb176ecc13e4704b5fb995d0` | 일치 |
| `ai-office-mini/index.html` | `ai-office-mini/index.html` | `72d490fcdefaf6eebe5ef2a4367ae62e69a9fc2e7e635823e432bf5b9e0fd269` | `72d490fcdefaf6eebe5ef2a4367ae62e69a9fc2e7e635823e432bf5b9e0fd269` | 일치 |
| `ai-office-mini/v5.js` | `ai-office-mini/v5.js` | `1a1a52029243e71d26587665ed44ab87510402dfa85c864f41c2e21cb1ec9cc0` | `1a1a52029243e71d26587665ed44ab87510402dfa85c864f41c2e21cb1ec9cc0` | 일치 |
| `ai-office-mini/talk-schema.js` | `ai-office-mini/talk-schema.js` | `b03ec1665b53e1ac5bde5e16f9300669b023aa07e2c8f2460357072dfc123d49` | `b03ec1665b53e1ac5bde5e16f9300669b023aa07e2c8f2460357072dfc123d49` | 일치 |
| `ai-office-mini/app.py` | `ai-office-mini/app.py` | `cfc9523b2c0c4fa707c555739a9b0f5987041ed28affe82f14c70e9a03b72b37` | `cfc9523b2c0c4fa707c555739a9b0f5987041ed28affe82f14c70e9a03b72b37` | 일치 |
| `ai-office-mini/design-tokens.json` | `ai-office-mini/design-tokens.json` | `887bdab02194858ded28351cfa3e2bc1afdf78ffe804e78e2a7ee76decebebe2` | `887bdab02194858ded28351cfa3e2bc1afdf78ffe804e78e2a7ee76decebebe2` | 일치 |
| `ai-office-mini/tokens.css` | `ai-office-mini/tokens.css` | `3949113d37acbda7d951e2f3340d98e3579d68ecd16f2c54453495f3f932fe32` | `3949113d37acbda7d951e2f3340d98e3579d68ecd16f2c54453495f3f932fe32` | 일치 |
| `scripts/office_board.py` | `scripts/office_board.py` | `33bcbaf60f15b52984ff0622e4f4f84462ec29a9087a731c4b147848f9f9009a` | `33bcbaf60f15b52984ff0622e4f4f84462ec29a9087a731c4b147848f9f9009a` | 일치 |
| `t0/report-job_41c91d524952.md` | `t0/report-job_41c91d524952.md` | `d00444a29bd90dda0cbc7e24a11ed7463b373f807ea4e1047eeaaa90c86fa010` | `d00444a29bd90dda0cbc7e24a11ed7463b373f807ea4e1047eeaaa90c86fa010` | 일치 |
| `t0/report-job_53506ec5fbee.md` | `t0/report-job_53506ec5fbee.md` | `a5e983b00c1d7fda54e6104b1eddf2452f69429b29d8f5f85e2f83b59a0527db` | `a5e983b00c1d7fda54e6104b1eddf2452f69429b29d8f5f85e2f83b59a0527db` | 일치 |
| `t0/report.md` | `t0/report-job_e706ba9248a7.md` | `ee54c486af85937628548cf018341b41001222248ba8b016947cc3bc0d38f53f` | `ee54c486af85937628548cf018341b41001222248ba8b016947cc3bc0d38f53f` | 일치 |
| `t1/entry-390.png` | `t1/entry-390.png` | `2785e7b69cb93e344312367b37163270e0ccf2713303e35896891b7f2a415831` | `2785e7b69cb93e344312367b37163270e0ccf2713303e35896891b7f2a415831` | 일치 |
| `t1/panel-390.png` | `t1/panel-390.png` | `80f59a31a7c5c9e963b1f9d203f7b7bc585a5eef949be5a6241c81c028f2e6b5` | `80f59a31a7c5c9e963b1f9d203f7b7bc585a5eef949be5a6241c81c028f2e6b5` | 일치 |
| `t1/report.md` | `t1/report.md` | `9f9eeec8960fd97933766de57e27518b9a30e8875040cb01c543b392ddefb457` | `9f9eeec8960fd97933766de57e27518b9a30e8875040cb01c543b392ddefb457` | 일치 |
| `t1/webgl-disabled-390.png` | `t1/webgl-disabled-390.png` | `7a5329f145e718ebfd52a3234c24d78f0ca4ac702129c3944543a856e516c777` | `7a5329f145e718ebfd52a3234c24d78f0ca4ac702129c3944543a856e516c777` | 일치 |
| `t2/report.md` | `t2/report.md` | `64cb11d18914bf95ef82f3c91a50ab45a28abaddf9cdd953ace15538a31383f9` | `64cb11d18914bf95ef82f3c91a50ab45a28abaddf9cdd953ace15538a31383f9` | 일치 |
| `t3/report.md` | `t3/report.md` | `5fc178e783f1f3f1394ea36f6a1d310e566888732ca14586114eab4c79faf548` | `5fc178e783f1f3f1394ea36f6a1d310e566888732ca14586114eab4c79faf548` | 일치 |
| `t3/verify_tokens.py` | `t3/verify_tokens.py` | `6c2d2e2081167f00c4eecc1718bad0830c76062120de66f946978a30b9e6f24d` | `6c2d2e2081167f00c4eecc1718bad0830c76062120de66f946978a30b9e6f24d` | 일치 |
| `t3fix/report.md` | `t3fix/report.md` | `6c0f7fc9649b0f7971def73faf87489433d07695774a690978b8df603a5abfc3` | `6c0f7fc9649b0f7971def73faf87489433d07695774a690978b8df603a5abfc3` | 일치 |
| `t4/report.md` | `t4/report.md` | `7bbf50d8e7bed969868e61a2180d7abc88c7890740a24116fbab4d3317a334b9` | `7bbf50d8e7bed969868e61a2180d7abc88c7890740a24116fbab4d3317a334b9` | 일치 |
| `t4/verify_proxy.py` | `t4/verify_proxy.py` | `17aee05d6c54751d08868b4fce8acd11c71ad2e4b1321101ef05d49e1ab5276f` | `17aee05d6c54751d08868b4fce8acd11c71ad2e4b1321101ef05d49e1ab5276f` | 일치 |
| `t4/verify_talk.cjs` | `t4/verify_talk.cjs` | `5e2a158eddbb14cba48e415d9b361fd2a637b56c2c4b7ed60d8a54a486138070` | `5e2a158eddbb14cba48e415d9b361fd2a637b56c2c4b7ed60d8a54a486138070` | 일치 |
| `r1/report.md` | `r1/report.md` | `2e672eaf58bb6277e507a344ebccc54bc71f129cddb3f48e5fab18de5c3d8efc` | `2e672eaf58bb6277e507a344ebccc54bc71f129cddb3f48e5fab18de5c3d8efc` | 일치 |
| `r1/review.json` | `r1/review.json` | `d24d70f61e54c1f95ce1576b987f4bdae8ef816eb42d45614c10c8b54b0d1c1d` | `d24d70f61e54c1f95ce1576b987f4bdae8ef816eb42d45614c10c8b54b0d1c1d` | 일치 |
| `r3/report.md` | `r3/report.md` | `aa2474befbb71bcb39681d1b45655c74f5f6db79c86b1f11559c230fe3dabdee` | `aa2474befbb71bcb39681d1b45655c74f5f6db79c86b1f11559c230fe3dabdee` | 일치 |
| `r3/review.json` | `r3/review.json` | `ba214b6a543e573ac1ba7b8f266f30a068e4090293c7387fbb479586e874f01d` | `ba214b6a543e573ac1ba7b8f266f30a068e4090293c7387fbb479586e874f01d` | 일치 |
