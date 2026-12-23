# Windows preview

- [x] Start from an empty repository. Check for project instructions and open work.
- [x] Isolate URL and argv creation in engine.py. Keep UI and queue in TubeDrop.py.
- [x] Run one download at a time. Only the Tk thread changes selection and the window.
- [x] Keep the UI in one module because the event queue owns all progress updates.

Acceptance: deduplicate inputs, reject unrelated hosts, select before saving, distinguish output formats and archives, and handle missing helpers. Test with python -m unittest -v and TubeDrop.exe --smoke. Check a permitted sample separately before release.

Review: a subtitle request can succeed without creating a file. Check SRT presence and skip archive writes for subtitle requests. Windows login failed locally (1385). No push run appeared for the initial implementation. Use PR verification on Windows. No release approval implied.

## 0.2

Keep GitHub release downloads in portable.py. The UI requests permission and serializes setup with the queue. Preserve existing files and validate downloads before extraction. Verify digest rejection, repair, startup, actual upstream retrieval and four version commands on the Windows runner. Publish only the app, README and license in the test artifact. No external media request during CI.

Run 51367651349 exposed Windows console encoding failures in Korean progress reporting. Capture progress in tests and use UTF-8 for runner logs.

## 1.0 release

- [x] Trace the existing portable Windows PR and verify its base and head.
- [x] Split queue, desktop and packaging. Workers report events without accessing widgets.
- [x] Serialize settings writes and helper replacement. Limit transfers to three.
- [x] Bundle a single Windows app and publish only a tested artifact whose PR tree matches master.

Windows QA commands and the build recipe live in windows.yml. Verify unavailable output, cancellation, deduplication and recovery, loopback video and audio, packaged window startup and resizing. Live YouTube delivery is not a release test. The publish job compares both trees before promoting the ZIP, then downloads and hashes the published asset.
