# App icon

Playset brand (navy ink #252538, action lavender #4E4E76, lavender paper #F3F3FB, hard offset navy shadows, no glow). `playset.py` draws the icon (a measuring gauge on a lavender-paper squircle) as SVG; `python3 playset.py && python3 playset.py small && node render.js` renders `AppIcon.png` (1024 px master) and `AppIcon-small.png` (simplified master for 16 and 32 px: no ticks, thicker band). `scripts/bundle.sh` turns both into `AppIcon.icns`. `icon.py` is the earlier dark gauge, kept for reference.
