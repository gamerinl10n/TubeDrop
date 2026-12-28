# TubeDrop privacy policy

This policy describes the Windows application in v1.6.0. TubeDrop has no developer-operated analytics service. It does not import browser cookies.

## Local data and deletion

TubeDrop stores preferences, the queue, selections and up to 1,000 recent save records in `%LOCALAPPDATA%\TubeDrop\queue.json`. These may include video IDs, titles, channels, dates, formats and local paths. Clearing the queue leaves saved files and separate history intact. To remove all stored preferences and records, close TubeDrop and delete queue.json. Remove downloaded media, partial files and update archives separately.

## Network activity

- **Startup and updates.** By default the app checks GitHub for a new release at launch. Disable the startup check in Tools. App downloads require confirmation. Preparing or updating helpers contacts GitHub and its file hosts. These requests can disclose your IP address, request time, client version and requested resource. See the [GitHub privacy statement](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement).
- **Video services.** Adding links, requesting details and saving media sends URLs or identifiers to YouTube and its delivery services. Displaying a queue, including a restored queue, can request thumbnails from i.ytimg.com using video IDs. Google receives network data such as your IP address. See the [Google privacy policy](https://policies.google.com/privacy).
- **Helper programs.** TubeDrop uses yt-dlp to request metadata and media, Deno for script execution and FFmpeg/ffprobe for media processing. See [helper sources and licensing](https://github.com/gamerinl10n/TubeDrop/blob/master/HELPERS.md). Opening a link in your browser uses that browser's own session and privacy settings.

[GitHub Issues](https://github.com/gamerinl10n/TubeDrop/issues) is public. Remove identifying details and private links before posting. [Code signing policy](https://github.com/gamerinl10n/TubeDrop/blob/master/SIGNING.md)
