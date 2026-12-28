# TubeDrop

[English guide](https://github.com/gamerinl10n/TubeDrop/blob/master/README.en.md) · [Code signing policy](https://github.com/gamerinl10n/TubeDrop/blob/master/SIGNING.md) · [Privacy policy](https://github.com/gamerinl10n/TubeDrop/blob/master/PRIVACY.md)

TubeDrop v1.6.0은 서명되지 않은 배포본입니다. 향후 버전을 위한 SignPath Foundation 무료 서명을 준비하고 있습니다.

처음 사용한다면 **Windows x64 전체판(Full)**을 받으세요. 영상 링크를 붙여 넣고 **목록 추가 → 항목 선택 → 선택 항목 저장** 순서로 진행합니다.
ZIP을 모두 풀고 `_internal` 폴더를 실행 파일과 같은 위치에 유지하세요. Qt 라이선스 안내는 NOTICES.txt에 포함됩니다.

**Windows x64 · 한국어 / English / 简体中文**

[최신 버전 받기](https://github.com/gamerinl10n/TubeDrop/releases/latest) · [변경 기록](CHANGELOG.md) · [문제 신고](https://github.com/gamerinl10n/TubeDrop/issues)

YouTube 영상과 재생목록, 채널의 일반 동영상 탭을 한 목록에서 관리하는 Windows 데스크톱 앱입니다. 본인에게 다운로드 권한이 있는 자료에만 사용하고 서비스 약관을 준수하세요.

## 시작하기

1. Releases에서 TubeDrop-1.6.0-Windows-x64-Full.zip을 받아 쓰기 가능한 빈 폴더에 압축을 풀고 TubeDrop.exe를 실행합니다. 소스 코드 ZIP과 구분하세요.
2. 전체판은 보조 도구가 포함되어 바로 링크를 입력하면 됩니다. 경량판만 **도구 → 도구 준비**를 누르세요. 최초 준비는 고정 배포 주소와 SHA-256을 사용합니다. 보조 도구의 최신 버전은 수동 업데이트에서만 확인합니다. [보조 도구 및 소스](HELPERS.md)
3. 링크를 한 줄에 하나씩 입력하거나 텍스트로 끌어 놓고 **목록 추가**를 누릅니다. 전체 재생목록에는 /playlist?list= 주소를 사용합니다. watch 주소는 한 편만 가져옵니다.
4. 제목·채널, 최소 길이(분), 시작일(YYYYMMDD)로 필터링합니다. **선택**은 선택을 현재 결과로 교체합니다. 행을 클릭해 직접 고를 수도 있습니다.
5. 형식, 동시 작업 수(1~3), 파일명과 분류 방식, 폴더를 확인하고 **선택 항목 저장**을 누릅니다. 진행 중 링크를 더 추가하거나 실패한 영상만 재시도할 수 있습니다.

**English** — Unzip the Windows package in a writable folder, run TubeDrop.exe, choose English and select Get tools only for Lite. Paste one authorized YouTube URL per line, add links, select rows and choose Save selected.

**简体中文** — 将 Windows 压缩包解压到可写的空文件夹，运行 TubeDrop.exe，选择简体中文。仅精简版需点击“获取工具”。每行粘贴一个获授权的 YouTube 链接，添加列表，勾选后点击“下载所选”。

## 저장 방식

- MP4는 최고 화질 또는 720p·1080p 상한을 선택합니다. MP3 또는 한국어·영어 자막(SRT)만 받을 수도 있습니다. 자동 자막은 원본에서 제공하는 경우에만 가능합니다.
- 같은 폴더에 영상 ID와 형식이 일치하는 0바이트 초과 결과가 있으면 건너뜁니다. 파일을 옮기거나 지운 뒤 다시 저장할 수 있습니다. 채널을 다시 조회해 전체 선택하면 기존 결과를 건너뜁니다.
- 날짜 앞의 ≈는 추정값입니다. 제목·상태 위에 포인터를 두면 전체 제목과 전송 정보를 볼 수 있습니다. 선택 후 **상세 조회**를 누르면 현재 언어와 화질로 영상별 정보를 요청합니다. 원본에 정보가 없거나 번역 제목이 없으면 일부 값이 비거나 다른 언어로 보일 수 있습니다.
- 예상 전송량은 선택 형식의 스트림 크기를 우선하고, 모르면 720p 2Mbps, 1080p 4Mbps, MP3 160kbps로 추산합니다. 단위는 MiB/GiB입니다. 병합·변환 결과와 다를 수 있습니다. 진행률은 항목별 처리 비중 평균이며, 실패·중지된 항목도 처리가 끝난 건으로 계산합니다.
- 중지된 항목은 다음 실행에서 직접 다시 선택해 저장합니다. 자동으로 다운로드를 재개하지 않습니다. 부분 파일이 남을 수 있습니다.

## 개인정보와 문제 해결

- 목록·선택·설정은 %LOCALAPPDATA%\\TubeDrop\\queue.json에 저장합니다. 목록 비우기는 다운로드한 파일을 지우지 않습니다. 모든 설정을 초기화하려면 앱 종료 후 queue.json을 지웁니다.
- 링크 조회와 저장은 YouTube, 썸네일은 ytimg.com에 연결합니다. 도구 준비와 업데이트는 GitHub와 해당 파일 서버를 사용합니다. 계정 쿠키를 가져오거나 별도 분석 서버로 사용 기록을 보내지 않습니다.
- 도구 준비는 기존 파일을 보존합니다. **도구 → 도구 업데이트**는 최신 배포 파일을 새로 받아 SHA-256을 확인하고 기존 파일과 다른 항목을 교체합니다. **도구 → 앱 업데이트 확인**은 새 버전이 있을 때 릴리스 페이지를 안내합니다.
- 서명되지 않은 Windows 앱입니다. 회사 기기에서는 조직 정책에 따라 사용하세요. 허용되지 않은 경우 보안 설정을 변경하지 마세요.
- 오류 신고 시 개인 경로, 비공개 링크 및 계정 정보를 제거하고 앱 버전과 재현 순서를 적어 주세요.

## 개발과 검증

Python 3.12와 PySide6 Essentials가 필요합니다. Windows에서 아래 명령을 실행합니다.

```powershell
python -m pip install -r requirements.txt
python -m unittest -v
python brand.py
python TubeDrop.py
```

[Windows 빌드](.github/workflows/windows.yml)는 EXE의 선택·필터·언어 전환과 창 크기 변경을 검사합니다. 통합 검사는 직접 생성한 미디어를 로컬 HTTP 서버로 제공합니다. 외부 YouTube 서비스의 현재 가용성까지 보장하지 않습니다.

앱 소스는 MIT 라이선스입니다. 전체판에 포함되거나 경량판에서 받는 [yt-dlp](https://github.com/yt-dlp/yt-dlp), [Deno](https://github.com/denoland/deno), [FFmpeg Windows 빌드](https://github.com/GyanD/codexffmpeg)는 각 배포처의 라이선스를 따릅니다.

## YouTube 본인 확인

YouTube가 본인 확인을 요구하면 새 조회·저장 작업을 일시 정지합니다. 진행 중인 다른 작업은 끝날 수 있습니다. **본인 확인 → YouTube에서 열기**로 해당 링크를 확인하세요. 브라우저의 로그인 정보는 앱으로 전달되지 않으므로 같은 요청이 계속될 수 있습니다. 다시 시도하면 실패한 항목과 대기 중인 작업을 처리합니다. 중지를 누르면 남은 예약을 취소합니다. 계정 정보나 쿠키를 이슈에 올리지 마세요.

## 다운로드 관리

- 목록에서 우클릭해 한 건만 일시정지, 재개 또는 중지합니다. 실행 중인 작업을 멈추면 동시 저장 슬롯을 유지합니다. 앱을 닫으면 일시정지는 해제되며 다음 실행에서 다시 저장해야 합니다. 오래 멈춘 네트워크 연결은 끊길 수 있습니다.
- 도구 → 다운로드 기록에서 최근 파일 최대 1,000개의 폴더를 열거나 기록만 지울 수 있습니다. 목록과 별도로 로컬 queue.json에 저장됩니다. 같은 저장 위치 아래 같은 영상·형식의 기존 파일은 건너뜁니다.
- 시작 시 GitHub에서 새 버전을 확인합니다. 도구 메뉴에서 끌 수 있습니다. 동의하면 전체판 ZIP을 다운로드 폴더에 받고 SHA-256을 검사합니다. 앱을 닫고 새 폴더에 압축을 풀어 실행하세요.
