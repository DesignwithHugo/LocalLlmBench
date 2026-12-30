# LocalLlmBench for Mac

A native Mac app that runs the bench. The bench code ships inside the app, and every change to your files is made by you, in the app.

- **Overview**: what the bench is doing, free disk, start and stop. The exact command it runs is shown.
- **Models**: every model in LM Studio with its size. Remove backs the model up to your Drive first.
- **Queue**: add a model to download (Hugging Face link or LM Studio id), and set which models are tested first.
- **Activity**: every change made from the app, with its backup, and Undo for settings and queue changes.
- **Bench log**: the bench's own log, live.
- **Settings**: the bench data folder, the model backup folder, every bench setting in config.json, and updates.

Nothing outside the Mac can change files: there is no remote inbox. New bench code arrives only as a new version of the app, signed with the project's key (see Updates).

## Safety and privacy

The app is built so that anyone can run it on their own Mac, and so that running it exposes nothing of the people who publish it.

- **Nothing leaves your Mac.** No account, no analytics, no crash reports. The only network use: LM Studio on your own Mac (`127.0.0.1`), model downloads that LM Studio (or the bench, for a few extra GGUF files) makes from Hugging Face, one update check a day against this repository's GitHub releases (no system profile is sent), and a check of the bench code's file hashes against this repository's public listing, which only reads. Model backups are plain file copies into a folder you choose.
- **No hidden commands.** The app runs one command, shown on the Overview page. Every change it makes to your files is one you make with a button; it is backed up first and listed under Activity. Nothing outside your Mac can send it a change.
- **Code that a model writes runs in a locked box.** Coding tests run the model's code in the macOS sandbox: no network, no reading your home folder or external drives, no writing outside a temporary folder, no API keys or tokens, and a time, CPU and file-size limit that ends the whole process group (`sandbox.py`, tested with real escape attempts on a Mac in CI). Without the sandbox, the code is not run.
- **Models come only from Hugging Face or LM Studio.** A download must be a `https://huggingface.co/` link or an LM Studio id; anything else is refused, in the app and again in the bench. LM Studio loads model weights (GGUF or MLX); the bench never runs code from a model repository.
- **Your files stay yours.** Models are backed up before they go to the Trash (never deleted outright), the model the bench is testing can't be removed, and `protect_models` in config.json keeps any model you name. The LM Studio token file is kept readable by you only.
- **Updates can't be swapped.** An update is installed only if both the update feed and the zip carry valid signatures from the project's key, the feed names this app, and the zip is checked before it is unpacked. Installer packages are refused.
- **For the publisher.** The private update key lives only in a GitHub secret; the build itself sees only the public key, the GitHub token is given only to the steps that publish, and every build tool and action is pinned to a reviewed version. The repository holds no personal data, tokens or machine paths, and the app's defaults are generic.

## Model backups

A model is copied to the model backup folder, and the copy's size is checked, before the model goes to the Trash. Without a backup folder, removing a model is refused. Choose the folder in Settings; if a Google Drive for desktop folder named `My Drive/04 Assets/AI models backup` already exists on the Mac, it is used until you choose another. One folder per model (named after the model's repo folder). The bench's own delete list (`data/delete_when_done.json`) also waits for `"backed_up": true`.

## Install

1. Download [LocalLlmBench.zip](https://github.com/DesignwithHugo/LocalLlmBench/releases/latest/download/LocalLlmBench.zip), unzip it, and move `LocalLlmBench.app` to Applications.
2. The first time, open it, then go to **System Settings > Privacy & Security** and click **Open Anyway** (on macOS 14 you can also right-click the app and choose **Open**). macOS asks because the app is not notarized by Apple yet: it is signed only for updates (see Updates). The code it runs is all in this repository.
3. In Settings, check the bench folder (default `~/LocalLlmBench`) and choose the model backup folder. If LM Studio's server asks for an API token, put it as the only line of `lmstudio_token.txt` in the bench folder.
4. If a bench is already running from Terminal, the app shows it; stop it there or from the app, then start it from the app.

The app needs an Apple Silicon Mac, macOS 14 or later, LM Studio and Python 3 (python.org or Homebrew), the same as the bench.

## Where things live

- App and bench code: `/Applications/LocalLlmBench.app` (code in `Contents/Resources/bench`).
- Config, results, logs: the bench data folder (default `~/LocalLlmBench`), passed to the bench as `LOCALLLMBENCH_HOME`. Older copies of the code in that folder are no longer used.
- Activity log: `data/app_activity.jsonl`; backups of changed files: `data/app_backups/<change>`.

## Updates

Every change merged to main that touches the app or the bench code is released automatically (`.github/workflows/auto-release.yml`, version `app/VERSION` + run number), so fixes reach the Mac as normal app updates. The app checks the latest GitHub release once a day ([Sparkle](https://sparkle-project.org)) and offers the update; you choose when to install. An update is installed only if `appcast.xml` is itself signed and carries a valid EdDSA signature for the zip, both made with the private key kept in the repository secret `SPARKLE_ED_PRIVATE_KEY` (`scripts/sparkle_sign.py`). The matching public key is built into the app at release time; the build never sees the private key. Without that secret, no release is made (so every published version can update itself); releases start on their own within the hour after the secret is added.

## Build

`cd app && swift test && scripts/bundle.sh` on a Mac with Xcode. CI builds and tests every change (`.github/workflows/app.yml`); publishing a GitHub release attaches the built app to it.
