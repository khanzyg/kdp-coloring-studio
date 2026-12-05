# assets/fonts — 표지 빌더가 쓰는 OFL 서체

`scripts/build_cover.py` 가 이 폴더의 서체를 그대로 연다. 인쇄용 PDF에 임베드해도 되는 라이선스(SIL Open Font License 1.1)다.

| 파일 | 서체 | 쓰는 곳 |
| --- | --- | --- |
| `DMSerifDisplay-normal-400.ttf` | DM Serif Display Regular | 지배어(표지에서 가장 큰 한 줄) |
| `DMSans-normal-600.ttf` | DM Sans SemiBold | 키커·컬렉션 번호 |
| `DMSans-normal-700.ttf` | DM Sans Bold | 띠 라벨·워드마크 |
| `DMSans-normal-500.ttf` | DM Sans Medium | 부제(v2) |
| `CormorantGaramond-normal-300.ttf` | Cormorant Garamond Light | **D안 지배어** |
| `CormorantGaramond-normal-500.ttf` | Cormorant Garamond Medium | **D안 띠 권호** |
| `Inter-normal-400.ttf` | Inter Regular | **D안 난이도 줄** |
| `Inter-normal-600.ttf` | Inter SemiBold | **D안 키커·부제** |
| `Montserrat-normal-600.ttf` | Montserrat SemiBold | **D안 `WPP` 워드마크(띠 락업)** |
| `Montserrat-normal-700.ttf` | Montserrat Bold | **D안 책등 제목·LV·WPP** |

- 출처: Google Fonts (https://fonts.google.com/specimen/DM+Serif+Display · https://fonts.google.com/specimen/DM+Sans)
- 라이선스: SIL Open Font License 1.1 (https://openfontlicense.org/) — 임베드·재배포 허용, 서체 자체 판매 금지.
- D안(쿼터바운드)은 위 6개를 더 쓴다(2026-12-05 확정). 모두 Google Fonts OFL 1.1.
- v2용 4개만 두던 이유: 표지 조판이 쓰는 위계가 이 4개이고, 나머지 굵기는 PDF 임베드 용량만 늘린다.
- 다른 서체를 쓰려면 `build_cover.py --font-dir <폴더>` 로 같은 파일 이름 규칙(`DMSans-normal-<굵기>.ttf` · `DMSerifDisplay-normal-400.ttf`)을 맞춰 넘긴다.
