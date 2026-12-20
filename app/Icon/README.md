# App icon

`icon.py` draws the icon (a measuring gauge on a macOS squircle) as SVG; `python3 icon.py && python3 icon.py small && node render.js` renders `AppIcon.png` (1024 px master) and `AppIcon-small.png` (simplified master for 16 and 32 px: no ticks, thicker arc). `scripts/bundle.sh` turns both into `AppIcon.icns`.
