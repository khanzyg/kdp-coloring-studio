읽은 스킬은 astra-playbook입니다. 배정 모델은 코덱스 지피티 6.3 아스트라입니다. 실제 세부 모델과 추론 강도는 미확인입니다.

# 2026-12-18 · P2 t0 2차 승계

**t0 통과.** 복사 직후 63개, 원본과 대상 각 10,592,347바이트를 직접 비교했습니다. 내용·크기·SHA-256 불일치는 각각 0건입니다. 요청에 따라 이 보고서만 교체했습니다. 원본과 동일하게 유지한 파일은 62개, 10,579,905바이트입니다.

- 원본은 `../../../../../../_work/chef/jobs/job_d223d4a86e8c/worktrees/shared`입니다. 대상은 `job_93e727a9a0b3/worktrees/shared`입니다. 공통 기준 커밋은 `521407c2776b5d1593187e4b07a753c3a6249cdc`입니다. 원본 작업 트리의 미커밋 파일을 포함했습니다.
- 단일 기준은 `docs/03-plans/2026-12-17-uiux-master-spec.md:61–62,127–138,142–197,201–242,255–258,280–285`입니다. S6 입체방, S7 폴백, S8 셰프, S9 톡방, r1 검수 자료를 그대로 옮겼습니다. r2 폴더는 제외했습니다.
- `scripts/office_board.py`는 원본 Git 변경 0건입니다. 양쪽 모두 27,632바이트이며 SHA-256은 `33bcbaf60f15b52984ff0622e4f4f84462ec29a9087a731c4b147848f9f9009a`입니다. 복사 대상과 집계에서 제외했습니다.

## 검증 결과

| 항목 | 측정 방법 | 결과 |
| --- | --- | --- |
| 파일 무결성 | Node.js v24.19.0의 Buffer.equals, 길이, SHA-256 | 63/63 일치, 변경 경로 집합과 복사 목록 차이 0건 |
| 자바스크립트 | `node --check`를 파일별로 실행 | 6/6 종료 코드 0. `ai-office-mini/room25d.js`, `ai-office-mini/chef.js`, `ai-office-mini/talkroom.js`, `ai-office-mini/v5.js`, `ai-office-mini/talk-schema.js`, `ai-office-mini/webgl-diag.js` |
| 자산 목록 | Python 3.12.10에서 `python -B`로 `ai-office-mini/assets/room25d/manifest.json`을 UTF-8로 읽고 json.load 실행 | 종료 코드 0 |
| 캐시 | `git --no-optional-locks status --short --untracked-files=all` 결과 검색 및 Node.js로 작업 트리 직접 순회 | pycache·pyc 각각 0건. 금지된 숨김 경로·data·비밀 경로 제외, 링크 미추적 |

## 인계와 미확인 사항

- 화면 진입 파일 `ai-office-mini/index.html:1804–1816,1858,5201–5207`에서 입체방 호스트와 모듈 참조를 확인했습니다. 이전 화면 증거는 [입체방](../s6/shot-390x844.png), [폴백](../s7/390.png), [셰프](../s8/components-stage-1440.png), [톡방](../s9/talk-390.png)입니다.
- `_work/reports/2026-12-18/p2/r1/report.md:3–5`의 기존 S6·S7 판정은 통과입니다. 차단 0건, 비차단 5건, 미확인 3건입니다. 이번에는 브라우저 화면, 실기기, 서버 동작을 재측정하지 않았습니다.
- 다음 과제는 제미나이 r2 재교차검수입니다. r2 판정과 P2 종결은 보류 상태입니다. 파이썬 문법 검사가 필요하면 `python -B`로 소스를 읽고 내장 compile()을 사용합니다. py_compile은 사용하지 않습니다.

## SHA-256 대조표

양쪽 루트 기준 상대 경로입니다. 대상 열은 복사 직후 측정값입니다. `t0/report.md` 행은 덮어쓰기 전 원본 보고서의 비교 기록입니다.

