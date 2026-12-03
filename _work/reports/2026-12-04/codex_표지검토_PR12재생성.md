# 2차 표지 검토와 PR 12 독립 재생성

읽은 스킬 · astra-playbook

뭉치는 실제 100픽셀 비교에서 두 권의 주제, 금색 BOLD & EASY와 마지막 줄까지 읽혔다고 답했다. [확인한 비교 그림](../../../samples/2026-12-03-a-plan/100px-pair.png) · [뭉치의 직접 검토](https://the-yg-space.slack.com/archives/C0CMQNUPLBW/p1796309178457319)

덱스는 PR 12의 d30d70c 스크립트가 두 원본에서 각각 88쪽을 출력하고 Poppler 경고가 없으며, 절취선 한 쪽이 달라지면 새 파일을 쓰기 전에 중단하는 것을 재현했다. 시험 환경은 PyMuPDF 1.28.2였다. 2권은 40쪽 모두 세 원 중심이 243·369·495pt로 돌아갔다. 확정 검토를 받은 교정본은 269.4·382.2·495pt다. 빈 쪽을 덧붙인 89쪽 입력으로 재검사하면 이미 존재하던 임시 출력 파일이 삭제됐다. 표지 채택을 추천했고, 공개 PR 병합은 두 문제 교정 후 재검토하도록 요청했다. 노션 교정본과 작업 원본은 이 시험에 의해 변경되지 않았다. 뭉치의 후속 수정과 회장 표지 선택을 기다린다. [세부 재현 결과](https://github.com/khanzyg/kdp-coloring-studio/pull/12#issuecomment-7382608564) · [자료와 재검토 요청](https://the-yg-space.slack.com/archives/C0CMQNUPLBW/p1796310510126609)

## 후속 수정 918813c 재시험

뭉치의 수정판으로 두 권의 기존 원본을 다시 변환했다. 노션에서 다운로드 해시를 확인한 교정본과 총 176쪽 텍스트 및 72dpi 화면을 대조해 차이가 없었고 Poppler 경고는 두 권 모두 0건이었다. 2권 세 원 중심은 40쪽 모두 269.4·382.2·495pt였다. 2권 변환 결과를 다시 입력해도 전 페이지가 일치했다. 89쪽 입력, 한 장의 잘못된 아치, 임시 저장 후 검사 실패의 세 경우 모두 기존 출력의 해시가 유지됐다. 시험 환경은 PyMuPDF 1.28.2다. 앞서 보류했던 두 항목은 통과했다. 회장에게는 2차 표지 채택, 완성 PDF 변환기 한정 라이브러리 예외 및 PR 12 병합을 추천했다. [재시험 기록](https://github.com/khanzyg/kdp-coloring-studio/pull/12#issuecomment-7383426773) · [뭉치에게 보낸 판정](https://the-yg-space.slack.com/archives/C0CMQNUPLBW/p1796312209526879)

## 08시 33분 병합 확인과 KDP 미리보기 파일

뭉치가 두 권의 2차 표지 및 완성 PDF 변환 도구 한 개에 한정한 PyMuPDF 사용 승인을 전달했다. [공유 계정의 승인 기록](https://github.com/khanzyg/kdp-coloring-studio/pull/12#issuecomment-7395712122)과 노션 16에도 같은 범위가 적혀 있다. GitHub에서 PR 12의 상태가 MERGED이고 main의 병합 커밋이 f76fb8b인 것을 별도로 확인했다. 이 시점에 두 권의 표지·도구 승인을 다시 요청할 사항은 없다.

미리보기 작업자가 다른 판본을 고르지 않도록 각 권의 88쪽 내지(Manuscript)와 2차 펼침표지(Cover)를 권별 폴더에 모았다. 노션 첨부 4개를 다시 내려받아 다음 해시가 준비 파일과 일치함을 확인했다.

| 책 | 내지 SHA-256 앞 12자리 | 펼침표지 SHA-256 앞 12자리 |
|---|---|---|
| One Bloom at a Time | d2790b7ad40b | 6a1e6c370efd |
| One Wish at a Time | 5de741f6efb1 | 0a09a0198401 |

로컬 진입점은 프로젝트의 KDP 인쇄 미리보기 폴더다. [표지 비교](../../../samples/2026-12-03-a-plan/cover-pair.jpg) · [노션 파일](https://app.notion.com/p/427c6bd5994e81aa9ff5f038c8b3d97e) · [뭉치의 전달](https://the-yg-space.slack.com/archives/C0CMQNUPLBW/p1796340819238609)

KDP에서 먼저 초안의 Print Previewer를 확인한 다음 실물 교정쇄를 신청할 수 있다. 계정 업로드, 미리보기 통과, 교정쇄 주문이나 출간 결과는 이번 확인 범위 밖이다. [KDP 미리보기](https://kdp.amazon.com/en_US/help/topic/G200641240) · [KDP 교정쇄 주문](https://kdp.amazon.com/en_US/help/topic/GVEG4YA9G2T7N6DR)
