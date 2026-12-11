#!/bin/sh
# Landing-page image from deck_assets/result.png (macOS sips; 2880x1800 screenshot, top bar cropped off). Usage: sh dev/thumbs.sh
cd "$(dirname "$0")/.." && mkdir -p assets/landing && T=$(mktemp -d)
sips --cropToHeightWidth 1650 2320 --cropOffset 150 280 deck_assets/result.png --out $T/r.png >/dev/null
sips -s format jpeg -s formatOptions 72 --resampleWidth 1600 $T/r.png --out assets/landing/result.jpg >/dev/null
rm -rf $T
