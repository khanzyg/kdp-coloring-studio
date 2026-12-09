읽은 스킬 · 아스트라 플레이북, 영상 작업 라우터

# Warm Page Press 영문 쇼츠 게시 기록

2026년 12월 9일, 기존 Chrome 데몬에서 원본 MP4를 각각 선택해 게시했다. 첫 편의 게시 완료 창을 확인한 뒤 180초 대기 명령이 끝나고 두 번째 파일을 선택했다.

| 게시 확인 시각(KST) | 원본 | 게시 제목과 URL | Studio 확인 |
| --- | --- | --- | --- |
| 23:19 | `one-bloom-en-9x16-15s.mp4` | [One Bloom at a Time 🌸 Bold & Easy Coloring Book for Slow Evenings](https://youtube.com/shorts/p5lyzmeWVWg) | 공개 · Shorts · 0:15 · 표준 화질 및 고화질 완료 |
| 23:23 | `weekend-workshop-en-9x16-15s.mp4` | [The Weekend Workshop 🛠 Bold & Easy Coloring Book · Lv.2](https://youtube.com/shorts/tr5uqxl8jXo) | 공개 · Shorts · 0:15 · 표준 화질 및 고화질 완료 |

두 편 모두 아동용 아님으로 표시됐다. 게시 후 세부정보에서 설명 전체가 요청 원문과 일치했다. Studio 검사는 두 편 모두 발견된 문제가 없다고 표시했다. 게시 시각은 데몬에서 게시 완료를 확인한 분 단위 시각이다.

## 화면 근거

- [첫 편 세부정보](../../wpp-9222/shots/up1-details.png) · [공개 설정](../../wpp-9222/shots/up1-publish.png) · [게시 완료](../../wpp-9222/shots/up1-done.png)
- [둘째 편 세부정보](../../wpp-9222/shots/up2-details.png) · [공개 설정](../../wpp-9222/shots/up2-publish.png) · [게시 완료](../../wpp-9222/shots/up2-done.png)
- [Studio Shorts 목록](https://studio.youtube.com/channel/UCWuF593k6pDGRwo5HruDXUA/videos/short) · [목록 화면](../../wpp-9222/shots/yt-content-after.png)
- [첫 편 화질 확인값](../../wpp-9222/results/wppshort-quality-one.json) · [둘째 편 화질 확인값](../../wpp-9222/results/wppshort-quality-final.json)

## 실행 명령과 결과

작업 폴더는 `_work/wpp-9222`다. 아래 각 명령은 한 번씩 실행했다. 목록의 접힌 메뉴에서 텍스트 클릭 한 번이 시간 초과됐다. 오류 원문은 `locator.click: Timeout 20000ms exceeded.` 및 `element is not visible`이다. 같은 메뉴의 표시된 링크를 눌러 목록을 확인했다. 게시 단계에서 경고나 차단은 없었다.


- `node run.js cmd-wppshort-channel.json` · 성공
- `node run.js cmd-wppshort-one-menu.json` · 성공
- `node run.js cmd-wppshort-one-file.json` · 성공
- `node run.js cmd-wppshort-one-detail-ui.json` · 성공
- `node run.js cmd-wppshort-one-details.json` · 성공
- `node run.js cmd-wppshort-one-check-copy.json` · 성공
- `node run.js cmd-wppshort-one-exact.json` · 성공
- `node run.js cmd-wppshort-one-edit-value.json` · 성공
- `node run.js cmd-wppshort-one-next.json` · 성공
- `node run.js cmd-wppshort-one-public.json` · 성공
- `node run.js cmd-wppshort-one-radio.json` · 성공
- `node run.js cmd-wppshort-one-enable.json` · 성공
- `node run.js cmd-wppshort-one-publish.json` · 성공
- `node run.js cmd-wppshort-one-result.json` · 성공
- `node run.js cmd-wppshort-interval.json` · 성공
- `node run.js cmd-wppshort-two-menu.json` · 성공
- `node run.js cmd-wppshort-two-file-details.json` · 성공
- `node run.js cmd-wppshort-two-check.json` · 성공
- `node run.js cmd-wppshort-two-enable.json` · 성공
- `node run.js cmd-wppshort-two-publish.json` · 성공
- `node run.js cmd-wppshort-content-open.json` · 시간 초과
- `node run.js cmd-wppshort-content-link.json` · 성공
- `node run.js cmd-wppshort-content-menu.json` · 성공
- `node run.js cmd-wppshort-shorts.json` · 성공
- `node run.js cmd-wppshort-rows.json` · 성공
- `node run.js cmd-wppshort-quality-two.json` · 성공
- `node run.js cmd-wppshort-quality-one.json` · 성공
- `node run.js cmd-wppshort-quality-two-latest.json` · 성공
- `node run.js cmd-wppshort-quality-final.json` · 성공
- `node run.js cmd-wppshort-content-final.json` · 성공
