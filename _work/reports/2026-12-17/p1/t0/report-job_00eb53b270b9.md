읽은 스킬 — astra-playbook, threejs-scene-setup, gsap-core, pixelfx, game-feel, design-taste-frontend, verification-before-completion. 요청 모델은 지피티 6.3 아스트라. 실제 세부 모델과 추론 강도는 미확인.

# P1 계약·복구 5차 승계 · t0 · 2026-12-17 KST

**t0 통과.** 코드·설정 8개와 보고서·검증 자료 23개를 이관했다. 원본과 SHA-256이 31/31 일치했다. P1은 R4-6 수정과 재검수 대기 중이다.

## 출처와 범위

- [정본 명세](../../../../../docs/03-plans/2026-12-17-uiux-master-spec.md) §2-2·2-3, §5-2·5-3, §6-1·6-4, §7 P1-S1~S4, §8을 기준으로 삼았다. 두 작업 트리의 명세 해시가 같다.
- 원본은 `_work/chef/jobs/job_2ecbd5b048b4/worktrees/shared/`, 대상은 `_work/chef/jobs/job_00eb53b270b9/worktrees/shared/`이다.
- 코덱스가 S1 진단, S2 초기화, S3 재작업본(t3f), S4 톡 계약을 승계했다. 기존 [4차 보고서](report-job_2ecbd5b048b4.md)는 이번 보고서와 경로가 겹쳐 사본 이름만 바꿨다. 새 보고서는 31개에서 제외했다.
- 전역 스킬에 threejs·gsap 단독 항목이 없어 threejs-scene-setup·gsap-core의 관련 지침을 참고했다. 렌더링·모션·효과·디자인을 변경하지 않았다.

## 대상에서 다시 실행한 검사

| 검사 | 결과 |
|---|---|
| Node.js v24.19.0 `node --check` | webgl-diag.js, v5.js, talk-schema.js 모두 종료 코드 0 |
| 파이썬 3.12.10 `python -B -X utf8 -c` | design-tokens.json 파싱 성공. primitive, semantic, component 모두 존재 |
| 파이썬 `compile` | app.py, scripts/office_board.py 구문 통과. 모듈 실행 없음 |
| [토큰 검사기](../t3/verify_tokens.py) | 종료 코드 0. 구조 오류 0건, 값 292쌍과 참조 경로 52쌍 검증. JSON·CSS 각각 컴포넌트 참조 52건 모두 semantic 경유, primitive 직접 참조 0건, 리터럴 32건 |
| 정본 §5-3 대조 | CSS 주석을 제외하고 `--tone-idle`, `--tone-running`, `--tone-reviewing`, `--tone-done`, `--tone-failed`, `--tone-approval`의 값을 확인했다. 기본 다크·명시 라이트·자동 라이트 18/18, JSON 다크·라이트 12/12 일치 |
| 이전 증거 확인 | 코드·설정 8개가 4차 대조표와 일치했다. [r1](../r1/review.json)·[r2](../r2/review.json)·[r3](../r3/review.json)의 기존 판정은 모두 `pass`다. S3 두 파일의 해시가 [r2 보고서](../r2/report.md)와 일치했다. |

## SHA-256 대조표

경로는 각 작업 트리 기준이다. 보고서 폴더는 `_work/reports/2026-12-17/p1/`을 생략했다. 대상 경로가 같으면 동일로 표시했다.

