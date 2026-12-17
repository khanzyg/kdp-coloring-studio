읽은 스킬 — astra-playbook, threejs-scene-setup, gsap-core, pixelfx, game-feel, design-taste-frontend, verification-before-completion. 배정 모델은 지피티 6.3 아스트라. 실제 세부 모델과 추론 강도는 미확인.

# P1 계약·복구 6차 승계 · t0

**t0 이관 통과** · 2026-12-18 00:18:01 KST · 코덱스 단독 대조

S1~S4 코드·설정 8개와 지정한 10개 폴더의 보고서·검증 자료 24개를 복사했다. 대상 파일을 다시 읽어 SHA-256 32/32 일치를 확인했다. S5의 R4-6 수정과 제미나이 재검수는 남아 있다.

## 출처와 보존 방식

- 원본 작업 트리 `_work/chef/jobs/job_00eb53b270b9/worktrees/shared/`
- 대상 작업 트리 `_work/chef/jobs/job_14808cb3ca18/worktrees/shared/`
- [정본 명세](../../../../../docs/03-plans/2026-12-17-uiux-master-spec.md) §2-2·2-3, §5-2·5-3, §6-1·6-4, §7 P1-S1~S4, §8·9를 기준으로 삼았다. 양쪽 명세의 SHA-256은 `1177b3b83abb0190d61fa404aadf8ecca47db8b398b9e5eff6a81f1786535fb1`로 같다.
- [5차 t0 보고서](report-job_00eb53b270b9.md)는 새 보고서와 경로가 겹쳐 사본 이름만 변경했다. 아래 표는 작업 트리 기준 상대 경로다. 새 6차 보고서는 이관 수량에서 제외했다.
- 세부 스킬은 threejs-scene-setup과 gsap-core를 사용했다. 단독 이름 threejs, gsap은 없었다. 기존 렌더러·모션·효과·디자인을 보존했다.

## 대상 작업 트리에서 재검증

| 항목 | 관측 결과 |
|---|---|
| Node.js v24.19.0 · `node --check` | `webgl-diag.js`, `v5.js`, `talk-schema.js` 각각 종료 코드 0 |
| 파이썬 3.12.10 · `python -B -X utf8 -c` | `design-tokens.json` 파싱 및 primitive, semantic, component 확인. 종료 코드 0 |
| 파이썬 추가 검사 | `app.py`, `scripts/office_board.py` 메모리 내 구문 컴파일 성공. 서버 실행 없음 |
| [토큰 검증기](../t3/verify_tokens.py) | 9개 검사, 오류 0, JSON과 CSS 292쌍 일치. 종료 코드 0 |
| 3계층 | JSON과 CSS 각각 component에서 semantic 참조 52건, primitive 직접 참조 0건, 리터럴 32건. JSON 11개 그룹과 CSS 84개 선언도 별도로 검사했다. |
| §5-3 상태색 | `--tone-idle`, `--tone-running`, `--tone-reviewing`, `--tone-done`, `--tone-failed`, `--tone-approval`의 기본 다크·명시 라이트·자동 라이트 18개 선언을 실제 색상으로 풀어 명세와 대조했다. 모두 일치했다. |

검증기 출력 첫 줄

```text
STRUCTURE_AND_PARITY: errors=0, checks=9, verified_pairs=292, chain_pairs=52, json_comp_refs=(semantic:52, primitive:0, literal:32), css_comp_refs=(semantic:52, primitive:0, literal:32), wcag_pairs=110
```

## 검증 한계와 인계

