# LocalLlmBench for Mac

A native Mac app that runs the bench. The bench code ships inside the app, and every change to your files is made by you, in the app.

- **Overview**: what the bench is doing, free disk, start and stop. The exact command it runs is shown.
- **Models**: every model in LM Studio with its size. Remove backs the model up to your Drive first.
- **Queue**: add a model to download (Hugging Face link or LM Studio id), and set which models are tested first.
- **Activity**: every change made from the app, with its backup, and Undo for settings and queue changes.
- **Bench log**: the bench's own log, live.
- **Settings**: the bench data folder, the model backup folder, every bench setting in config.json, and updates.

Nothing outside the Mac can change files: there is no remote inbox. New bench code arrives only as a new version of the app, signed with the project's key (see Updates).

## Model backups

A model is copied to the model backup folder, and the copy's size is checked, before the model goes to the Trash. Without a backup folder, removing a model is refused. It defaults to the shared library in Google Drive for desktop, `My Drive/04 Assets/AI models backup`, one folder per model (named after the model's repo folder), the same layout used on other Macs. The bench's own delete list (`data/delete_when_done.json`) also waits for `"backed_up": true`.

## Install

1. Download `LocalLlmBench.zip` from the latest release on GitHub, unzip it, and move `LocalLlmBench.app` to Applications.
2. The first time, right-click the app and choose **Open** (it is not notarized yet).
3. In Settings, check the bench folder (default `~/LocalLlmBench`) and choose the model backup folder.
4. If a bench is already running from Terminal, the app shows it; stop it there or from the app, then start it from the app.

The app needs macOS 14 or later and Python 3 (python.org or Homebrew), the same as the bench.

## Where things live

- App and bench code: `/Applications/LocalLlmBench.app` (code in `Contents/Resources/bench`).
- Config, results, logs: the bench data folder (default `~/LocalLlmBench`), passed to the bench as `LOCALLLMBENCH_HOME`. Older copies of the code in that folder are no longer used.
- Activity log: `data/app_activity.jsonl`; backups of changed files: `data/app_backups/<change>`.

## Updates

Every change merged to main that touches the app or the bench code is released automatically (`.github/workflows/auto-release.yml`, version `app/VERSION` + run number), so fixes reach the Mac as normal app updates. The app checks the latest GitHub release once a day ([Sparkle](https://sparkle-project.org)) and offers the update; you choose when to install. An update is installed only if `appcast.xml` carries a valid EdDSA signature for the zip, made with the private key kept in the repository secret `SPARKLE_ED_PRIVATE_KEY`. The matching public key is built into the app at release time. Without that secret, no release is made (so every published version can update itself); releases start on their own within the hour after the secret is added.

## Build

`cd app && swift test && scripts/bundle.sh` on a Mac with Xcode. CI builds and tests every change (`.github/workflows/app.yml`); publishing a GitHub release attaches the built app to it.
