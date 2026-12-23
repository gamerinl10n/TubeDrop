# TubeDrop

Windows 10/11 x64용 YouTube 일괄 저장 도구입니다. 한국어 화면에서 링크를 한꺼번에 조회하고 필요한 영상만 골라 저장합니다.

## 실행 준비

[Windows portable 실행 기록](https://github.com/gamerinl10n/TubeDrop/actions/workflows/windows.yml)에서 성공한 실행의 Artifacts에 있는 TubeDrop-Windows-x64를 받아 압축을 풉니다. 앱은 서명되지 않은 시험 버전입니다. 회사 기기는 사내 정책을 먼저 확인하세요.

**TubeDrop.exe → 도구 준비 → 확인**을 누르면 최신 보조 파일을 GitHub에서 받아 앱과 같은 폴더에 둡니다. 첫 준비에는 인터넷과 폴더 쓰기 권한이 필요합니다. 새 파일은 크기와 SHA-256을 대조합니다. 기존 파일은 검증하거나 덮어쓰지 않으므로 신뢰할 수 있는 빈 폴더에서 시작하세요. 목록 조회 시에도 누락 파일 준비를 제안합니다.

자동 준비가 어렵다면 다음 표를 참고해 수동으로 준비할 수 있습니다. 시스템 설치나 PATH 변경은 필요 없습니다. 외부 도구는 이 저장소의 라이선스에 포함되지 않습니다.

| 공식 배포처 | 필요한 파일 |
| --- | --- |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp/releases/latest) | yt-dlp.exe |
| [Deno](https://github.com/denoland/deno/releases/latest) | deno-x86_64-pc-windows-msvc.zip 안의 deno.exe |
| [FFmpeg Windows 빌드](https://www.gyan.dev/ffmpeg/builds/) | release essentials ZIP의 bin 폴더 안 ffmpeg.exe와 ffprobe.exe |

## 사용법

1. TubeDrop.exe를 열고 영상, 재생목록 또는 채널 주소를 한 줄에 하나씩 붙여넣습니다.
2. **목록 불러오기**를 누릅니다. 채널은 일반 동영상 탭을 조회합니다. 영상 링크에 list가 붙어 있어도 한 편만 조회하므로 전체 목록은 /playlist?list= 주소를 사용하세요.
3. 원하는 행을 클릭하거나 **전체 선택**을 누릅니다. 기본값은 선택 없음입니다.
4. 1080p 또는 720p 상한, 최고 화질, MP3, 한국어·영어 SRT 자막 중 하나를 고릅니다. 화질 상한은 원본에 따라 달라집니다.
5. 저장 폴더를 확인하고 **선택 항목 저장**을 누릅니다. 진행 막대는 처리한 항목 수를 표시합니다.

완료 기록은 저장 폴더의 .tubedrop-형식.txt에 남습니다. 파일을 지운 뒤 다시 받으려면 새 폴더를 선택하세요. 자막은 기존 파일 덮어쓰기를 방지합니다. 중지하면 부분 파일이 남을 수 있습니다. 오류 보기에는 최근 오류 5건이 나타납니다.

본인 소유 또는 다운로드 허가를 받은 자료에 한해 서비스 약관을 준수하여 사용하세요. 로그인, 쿠키 가져오기, 비공개 콘텐츠 접근을 지원하지 않습니다.

## 개발

Windows Python 3.12 (Tk 포함)에서 실행합니다.

```powershell
python -m unittest -v
python TubeDrop.py
python -m pip install pyinstaller==6.16.0
python -m PyInstaller --onefile --windowed TubeDrop.py
```

빌드 결과는 dist/TubeDrop.exe입니다. 앱의 도구 준비를 이용하세요. GitHub Actions에서는 실제 영상을 저장하지 않고 테스트 및 실행 창 시작·종료를 검사합니다.