| 원본 경로 | 대상 경로 | 원본 SHA-256 | 대상 SHA-256 | 판정 |
|---|---|---|---|---|
| `ai-office-mini/webgl-diag.js` | 동일 | `3089bb023017668f14e5821b07d1923a86616970eb176ecc13e4704b5fb995d0` | `3089bb023017668f14e5821b07d1923a86616970eb176ecc13e4704b5fb995d0` | 일치 |
| `ai-office-mini/index.html` | 동일 | `72d490fcdefaf6eebe5ef2a4367ae62e69a9fc2e7e635823e432bf5b9e0fd269` | `72d490fcdefaf6eebe5ef2a4367ae62e69a9fc2e7e635823e432bf5b9e0fd269` | 일치 |
| `ai-office-mini/v5.js` | 동일 | `1a1a52029243e71d26587665ed44ab87510402dfa85c864f41c2e21cb1ec9cc0` | `1a1a52029243e71d26587665ed44ab87510402dfa85c864f41c2e21cb1ec9cc0` | 일치 |
| `ai-office-mini/talk-schema.js` | 동일 | `b03ec1665b53e1ac5bde5e16f9300669b023aa07e2c8f2460357072dfc123d49` | `b03ec1665b53e1ac5bde5e16f9300669b023aa07e2c8f2460357072dfc123d49` | 일치 |
| `ai-office-mini/app.py` | 동일 | `cfc9523b2c0c4fa707c555739a9b0f5987041ed28affe82f14c70e9a03b72b37` | `cfc9523b2c0c4fa707c555739a9b0f5987041ed28affe82f14c70e9a03b72b37` | 일치 |
| `ai-office-mini/design-tokens.json` | 동일 | `887bdab02194858ded28351cfa3e2bc1afdf78ffe804e78e2a7ee76decebebe2` | `887bdab02194858ded28351cfa3e2bc1afdf78ffe804e78e2a7ee76decebebe2` | 일치 |
| `ai-office-mini/tokens.css` | 동일 | `3949113d37acbda7d951e2f3340d98e3579d68ecd16f2c54453495f3f932fe32` | `3949113d37acbda7d951e2f3340d98e3579d68ecd16f2c54453495f3f932fe32` | 일치 |
| `scripts/office_board.py` | 동일 | `33bcbaf60f15b52984ff0622e4f4f84462ec29a9087a731c4b147848f9f9009a` | `33bcbaf60f15b52984ff0622e4f4f84462ec29a9087a731c4b147848f9f9009a` | 일치 |
| `t0/report-job_3c4ca3c44cba.md` | 동일 | `fc96eddfb6fb8283715fc452a64d6a53357d4a4d6f016a1fdd5d0fa1e562f318` | `fc96eddfb6fb8283715fc452a64d6a53357d4a4d6f016a1fdd5d0fa1e562f318` | 일치 |
| `t0/report-job_41c91d524952.md` | 동일 | `d00444a29bd90dda0cbc7e24a11ed7463b373f807ea4e1047eeaaa90c86fa010` | `d00444a29bd90dda0cbc7e24a11ed7463b373f807ea4e1047eeaaa90c86fa010` | 일치 |
| `t0/report-job_53506ec5fbee.md` | 동일 | `a5e983b00c1d7fda54e6104b1eddf2452f69429b29d8f5f85e2f83b59a0527db` | `a5e983b00c1d7fda54e6104b1eddf2452f69429b29d8f5f85e2f83b59a0527db` | 일치 |
| `t0/report-job_e706ba9248a7.md` | 동일 | `ee54c486af85937628548cf018341b41001222248ba8b016947cc3bc0d38f53f` | `ee54c486af85937628548cf018341b41001222248ba8b016947cc3bc0d38f53f` | 일치 |
| `t0/report.md` | `t0/report-job_2ecbd5b048b4.md` | `39c815490bfeeef51c00f0ad3585482b329105f10fbdecd2084d5a04564a137c` | `39c815490bfeeef51c00f0ad3585482b329105f10fbdecd2084d5a04564a137c` | 일치 |
| `t1/entry-390.png` | 동일 | `2785e7b69cb93e344312367b37163270e0ccf2713303e35896891b7f2a415831` | `2785e7b69cb93e344312367b37163270e0ccf2713303e35896891b7f2a415831` | 일치 |
| `t1/panel-390.png` | 동일 | `80f59a31a7c5c9e963b1f9d203f7b7bc585a5eef949be5a6241c81c028f2e6b5` | `80f59a31a7c5c9e963b1f9d203f7b7bc585a5eef949be5a6241c81c028f2e6b5` | 일치 |
| `t1/report.md` | 동일 | `9f9eeec8960fd97933766de57e27518b9a30e8875040cb01c543b392ddefb457` | `9f9eeec8960fd97933766de57e27518b9a30e8875040cb01c543b392ddefb457` | 일치 |
| `t1/webgl-disabled-390.png` | 동일 | `7a5329f145e718ebfd52a3234c24d78f0ca4ac702129c3944543a856e516c777` | `7a5329f145e718ebfd52a3234c24d78f0ca4ac702129c3944543a856e516c777` | 일치 |
| `t2/report.md` | 동일 | `64cb11d18914bf95ef82f3c91a50ab45a28abaddf9cdd953ace15538a31383f9` | `64cb11d18914bf95ef82f3c91a50ab45a28abaddf9cdd953ace15538a31383f9` | 일치 |
| `t3/report.md` | 동일 | `5fc178e783f1f3f1394ea36f6a1d310e566888732ca14586114eab4c79faf548` | `5fc178e783f1f3f1394ea36f6a1d310e566888732ca14586114eab4c79faf548` | 일치 |
| `t3/verify_tokens.py` | 동일 | `6c2d2e2081167f00c4eecc1718bad0830c76062120de66f946978a30b9e6f24d` | `6c2d2e2081167f00c4eecc1718bad0830c76062120de66f946978a30b9e6f24d` | 일치 |
| `t3fix/report.md` | 동일 | `6c0f7fc9649b0f7971def73faf87489433d07695774a690978b8df603a5abfc3` | `6c0f7fc9649b0f7971def73faf87489433d07695774a690978b8df603a5abfc3` | 일치 |
| `t4/report.md` | 동일 | `7bbf50d8e7bed969868e61a2180d7abc88c7890740a24116fbab4d3317a334b9` | `7bbf50d8e7bed969868e61a2180d7abc88c7890740a24116fbab4d3317a334b9` | 일치 |
| `t4/verify_proxy.py` | 동일 | `17aee05d6c54751d08868b4fce8acd11c71ad2e4b1321101ef05d49e1ab5276f` | `17aee05d6c54751d08868b4fce8acd11c71ad2e4b1321101ef05d49e1ab5276f` | 일치 |
| `t4/verify_talk.cjs` | 동일 | `5e2a158eddbb14cba48e415d9b361fd2a637b56c2c4b7ed60d8a54a486138070` | `5e2a158eddbb14cba48e415d9b361fd2a637b56c2c4b7ed60d8a54a486138070` | 일치 |
| `r1/report.md` | 동일 | `2e672eaf58bb6277e507a344ebccc54bc71f129cddb3f48e5fab18de5c3d8efc` | `2e672eaf58bb6277e507a344ebccc54bc71f129cddb3f48e5fab18de5c3d8efc` | 일치 |
| `r1/review.json` | 동일 | `d24d70f61e54c1f95ce1576b987f4bdae8ef816eb42d45614c10c8b54b0d1c1d` | `d24d70f61e54c1f95ce1576b987f4bdae8ef816eb42d45614c10c8b54b0d1c1d` | 일치 |
| `r2/report.md` | 동일 | `5af4a4f6100788c2c89d4444d5e35740df7aa0f10b48bf8e4168e466a296e82a` | `5af4a4f6100788c2c89d4444d5e35740df7aa0f10b48bf8e4168e466a296e82a` | 일치 |
| `r2/review.json` | 동일 | `aa30d69e9cdb7a6144a7bd656c4e4c3e3d5d7d929a63baa600e401dca58c51c9` | `aa30d69e9cdb7a6144a7bd656c4e4c3e3d5d7d929a63baa600e401dca58c51c9` | 일치 |
| `r3/report.md` | 동일 | `aa2474befbb71bcb39681d1b45655c74f5f6db79c86b1f11559c230fe3dabdee` | `aa2474befbb71bcb39681d1b45655c74f5f6db79c86b1f11559c230fe3dabdee` | 일치 |
| `r3/review.json` | 동일 | `ba214b6a543e573ac1ba7b8f266f30a068e4090293c7387fbb479586e874f01d` | `ba214b6a543e573ac1ba7b8f266f30a068e4090293c7387fbb479586e874f01d` | 일치 |
| `t5g/report.md` | 동일 | `a94df1dd59244ce3c0a9e9619b7f2ab00c233c48e6384fecf70023f1249bd4f1` | `a94df1dd59244ce3c0a9e9619b7f2ab00c233c48e6384fecf70023f1249bd4f1` | 일치 |

## 제한과 다음 작업

- 구조 통과와 색상 대비는 별도다. 검사기의 110쌍 측정과 [r2의 용도별 주의사항](../r2/report.md)을 확인했다. 라이트 상태색 일부는 본문용으로, 라이트 신원색은 단독 아이콘용으로, 장식선은 필수 경계용으로 대비가 부족하다. v5.js·ken.js의 기존 신원색 차이도 유지했다.
- 기존 [화면 진입점 캡처](../t1/entry-390.png)와 [진단 패널 캡처](../t1/panel-390.png)를 이관했다. 이번 승계에서는 실기기·화면·서버 동작, 톡 병합, r1~r3 전체 시험을 재실행하지 않았다.
- chef.css·chef.js와 t5·t5fix·r4는 이관하지 않았다. 8765·8770 제어, 설치, 커밋, 푸시, three 교체, world3d.js 수정은 없었다.
- t5h 담당자가 [t5g 기록](../t5g/report.md)과 원본 chef.css·chef.js를 기준으로 숨김 복귀 시 프로젝트 조회 로딩이 남는 R4-6을 수정한다. 이후 r4에서 R4-5 회귀와 R4-6 해소를 확인해야 한다.
