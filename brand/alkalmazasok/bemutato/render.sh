#!/bin/sh
# dia.html -> render/dia-N.png (3840x2160). Egyszerre egy Chrome fut; a végén egy sem marad.
cd "$(dirname "$0")"
CH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
[ -x "$CH" ] || CH=$(ls -d "$HOME"/Library/Caches/ms-playwright/chromium-*/chrome-mac-arm64/"Google Chrome for Testing.app"/Contents/MacOS/"Google Chrome for Testing" 2>/dev/null | tail -1)
P=$(pwd); TMP=$(mktemp -d); mkdir -p render
N=$(grep -c '<section class="dia' dia.html)
i=1; while [ $i -le $N ]; do
  "$CH" --headless=new --disable-gpu --hide-scrollbars --use-mock-keychain --password-store=basic --user-data-dir="$TMP" \
    --virtual-time-budget=2000 --force-device-scale-factor=2 --window-size=1920,1080 \
    --screenshot="$P/render/dia-$i.png" "file://$P/dia.html?s=$i" >/dev/null 2>&1
  i=$((i+1))
done
rm -rf "$TMP"