- 대비 계산에서 장식용 `--border-subtle`과 라이트 배경의 신원색 6종은 3:1 미만이었다. 라이트의 running·done·approval과 양 테마의 copper는 일부 배경에서 본문 기준 4.5:1에 못 미쳤다. [S3 보고서](../t3/report.md)의 용도 구분을 유지한다. 실제 화면의 색 조합은 이번에 확인하지 않았다.
- 검증기가 `desktop/stage/core.js` 부재, `scripts/office_ui/js/core.js`·`desktop/stage/stage.js`의 muse 누락, `v5.js`·`ken.js`의 기존 신원색 차이를 표시했다. 원본을 수정하지 않았다.
- 아이폰 실기기, 탭 왕복, 390/1440 화면, 톡 병합·프록시 동작은 재시험하지 않았다. [기존 진단 화면](../t1/panel-390.png)은 이전 작업의 증거다.
- [t5g 보고서](../t5g/report.md)만 승계했다. `chef.css`, `chef.js`와 t5·t5fix·t5h·r4 폴더는 이관하지 않았다. t5i에서 마지막 검수본을 기준으로 숨김 복귀 시 프로젝트 조회 로딩을 수정하고 r4에서 제미나이가 재검수한다.
- 8765·8770 서버 제어, 설치, 커밋·푸시, three 교체, `world3d.js` 수정은 하지 않았다. 기록은 지정된 쓰기 범위에만 남겼다.

## SHA-256 대조표

