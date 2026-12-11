#!/bin/sh
# Regenerates the landing-page thumbnails from deck_assets (macOS sips; 2880x1800 screenshots). Usage: sh dev/thumbs.sh
cd "$(dirname "$0")/.." && mkdir -p assets/landing && T=$(mktemp -d)
sips --cropToHeightWidth 1000 1600 --cropOffset 240 640 deck_assets/start.png --out $T/s.png >/dev/null
sips --cropToHeightWidth 1000 1600 --cropOffset 210 170 deck_assets/result.png --out $T/r.png >/dev/null
sips -s format jpeg -s formatOptions 60 --resampleWidth 960 $T/s.png --out assets/landing/start.jpg >/dev/null
sips -s format jpeg -s formatOptions 60 --resampleWidth 960 $T/r.png --out assets/landing/result.jpg >/dev/null
