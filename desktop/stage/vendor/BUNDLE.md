# 레거시 무대 three 번들 (r128) — 경계 문서

P3-S13 (정본 `docs/03-plans/2026-12-17-uiux-master-spec.md` §1·§2-3·§7). 이 폴더는 **데스크톱 무대
(`desktop/stage`) 전용 three r128 스택**이다. 미니앱(`ai-office-mini/vendor/three.min.js`, r160)과는
별개 번들이며 서로 참조하지 않는다.

## 파일 목록 (바이트 고정 — 내용 교체 금지)

| 순서 | 파일 | sha256 |
| --- | --- | --- |
| 1 | `three.min.js` (r128, 603,451 B) | `7ae04663bb431808bc025280122162029ea3a354efc5fcca8bd8f95d1a1933e9` |
| 2 | `shaders/CopyShader.js` | `8cf05bda35383ea2502decc388d91a4adcf6ab3d9fa1d35a600fee4e49ec796b` |
| 3 | `shaders/LuminosityHighPassShader.js` | `1b6eaa1f4f1c6d240001cd310e604551274968c7aaa55f7cc9c6c1a8aae45526` |
| 4 | `postprocessing/EffectComposer.js` | `72dcd55f4626f1533a9f98dd03021a5de415ffc15f1ad688ef84997612b04de0` |
| 5 | `postprocessing/RenderPass.js` | `3a08e1adbe3a5d915d75323ecc9d6b836057ae06afd3d39704dea180795823cd` |
| 6 | `postprocessing/ShaderPass.js` | `9ed292e0b177cab987d00000070a779202a7c86b6d738ee24f3864ccfa0c79ed` |
| 7 | `postprocessing/UnrealBloomPass.js` | `0030802645409fc2c35ad87d4f794619b379a1a208edf6a1a9c5d0002f9831f7` |
| 8 | `utils/BufferGeometryUtils.js` | `7f581bb9ad33e07bcea3c0994077b0eaa10181b775a374d5c08341be93de8772` |

`LICENSE-three.txt` 는 라이선스 고지(번들에 함께 배포).

## 경계 규칙

- **로드 위치는 한 곳**: `desktop/stage/index.html` 의 "레거시 three r128 번들" 블록. 위 표 순서 그대로
  `defer` 로 올린다(전역 `THREE` 에 애드온이 붙는 비모듈 방식이라 순서가 곧 의존성).
- **소비자**: `desktop/stage/world3d.js`, `world_ken.js` 뿐. 둘 다 전역 `THREE` 만 읽는다.
- **분리**: 미니앱은 `ai-office-mini/vendor/three.min.js`(r160, sha256 `13767d37…9b857`)를 쓴다.
  두 번들은 경로·페이지·전역이 겹치지 않는다. 한쪽 파일을 다른 쪽으로 복사·공유하지 않는다.
- **회귀 감시**: `node desktop/tests/world3d_regression.test.js` 가 위 sha256, REVISION 128, 로드 순서,
  `StageWorld` 공개 API 를 고정한다. 이 표를 바꾸면 테스트도 같이 바꿔야 통과한다.

## 0.187 이행 전 선행조건 (이번 P3 에서는 이행 금지)

`world3d.js` 가 r128 전용 API 에 묶여 있다 — 아래를 먼저 풀기 전에는 이 폴더를 올리지 않는다.

1. `renderer.outputEncoding` / `sRGBEncoding` → `outputColorSpace` / `SRGBColorSpace`
2. `BufferGeometryUtils.mergeBufferGeometries` → `mergeGeometries`
3. `THREE.Clock` 사용부 점검(0.187 은 `Timer` 권장)
4. 전역 스크립트(`examples/js`) 애드온이 r148 이후 사라짐 → ES 모듈 + 임포트맵 또는 번들러로 전환
5. 조명 단위·톤매핑 기본값 변화에 따른 무대 색 재보정, 스크린숏 대조
6. 위 회귀 테스트를 새 리비전 기준으로 갱신한 뒤 headless 실측
