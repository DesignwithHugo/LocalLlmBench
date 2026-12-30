# Security

Please report security problems [privately](https://github.com/DesignwithHugo/LocalLlmBench/security/advisories/new), not in a public issue.

Only the latest release is supported. The app updates itself with signed releases.

The bench runs code that models write. It does so in the macOS sandbox (`sandbox.py`); a way out of that sandbox is exactly the kind of report we want. See [Safety and privacy](app/README.md#safety-and-privacy).
