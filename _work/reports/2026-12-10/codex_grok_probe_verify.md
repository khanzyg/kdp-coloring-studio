읽은 스킬: 아스트라 플레이북

# 그록 미디어 프로브 실파일 검증

2026-12-10 KST. [09:29 그록 회의록](../../../docs/01-meeting-notes/2026-12-10-mungchi-Probe-grok-media-tools-only-council.md)에 기록된 세션 경로에서 아래 네 파일을 직접 검사했다.

| 세션 상대경로 | Get-Item | ffprobe 종료 코드 |
| --- | --- | ---: |
| images/probe-grok-still.jpg | 경로 없음 | 1 |
| images/1.jpg | 경로 없음 | 1 |
| videos/1.mp4 | 경로 없음 | 1 |
| videos/2.mp4 | 경로 없음 | 1 |

각 절대경로에 대해 다음 명령을 실행했다.

```powershell
Get-Item -LiteralPath $path
ffprobe -v error -show_entries 'format=size,duration:stream=codec_name,width,height' -of json $path
```

네 파일 모두 ffprobe 오류 원문은 경로 뒤에 `No such file or directory`였다. 저장소, Windows 임시 폴더, 기본 그록 세션 폴더에서 원본 스틸 이름과 세션 ID로 식별할 수 있는 사본도 찾지 못했다. 실행기는 종료 시 격리 임시 폴더 정리를 시도한다(`scripts/local_council.py:1544`). 실제 삭제 시점은 확인되지 않았다.

도구의 저장 성공 보고만 남았다. 바이트 크기, 픽셀 크기, 코덱, 영상 길이와 재생 여부는 확인할 수 없다. 다음 프로브에서는 세션 종료 전에 네 미디어 파일을 지속되는 작업 폴더로 복사한 뒤 검사한다.
