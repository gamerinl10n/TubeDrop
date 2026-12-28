# TubeDrop for Windows

TubeDrop is an MIT-licensed desktop app for managing authorized YouTube downloads. Add a video, a playlist or a channel’s Videos tab, filter the results, and save selected items. The interface supports English, Korean and Simplified Chinese. Only save material you have permission to download and follow the service terms.

## Download

[Full ZIP](https://github.com/gamerinl10n/TubeDrop/releases/download/v1.6.0/TubeDrop-1.6.0-Windows-x64-Full.zip) · [Lite ZIP](https://github.com/gamerinl10n/TubeDrop/releases/download/v1.6.0/TubeDrop-1.6.0-Windows-x64-Lite.zip) · [Checksums and sources](https://github.com/gamerinl10n/TubeDrop/releases/tag/v1.6.0)

**Version 1.6.0 is unsigned.** TubeDrop is seeking SignPath Foundation support for future builds. See the [Code signing policy](https://github.com/gamerinl10n/TubeDrop/blob/master/SIGNING.md) and [Privacy policy](https://github.com/gamerinl10n/TubeDrop/blob/master/PRIVACY.md).

1. On Windows x64, extract the entire archive to a new writable folder. Keep `_internal` beside `TubeDrop.exe`. Full includes the [helper tools](https://github.com/gamerinl10n/TubeDrop/blob/master/HELPERS.md). Lite retrieves them on request.
2. Start TubeDrop, select English and, for Lite, choose **Tools → Get tools**. Paste one URL per line and choose **Add links**. Use a playlist URL for the whole list. A watch URL adds one video.
3. Filter by title, channel, date or duration. Check the rows you want and review the format, destination and number of simultaneous jobs before saving. Stopped jobs must be selected again.
4. To update, close TubeDrop and extract the new version into another folder. To uninstall, close the app and remove its extracted folder. Keep any media you want first. See the privacy policy for separate local records.

Compare the output of `Get-FileHash .\TubeDrop-1.6.0-Windows-x64-Full.zip -Algorithm SHA256` in PowerShell with the matching line in SHA256SUMS.txt. A checksum alone does not identify the publisher.

## Development and support

Use Python 3.12 on Windows. Install dependencies with `python -m pip install -r requirements.txt`, run `python -m unittest -v`, then run `python brand.py` and `python TubeDrop.py`. The [Windows workflow](https://github.com/gamerinl10n/TubeDrop/actions/workflows/windows.yml) checks both extracted editions. [Report problems](https://github.com/gamerinl10n/TubeDrop/issues) with your version and reproduction steps. Remove local paths, account details and private URLs.
