# LocalLlmBench for Mac

A native Mac app that runs the bench and is the only way its files change.

- **Overview**: what the bench is doing, free disk, start and stop. The exact command it runs is shown.
- **Changes**: proposals to change files (code updates, settings, removing a model). Each lists exactly which files it touches. Nothing happens until you press Approve. Every changed file is backed up first, and Undo puts it back.
- **Activity**: every file the app changed, with its backup.
- **Bench log**: the bench's own log, live.
- **Settings**: the bench folder, and the model backup folder.

## Model backups

A model is copied to the model backup folder, and the copy's size is checked, before the model goes to the Trash. Without a backup folder, removing a model is refused. It defaults to the shared library in Google Drive for desktop, `My Drive/04 Assets/AI model backups`, one folder per model (named after the model's repo folder), the same layout used on other Macs. The bench's own delete list (`data/delete_when_done.json`) also waits for `"backed_up": true`.

## Install

1. Download `LocalLlmBench.zip` from the latest release on GitHub, unzip it, and move `LocalLlmBench.app` to Applications.
2. The first time, right-click the app and choose **Open** (it is not notarized yet).
3. In Settings, check the bench folder (default `~/LocalLlmBench`) and choose the model backup folder.
4. If a bench is already running from Terminal, the app shows it; stop it there or from the app, then start it from the app.

The app needs macOS 14 or later and Python 3 (python.org or Homebrew), the same as the bench.

## Proposals

Proposals live in `proposals/` in this repository: `index.json` lists ids, and `<id>.json` holds one:

```json
{"id": "2026-12-20-example", "title": "Short title", "why": "Why this helps", "created": "2026-12-20",
 "actions": [
   {"kind": "replace_file", "path": "bench.py", "url": "https://raw.githubusercontent.com/DesignwithHugo/LocalLlmBench/<commit>/bench.py", "sha256": "<hash>"},
   {"kind": "json_set", "path": "config.json", "key": "priority", "value": ["qwen4"]},
   {"kind": "json_append", "path": "data/invalidate.json", "value": {"model": "m", "test_prefix": "q:", "before": "2026-12-20T00:00:00", "why": "..."}},
   {"kind": "trash_model", "path": "publisher/Model-GGUF", "bytes": 36000000000}
 ]}
```

Paths can't leave the bench folder (or `~/.lmstudio/models` for models); downloads must be https and match their sha256, or nothing in the proposal is applied.

## Build

`cd app && swift test && scripts/bundle.sh` on a Mac with Xcode. CI builds and tests every change (`.github/workflows/app.yml`); publishing a GitHub release attaches the built app to it.
