# 2026-12-09 — nano-studio 테마 1단계: 나노바나나3 협업 사무실 배경 아트 생성 기록

## 1. 작업 요약
- 회장 지시에 따라 **나노바나나3(`gemini-nano-banana-3`)** 이미지 생성 모델로 AI 5인 협업 사무실 배경 아트워크를 실제 생성·저장했다(1단계: 아트 생성·저장·커밋·푸시, UI 미수정).
- 후보 2장(`v1`, `v2`)을 16:9 2K 설정으로 생성해 시각 비교한 뒤, 좌상단·우하단 어두운 여백(UI 텍스트 가독성)과 좌우 4워크스테이션 + 중앙 MC 데스크 + 후면 라운지/야경 구도가 가장 안정적인 `v1`을 채택했다.
- 원본 2K 파일과 인앱용 압축본(1760×990, JPEG 품질 78, 229.3 KB)을 `assets/office/nano-studio/`에 저장했다.

## 2. 생성 정보
- **모델 ID**: `gemini-nano-banana-3` (응답 `modelVersion`: `gemini-nano-banana-3`)
- **호출 경로**: Google Gemini Developer API(AI Studio REST) 직접 호출 (`POST https://generativelanguage.googleapis.com/v1beta/models/gemini-nano-banana-3:generateContent`, `$env:GEMINI_API_KEY` 사용)
- **요청 파라미터**: `responseModalities: ["TEXT", "IMAGE"]`, `imageConfig: { aspectRatio: "16:9", imageSize: "2K" }`
- **응답 메타 (`v1` 채택본)**: `HTTP 200`, `serviceTier: "standard"`, `promptTokenCount: 369`, `candidatesTokenCount: 1680`, `thoughtsTokenCount: 1009`, `totalTokenCount: 3058`
- **비용 / 0원 여부**: `[확인 필요]` — AI Studio 키(`$env:GEMINI_API_KEY`)로 Gemini Developer API 직접 호출 완료. 다만 API 응답(`serviceTier: "standard"`)만으로는 연결된 프로젝트의 무료 한도(0원) vs 유료 결제 계정 여부를 판별할 수 없어 AI Studio 콘솔에서 확인 필요.

## 3. 채택 프롬프트 전문 (English)
```text
Photorealistic architectural interior photograph of a luxury penthouse collaborative AI studio and executive war room at night, shot on a 24mm wide-angle architectural tilt-shift lens from a slightly elevated symmetrical one-point perspective with deep spatial depth. Four sleek executive workstations are arranged symmetrically across the left and right wings (two on the left, two on the right), each featuring a sculpted dark American walnut and satin brushed brass desk, a sleek matte dark ultrawide monitor casting a subtle dim abstract teal-and-amber ambient glow, and an ergonomic dark charcoal leather chair. In the center stands a wider central director command desk facing forward with understated brass trim and soft warm indirect under-desk lighting. Behind the central workspace lies a refined recessed lounge with a low dark velvet sofa and honed marble coffee table, framed by floor-to-ceiling panoramic glass windows overlooking a distant night city skyline with soft out-of-focus bokeh lights. Ultra-thin recessed architectural neon light lines in muted electric cyan, soft indigo, and warm champagne gold run subtly along the dark acoustic ceiling ribs and smoked glass partitions. Premium materials throughout: honed dark Nero Marquina marble flooring with soft diffused reflections, fluted black walnut wall paneling, satin brushed brass hardware, and dark smoked glass. Cinematic moody night lighting with controlled dynamic range: the center area stays balanced at moderate low-key luminance without harsh glare or bright hotspots, while the top-left corner and bottom-right corner fall naturally into calm deep shadowed architectural negative space so overlay interface text remains crisp and readable. Completely empty room: strictly no people, no faces, no human figures, no text, no letters, no numbers, no logos, no brand marks, no watermarks, no UI mockups, no HUD overlays, no screenshots. Pure editorial architectural background artwork, crisp details, rich nocturnal atmosphere.
```

## 4. 산출물 (해상도·용량)
| 파일 | 용도 | 해상도 | 포맷 / 설정 | 용량 |
| --- | --- | --- | --- | --- |
| `assets/office/nano-studio/office-art-2k.jpg` | 원본 2K 아트워크 | `2720×1530` (16:9) | JPEG (API 원본) | `2583.9 KB` (`2,645,936 B`) |
| `assets/office/nano-studio/office-art.jpg` | 인앱 무대 배경용 압축본 | `1760×990` (16:9) | JPEG `quality=78`, `optimize=True`, `progressive=True` (Pillow LANCZOS) | `229.3 KB` (`234,760 B`) |

## 5. 확인·미확인 항목
- `[확인]` `gemini-nano-banana-3` 직접 호출 성공(HTTP 200), 2장 생성 후 시각 검수 완료(사람·얼굴·텍스트·로고·워터마크·UI 목업 없음, 좌상단·우하단 어두운 여백 및 중앙 적정 밝기 확보).
- `[확인]` 인앱용 `office-art.jpg`가 규격(1760×990 이하, JPEG 품질 72~78, 300KB 이하) 충족.
- `[확인]` UI 파일(`scripts/pc_office_ui.html`, `scripts/test_office_bridge.py`) 미수정 유지.
- `[확인 필요]` 해당 `GEMINI_API_KEY` 프로젝트의 무료 한도(0원) 적용 여부(AI Studio 콘솔 확인 필요).

## 6. 다음 단계 (2단계 인계)
1. `scripts/pc_office_ui.html`에 7번째 테마(`nano-studio`)를 추가하고 `assets/office/nano-studio/office-art.jpg`를 무대(`x0~1034, y0~848`) 배경으로 연결한다.
2. `scripts/test_office_bridge.py` 등 테스트를 갱신해 7번째 테마 전환·표시를 검증한다.