| 파일 | 원본 bytes | 대상 bytes | 원본 SHA-256 | 대상 SHA-256 | 비교 |
| --- | ---: | ---: | --- | --- | --- |
| `ai-office-mini/room25d.js` | 22335 | 22335 | `d133b31c4120261bd79659eda0d1a0959c0c158f515564ec799dc762da42f37b` | `d133b31c4120261bd79659eda0d1a0959c0c158f515564ec799dc762da42f37b` | 일치 |
| `ai-office-mini/room25d.css` | 11033 | 11033 | `15a965e53dee154c15fa8e0bf0fe196f317404224311547174840b876e013d1d` | `15a965e53dee154c15fa8e0bf0fe196f317404224311547174840b876e013d1d` | 일치 |
| `ai-office-mini/chef.js` | 142132 | 142132 | `84130f682e5df64850febfc32cd21e4e0b53a6d75659546f08c103c273d8869b` | `84130f682e5df64850febfc32cd21e4e0b53a6d75659546f08c103c273d8869b` | 일치 |
| `ai-office-mini/chef.css` | 67176 | 67176 | `aff70526b8df3ecc739becd3c835bc844bbb2168ffa3650503294ea8f6524b82` | `aff70526b8df3ecc739becd3c835bc844bbb2168ffa3650503294ea8f6524b82` | 일치 |
| `ai-office-mini/talkroom.js` | 23504 | 23504 | `7b270a66e7515f67514320631e6d8391e0646e2b7e73390331b55d4cc480f3fc` | `7b270a66e7515f67514320631e6d8391e0646e2b7e73390331b55d4cc480f3fc` | 일치 |
| `ai-office-mini/talkroom.css` | 4710 | 4710 | `8eaa34064bc50267f83319a5c5da615507080281314ef7906a9bca8b6e4cdcf3` | `8eaa34064bc50267f83319a5c5da615507080281314ef7906a9bca8b6e4cdcf3` | 일치 |
| `ai-office-mini/talk-schema.js` | 9119 | 9119 | `37db088e1b59916ceb1a8a23b188a309fbfc7532c8b43488f4add7d58f58a3f9` | `37db088e1b59916ceb1a8a23b188a309fbfc7532c8b43488f4add7d58f58a3f9` | 일치 |
| `ai-office-mini/app.py` | 192909 | 192909 | `6e4ae8fa359b1c38781c9ec157220ccdff41f5b6082986f04d2f761a030758da` | `6e4ae8fa359b1c38781c9ec157220ccdff41f5b6082986f04d2f761a030758da` | 일치 |
| `ai-office-mini/v5.js` | 79459 | 79459 | `24da25cbe2b4b6fbe7cab4bb0efbf53a8b595a1f94a7b12144ba8d12d96ae744` | `24da25cbe2b4b6fbe7cab4bb0efbf53a8b595a1f94a7b12144ba8d12d96ae744` | 일치 |
| `ai-office-mini/webgl-diag.js` | 10959 | 10959 | `94f812e2badb24e9308f4de9781f394f5d4b905dda6bbdf7fdd17ed02c424291` | `94f812e2badb24e9308f4de9781f394f5d4b905dda6bbdf7fdd17ed02c424291` | 일치 |
| `ai-office-mini/index.html` | 264476 | 264476 | `dfe87b8877984fa55a4ab2080dff0423780151ce533d00c7fd75c79134787b8c` | `dfe87b8877984fa55a4ab2080dff0423780151ce533d00c7fd75c79134787b8c` | 일치 |
| `ai-office-mini/assets/room25d/av-claude.webp` | 15094 | 15094 | `4105f5d6f7ffbc43f94e00c3bbb129d3f5f5583a46d12fde85947ba9aca907bb` | `4105f5d6f7ffbc43f94e00c3bbb129d3f5f5583a46d12fde85947ba9aca907bb` | 일치 |
| `ai-office-mini/assets/room25d/av-codex.webp` | 14576 | 14576 | `fdbc7d478030764b960aeec9b4a4cc27fe2b20db37914a130179657fc5eabde1` | `fdbc7d478030764b960aeec9b4a4cc27fe2b20db37914a130179657fc5eabde1` | 일치 |
| `ai-office-mini/assets/room25d/av-gemini.webp` | 14182 | 14182 | `eb22fabcf3af3ac678ad831863fdff9f832ee3d6d699a70da6b9898e376dfd15` | `eb22fabcf3af3ac678ad831863fdff9f832ee3d6d699a70da6b9898e376dfd15` | 일치 |
| `ai-office-mini/assets/room25d/av-grok.webp` | 11494 | 11494 | `aa88dd26e2b2098dff017ee1e1c202b58353e60af4a79ff876daac663bac19e6` | `aa88dd26e2b2098dff017ee1e1c202b58353e60af4a79ff876daac663bac19e6` | 일치 |
| `ai-office-mini/assets/room25d/av-mungchi.webp` | 14424 | 14424 | `b993a56dbaeaa4b318f8c01cd5fad64e4ce8a34e02987d683515c02135606f12` | `b993a56dbaeaa4b318f8c01cd5fad64e4ce8a34e02987d683515c02135606f12` | 일치 |
| `ai-office-mini/assets/room25d/av-muse.webp` | 14476 | 14476 | `bac68f6d340077ea7e4c3136e4931126f2a78b8a6460683597fecb8281d6b394` | `bac68f6d340077ea7e4c3136e4931126f2a78b8a6460683597fecb8281d6b394` | 일치 |
| `ai-office-mini/assets/room25d/layer-backdrop.webp` | 77474 | 77474 | `ec9b799c4ab5dd7b2adcffa44279d024e94a237d6230da8b858a66a1867a01cc` | `ec9b799c4ab5dd7b2adcffa44279d024e94a237d6230da8b858a66a1867a01cc` | 일치 |
| `ai-office-mini/assets/room25d/layer-far.webp` | 41046 | 41046 | `f064ebe470b5596b26c1c950dec4777894d84cbec69dc0673cc47236e8b8271d` | `f064ebe470b5596b26c1c950dec4777894d84cbec69dc0673cc47236e8b8271d` | 일치 |
| `ai-office-mini/assets/room25d/layer-near.webp` | 10768 | 10768 | `c8d6e752775c5d7f3d2f8e8942dded263095d622cb47d4397f262816545c2581` | `c8d6e752775c5d7f3d2f8e8942dded263095d622cb47d4397f262816545c2581` | 일치 |
| `ai-office-mini/assets/room25d/layer-shell.webp` | 33954 | 33954 | `754ae951299fe43fac6696792966c9bb1a9fbf1f7a0248c264883b7d6fba810a` | `754ae951299fe43fac6696792966c9bb1a9fbf1f7a0248c264883b7d6fba810a` | 일치 |
| `ai-office-mini/assets/room25d/manifest.json` | 7618 | 7618 | `003af6b142c62fda2b1d6902a2f9905a510298ef7d6c67d27b6869461af88547` | `003af6b142c62fda2b1d6902a2f9905a510298ef7d6c67d27b6869461af88547` | 일치 |
| `ai-office-mini/tools/room25d/bake.mjs` | 9915 | 9915 | `ebea7a92adf00144ae3ead86759b8bc119bb798a472e6e8b4f94da91d4c4af60` | `ebea7a92adf00144ae3ead86759b8bc119bb798a472e6e8b4f94da91d4c4af60` | 일치 |
| `ai-office-mini/tools/room25d/bake_avatars.html` | 20929 | 20929 | `812eedda23d22900428420d8407454eb1a398f2ef38f76cef2c31a6da1624d48` | `812eedda23d22900428420d8407454eb1a398f2ef38f76cef2c31a6da1624d48` | 일치 |
| `ai-office-mini/tools/room25d/bake_room.html` | 40164 | 40164 | `e29d539ea59eb9b3fc98deb5e685e8d31026dad6d0845c27cda05990ed29846e` | `e29d539ea59eb9b3fc98deb5e685e8d31026dad6d0845c27cda05990ed29846e` | 일치 |
| `ai-office-mini/tools/room25d/encode_webp.py` | 1510 | 1510 | `18621c95eb86c6afbd7c3d6dc881cdcc99ed2dcc81adeffcb13f412acc8ef29c` | `18621c95eb86c6afbd7c3d6dc881cdcc99ed2dcc81adeffcb13f412acc8ef29c` | 일치 |
| `_work/reports/2026-12-18/p2/t0/report.md` | 12442 | 12442 | `fbeeb3b60781201e20aeb27cf8746a844e8d579d5fe54c1b7d693f488a3ce71c` | `fbeeb3b60781201e20aeb27cf8746a844e8d579d5fe54c1b7d693f488a3ce71c` | 일치 |
| `_work/reports/2026-12-18/p2/s6/report.md` | 13968 | 13968 | `03a24d466cdb0ed4724c35f985f0f259de9572dc13187a7a201291b2965a3260` | `03a24d466cdb0ed4724c35f985f0f259de9572dc13187a7a201291b2965a3260` | 일치 |
| `_work/reports/2026-12-18/p2/s6/shot-1440x900.png` | 1446835 | 1446835 | `ae6f0dcd3295efd5e6bee146630d7f29070ff03f794d4e6b7d0c8b24f8fa2428` | `ae6f0dcd3295efd5e6bee146630d7f29070ff03f794d4e6b7d0c8b24f8fa2428` | 일치 |
| `_work/reports/2026-12-18/p2/s6/shot-390x844.png` | 456248 | 456248 | `1d1a9fc7a6f808fd68c7ebc561feb9becd770680ed8bdfe8712698aa462585a1` | `1d1a9fc7a6f808fd68c7ebc561feb9becd770680ed8bdfe8712698aa462585a1` | 일치 |
| `_work/reports/2026-12-18/p2/s6/test-room25d.html` | 3664 | 3664 | `97c1dc8b5e90fd792bbdfed1a2df767b7b7805ecf62da1a6bbd4869d7f5b1406` | `97c1dc8b5e90fd792bbdfed1a2df767b7b7805ecf62da1a6bbd4869d7f5b1406` | 일치 |
| `_work/reports/2026-12-18/p2/s6/verify-results.json` | 9443 | 9443 | `bc21d3a491a0bfb9e2c5d4ba9ad8b5b048d76924c0cffb5d62d28c95608e5d00` | `bc21d3a491a0bfb9e2c5d4ba9ad8b5b048d76924c0cffb5d62d28c95608e5d00` | 일치 |
| `_work/reports/2026-12-18/p2/s6/verify.mjs` | 11625 | 11625 | `46c2c99ad434658d54d671b914725ce6994e7d222f0e76098c5f467b9b9f7f92` | `46c2c99ad434658d54d671b914725ce6994e7d222f0e76098c5f467b9b9f7f92` | 일치 |
| `_work/reports/2026-12-18/p2/s7/1440.png` | 682423 | 682423 | `adacdd0462bb2a8f0f8cce77e94a1f14a5e866553dab4a2f3bb115d8fe51dcaf` | `adacdd0462bb2a8f0f8cce77e94a1f14a5e866553dab4a2f3bb115d8fe51dcaf` | 일치 |
| `_work/reports/2026-12-18/p2/s7/390.png` | 239306 | 239306 | `dd025b55537259fe0aa0243c212dc5452124d64dfe76e850ad0bd8fa26d426f5` | `dd025b55537259fe0aa0243c212dc5452124d64dfe76e850ad0bd8fa26d426f5` | 일치 |
| `_work/reports/2026-12-18/p2/s7/report.md` | 7918 | 7918 | `4bceb940f0b844e32aa506cc7ba67474640879238a71a5986b7ec21ce4f8af3c` | `4bceb940f0b844e32aa506cc7ba67474640879238a71a5986b7ec21ce4f8af3c` | 일치 |
| `_work/reports/2026-12-18/p2/s8/archive-after-1440.png` | 379005 | 379005 | `84c182d216bfdb087418f36fc50e750be547e747e6bc2ed9f97226de4b0f87cf` | `84c182d216bfdb087418f36fc50e750be547e747e6bc2ed9f97226de4b0f87cf` | 일치 |
| `_work/reports/2026-12-18/p2/s8/archive-after-390.png` | 134780 | 134780 | `3dc120e503e74503e978ce0a32783333690b4ef4398f87ed68330927e3e328c3` | `3dc120e503e74503e978ce0a32783333690b4ef4398f87ed68330927e3e328c3` | 일치 |
| `_work/reports/2026-12-18/p2/s8/archive-before-1440.png` | 436959 | 436959 | `40df4f3e09c155ad6e4c7f65a5f53b37435e6827a83e20c86a707f806df05614` | `40df4f3e09c155ad6e4c7f65a5f53b37435e6827a83e20c86a707f806df05614` | 일치 |
| `_work/reports/2026-12-18/p2/s8/archive-before-390.png` | 197435 | 197435 | `793760d9facf8464c5b0dd62eebad1a4668f442ab8736dd1ab6be99bdad7b403` | `793760d9facf8464c5b0dd62eebad1a4668f442ab8736dd1ab6be99bdad7b403` | 일치 |
| `_work/reports/2026-12-18/p2/s8/archive-open-1440.png` | 462242 | 462242 | `b75569be05cd3d65e5ddcc66a6fb7ab38d97ce9481ffe56624dc59b3088f7112` | `b75569be05cd3d65e5ddcc66a6fb7ab38d97ce9481ffe56624dc59b3088f7112` | 일치 |
| `_work/reports/2026-12-18/p2/s8/archive-open-390.png` | 188950 | 188950 | `7d0fe830d92b0684fcbbdca1aa56f20e33acc1b04f408bc8f1a4ad36b26ee605` | `7d0fe830d92b0684fcbbdca1aa56f20e33acc1b04f408bc8f1a4ad36b26ee605` | 일치 |
| `_work/reports/2026-12-18/p2/s8/badges-1440.png` | 440607 | 440607 | `cf34738a6c557a60592125304275f3320c4ae3fd7ac62354d3ef3da19a980512` | `cf34738a6c557a60592125304275f3320c4ae3fd7ac62354d3ef3da19a980512` | 일치 |
| `_work/reports/2026-12-18/p2/s8/badges-390.png` | 208158 | 208158 | `9ea48b54044f148185e61b53186e535960d049b81abc496d0839f09abaffa814` | `9ea48b54044f148185e61b53186e535960d049b81abc496d0839f09abaffa814` | 일치 |
| `_work/reports/2026-12-18/p2/s8/components-dag-390.png` | 170468 | 170468 | `d6e2ca304e0dba68b5f7ee1afe222b457c5de523aa01381a234206c0b4db5a4c` | `d6e2ca304e0dba68b5f7ee1afe222b457c5de523aa01381a234206c0b4db5a4c` | 일치 |
| `_work/reports/2026-12-18/p2/s8/components-stage-1440.png` | 461748 | 461748 | `6ed5628a6b1dd72d43d64a63e72befaec8043891aa8d25f12481edbe6c9af2be` | `6ed5628a6b1dd72d43d64a63e72befaec8043891aa8d25f12481edbe6c9af2be` | 일치 |
| `_work/reports/2026-12-18/p2/s8/components-stage-390.png` | 158876 | 158876 | `cdde7d13fe79fe15e0765de2130bcff32778c532a8210c63426faeadf563fadc` | `cdde7d13fe79fe15e0765de2130bcff32778c532a8210c63426faeadf563fadc` | 일치 |
| `_work/reports/2026-12-18/p2/s8/report.md` | 8463 | 8463 | `7a0b4af41c402e541ab5b652fe42e02db35ad5bd08e80d40ea601d16be5552f0` | `7a0b4af41c402e541ab5b652fe42e02db35ad5bd08e80d40ea601d16be5552f0` | 일치 |
| `_work/reports/2026-12-18/p2/s8/verify-results.json` | 7890 | 7890 | `34ab5d2021bb3c20347ea41bfef17b52531b678ae2590efc41328f6792f15ce1` | `34ab5d2021bb3c20347ea41bfef17b52531b678ae2590efc41328f6792f15ce1` | 일치 |
| `_work/reports/2026-12-18/p2/s8/verify.mjs` | 15405 | 15405 | `2d7b7d85d7b86c8f173d1f2804b76bf8dfae01d1f3bbb65841a3cca78c7a2b1a` | `2d7b7d85d7b86c8f173d1f2804b76bf8dfae01d1f3bbb65841a3cca78c7a2b1a` | 일치 |
| `_work/reports/2026-12-18/p2/s9/measurements.txt` | 1312 | 1312 | `d03a7e8fabeecb7a6eb3066459846c0d45501f80d4a3ff995858de0c0607a34f` | `d03a7e8fabeecb7a6eb3066459846c0d45501f80d4a3ff995858de0c0607a34f` | 일치 |
| `_work/reports/2026-12-18/p2/s9/report.md` | 6454 | 6454 | `740a9926cc56bc2e9e9b5ba64d2fcaea2e46907cb03f875ae0fdb5fe076dc386` | `740a9926cc56bc2e9e9b5ba64d2fcaea2e46907cb03f875ae0fdb5fe076dc386` | 일치 |
| `_work/reports/2026-12-18/p2/s9/talk-1440.png` | 101666 | 101666 | `948b9906277c3fa405510f206c6fe9085e78548c35eada1cfca26ffec8a2de3f` | `948b9906277c3fa405510f206c6fe9085e78548c35eada1cfca26ffec8a2de3f` | 일치 |
| `_work/reports/2026-12-18/p2/s9/talk-390.png` | 56377 | 56377 | `dd16360a87cec942a04d8f769949d5a108c7ed200156d7dacebc13c138b39075` | `dd16360a87cec942a04d8f769949d5a108c7ed200156d7dacebc13c138b39075` | 일치 |
| `_work/reports/2026-12-18/p2/s9/verify.cjs` | 9600 | 9600 | `f51ad80efc757c26134161e4e55b780cb78f5243027dd2b2fc9a5654d737efe0` | `f51ad80efc757c26134161e4e55b780cb78f5243027dd2b2fc9a5654d737efe0` | 일치 |
| `_work/reports/2026-12-18/p2/s9/verify.py` | 3232 | 3232 | `160a24b36e86936e31aebd0ccc23b927cf5e018a9da7adc04f632a97c50693c3` | `160a24b36e86936e31aebd0ccc23b927cf5e018a9da7adc04f632a97c50693c3` | 일치 |
| `_work/reports/2026-12-18/p2/r1/loss-390.png` | 655365 | 655365 | `88d255647fc2af2c6a240906d831bd727d68b0b867633100d4bbd5b1f69298c9` | `88d255647fc2af2c6a240906d831bd727d68b0b867633100d4bbd5b1f69298c9` | 일치 |
| `_work/reports/2026-12-18/p2/r1/nogl-1440.png` | 1753416 | 1753416 | `54a5fc4cb2d163b34bd1fab671b67e7d72b24b2a4b4e8f998efc89502a967aee` | `54a5fc4cb2d163b34bd1fab671b67e7d72b24b2a4b4e8f998efc89502a967aee` | 일치 |
| `_work/reports/2026-12-18/p2/r1/nogl-390.png` | 670654 | 670654 | `1649100351f14d1f0f4ef57a3ed623f2c10cb7dab000ace31ee0d71144d98f38` | `1649100351f14d1f0f4ef57a3ed623f2c10cb7dab000ace31ee0d71144d98f38` | 일치 |
| `_work/reports/2026-12-18/p2/r1/report.md` | 3685 | 3685 | `30b03d4a48c4b72558778437178d7f2d157ba5c88502b6e723d3566c43fb7c73` | `30b03d4a48c4b72558778437178d7f2d157ba5c88502b6e723d3566c43fb7c73` | 일치 |
| `_work/reports/2026-12-18/p2/r1/review.json` | 4303 | 4303 | `8fda5e29125acba6eb35b6ec08ddde2be3e37631f51dd61f3b8c3e0fc1498b5b` | `8fda5e29125acba6eb35b6ec08ddde2be3e37631f51dd61f3b8c3e0fc1498b5b` | 일치 |
| `_work/reports/2026-12-18/p2/r1/verify-results.json` | 7669 | 7669 | `51da810250203676b5453fa5755d565839701d39b72e0a0d08bb6ce146872671` | `51da810250203676b5453fa5755d565839701d39b72e0a0d08bb6ce146872671` | 일치 |
| `_work/reports/2026-12-18/p2/r1/verify.mjs` | 8320 | 8320 | `0d1ec9db29e1ed9db7297970b051e3fc706215f0207e9d9d7f02e825bd17f297` | `0d1ec9db29e1ed9db7297970b051e3fc706215f0207e9d9d7f02e825bd17f297` | 일치 |