| 원본 | 대상 | 원본 SHA-256 | 대상 SHA-256 | 판정 |
|---|---|---|---|---|
| `ai-office-mini/webgl-diag.js` | 동일 경로 | `3089bb023017668f14e5821b07d1923a86616970eb176ecc13e4704b5fb995d0` | `3089bb023017668f14e5821b07d1923a86616970eb176ecc13e4704b5fb995d0` | 일치 |
| `ai-office-mini/index.html` | 동일 경로 | `72d490fcdefaf6eebe5ef2a4367ae62e69a9fc2e7e635823e432bf5b9e0fd269` | `72d490fcdefaf6eebe5ef2a4367ae62e69a9fc2e7e635823e432bf5b9e0fd269` | 일치 |
| `ai-office-mini/v5.js` | 동일 경로 | `1a1a52029243e71d26587665ed44ab87510402dfa85c864f41c2e21cb1ec9cc0` | `1a1a52029243e71d26587665ed44ab87510402dfa85c864f41c2e21cb1ec9cc0` | 일치 |
| `ai-office-mini/talk-schema.js` | 동일 경로 | `b03ec1665b53e1ac5bde5e16f9300669b023aa07e2c8f2460357072dfc123d49` | `b03ec1665b53e1ac5bde5e16f9300669b023aa07e2c8f2460357072dfc123d49` | 일치 |
| `ai-office-mini/app.py` | 동일 경로 | `cfc9523b2c0c4fa707c555739a9b0f5987041ed28affe82f14c70e9a03b72b37` | `cfc9523b2c0c4fa707c555739a9b0f5987041ed28affe82f14c70e9a03b72b37` | 일치 |
| `ai-office-mini/design-tokens.json` | 동일 경로 | `887bdab02194858ded28351cfa3e2bc1afdf78ffe804e78e2a7ee76decebebe2` | `887bdab02194858ded28351cfa3e2bc1afdf78ffe804e78e2a7ee76decebebe2` | 일치 |
| `ai-office-mini/tokens.css` | 동일 경로 | `3949113d37acbda7d951e2f3340d98e3579d68ecd16f2c54453495f3f932fe32` | `3949113d37acbda7d951e2f3340d98e3579d68ecd16f2c54453495f3f932fe32` | 일치 |
| `scripts/office_board.py` | 동일 경로 | `33bcbaf60f15b52984ff0622e4f4f84462ec29a9087a731c4b147848f9f9009a` | `33bcbaf60f15b52984ff0622e4f4f84462ec29a9087a731c4b147848f9f9009a` | 일치 |
| `_work/reports/2026-12-17/p1/t0/report-job_2ecbd5b048b4.md` | 동일 경로 | `39c815490bfeeef51c00f0ad3585482b329105f10fbdecd2084d5a04564a137c` | `39c815490bfeeef51c00f0ad3585482b329105f10fbdecd2084d5a04564a137c` | 일치 |
| `_work/reports/2026-12-17/p1/t0/report-job_3c4ca3c44cba.md` | 동일 경로 | `fc96eddfb6fb8283715fc452a64d6a53357d4a4d6f016a1fdd5d0fa1e562f318` | `fc96eddfb6fb8283715fc452a64d6a53357d4a4d6f016a1fdd5d0fa1e562f318` | 일치 |
| `_work/reports/2026-12-17/p1/t0/report-job_41c91d524952.md` | 동일 경로 | `d00444a29bd90dda0cbc7e24a11ed7463b373f807ea4e1047eeaaa90c86fa010` | `d00444a29bd90dda0cbc7e24a11ed7463b373f807ea4e1047eeaaa90c86fa010` | 일치 |
| `_work/reports/2026-12-17/p1/t0/report-job_53506ec5fbee.md` | 동일 경로 | `a5e983b00c1d7fda54e6104b1eddf2452f69429b29d8f5f85e2f83b59a0527db` | `a5e983b00c1d7fda54e6104b1eddf2452f69429b29d8f5f85e2f83b59a0527db` | 일치 |
| `_work/reports/2026-12-17/p1/t0/report-job_e706ba9248a7.md` | 동일 경로 | `ee54c486af85937628548cf018341b41001222248ba8b016947cc3bc0d38f53f` | `ee54c486af85937628548cf018341b41001222248ba8b016947cc3bc0d38f53f` | 일치 |
| `_work/reports/2026-12-17/p1/t0/report.md` | `_work/reports/2026-12-17/p1/t0/report-job_00eb53b270b9.md` | `9b58edef791e0e3ed9ff35ef7e1c50356572b5e6019d3bb81c6cdc37fd6ff5d7` | `9b58edef791e0e3ed9ff35ef7e1c50356572b5e6019d3bb81c6cdc37fd6ff5d7` | 일치 |
| `_work/reports/2026-12-17/p1/t1/entry-390.png` | 동일 경로 | `2785e7b69cb93e344312367b37163270e0ccf2713303e35896891b7f2a415831` | `2785e7b69cb93e344312367b37163270e0ccf2713303e35896891b7f2a415831` | 일치 |
| `_work/reports/2026-12-17/p1/t1/panel-390.png` | 동일 경로 | `80f59a31a7c5c9e963b1f9d203f7b7bc585a5eef949be5a6241c81c028f2e6b5` | `80f59a31a7c5c9e963b1f9d203f7b7bc585a5eef949be5a6241c81c028f2e6b5` | 일치 |
| `_work/reports/2026-12-17/p1/t1/report.md` | 동일 경로 | `9f9eeec8960fd97933766de57e27518b9a30e8875040cb01c543b392ddefb457` | `9f9eeec8960fd97933766de57e27518b9a30e8875040cb01c543b392ddefb457` | 일치 |
| `_work/reports/2026-12-17/p1/t1/webgl-disabled-390.png` | 동일 경로 | `7a5329f145e718ebfd52a3234c24d78f0ca4ac702129c3944543a856e516c777` | `7a5329f145e718ebfd52a3234c24d78f0ca4ac702129c3944543a856e516c777` | 일치 |
| `_work/reports/2026-12-17/p1/t2/report.md` | 동일 경로 | `64cb11d18914bf95ef82f3c91a50ab45a28abaddf9cdd953ace15538a31383f9` | `64cb11d18914bf95ef82f3c91a50ab45a28abaddf9cdd953ace15538a31383f9` | 일치 |
| `_work/reports/2026-12-17/p1/t3/report.md` | 동일 경로 | `5fc178e783f1f3f1394ea36f6a1d310e566888732ca14586114eab4c79faf548` | `5fc178e783f1f3f1394ea36f6a1d310e566888732ca14586114eab4c79faf548` | 일치 |
| `_work/reports/2026-12-17/p1/t3/verify_tokens.py` | 동일 경로 | `6c2d2e2081167f00c4eecc1718bad0830c76062120de66f946978a30b9e6f24d` | `6c2d2e2081167f00c4eecc1718bad0830c76062120de66f946978a30b9e6f24d` | 일치 |
| `_work/reports/2026-12-17/p1/t3fix/report.md` | 동일 경로 | `6c0f7fc9649b0f7971def73faf87489433d07695774a690978b8df603a5abfc3` | `6c0f7fc9649b0f7971def73faf87489433d07695774a690978b8df603a5abfc3` | 일치 |
| `_work/reports/2026-12-17/p1/t4/report.md` | 동일 경로 | `7bbf50d8e7bed969868e61a2180d7abc88c7890740a24116fbab4d3317a334b9` | `7bbf50d8e7bed969868e61a2180d7abc88c7890740a24116fbab4d3317a334b9` | 일치 |
| `_work/reports/2026-12-17/p1/t4/verify_proxy.py` | 동일 경로 | `17aee05d6c54751d08868b4fce8acd11c71ad2e4b1321101ef05d49e1ab5276f` | `17aee05d6c54751d08868b4fce8acd11c71ad2e4b1321101ef05d49e1ab5276f` | 일치 |
| `_work/reports/2026-12-17/p1/t4/verify_talk.cjs` | 동일 경로 | `5e2a158eddbb14cba48e415d9b361fd2a637b56c2c4b7ed60d8a54a486138070` | `5e2a158eddbb14cba48e415d9b361fd2a637b56c2c4b7ed60d8a54a486138070` | 일치 |
| `_work/reports/2026-12-17/p1/r1/report.md` | 동일 경로 | `2e672eaf58bb6277e507a344ebccc54bc71f129cddb3f48e5fab18de5c3d8efc` | `2e672eaf58bb6277e507a344ebccc54bc71f129cddb3f48e5fab18de5c3d8efc` | 일치 |
| `_work/reports/2026-12-17/p1/r1/review.json` | 동일 경로 | `d24d70f61e54c1f95ce1576b987f4bdae8ef816eb42d45614c10c8b54b0d1c1d` | `d24d70f61e54c1f95ce1576b987f4bdae8ef816eb42d45614c10c8b54b0d1c1d` | 일치 |
| `_work/reports/2026-12-17/p1/r2/report.md` | 동일 경로 | `5af4a4f6100788c2c89d4444d5e35740df7aa0f10b48bf8e4168e466a296e82a` | `5af4a4f6100788c2c89d4444d5e35740df7aa0f10b48bf8e4168e466a296e82a` | 일치 |
| `_work/reports/2026-12-17/p1/r2/review.json` | 동일 경로 | `aa30d69e9cdb7a6144a7bd656c4e4c3e3d5d7d929a63baa600e401dca58c51c9` | `aa30d69e9cdb7a6144a7bd656c4e4c3e3d5d7d929a63baa600e401dca58c51c9` | 일치 |
| `_work/reports/2026-12-17/p1/r3/report.md` | 동일 경로 | `aa2474befbb71bcb39681d1b45655c74f5f6db79c86b1f11559c230fe3dabdee` | `aa2474befbb71bcb39681d1b45655c74f5f6db79c86b1f11559c230fe3dabdee` | 일치 |
| `_work/reports/2026-12-17/p1/r3/review.json` | 동일 경로 | `ba214b6a543e573ac1ba7b8f266f30a068e4090293c7387fbb479586e874f01d` | `ba214b6a543e573ac1ba7b8f266f30a068e4090293c7387fbb479586e874f01d` | 일치 |
| `_work/reports/2026-12-17/p1/t5g/report.md` | 동일 경로 | `a94df1dd59244ce3c0a9e9619b7f2ab00c233c48e6384fecf70023f1249bd4f1` | `a94df1dd59244ce3c0a9e9619b7f2ab00c233c48e6384fecf70023f1249bd4f1` | 일치 |
