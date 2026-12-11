#!/bin/sh
# dia.html -> render/dia-N.png (teljes dia, 3840x2160) és render/fedo-N.png (ugyanaz átlátszó háttérrel,
# a mozgó aura-videó fölé). Egyszerre egy Chrome fut; a végén egy sem marad.
cd "$(dirname "$0")"
CH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
[ -x "$CH" ] || CH=$(ls -d "$HOME"/Library/Caches/ms-playwright/chromium-*/chrome-mac-arm64/"Google Chrome for Testing.app"/Contents/MacOS/"Google Chrome for Testing" 2>/dev/null | tail -1)
P=$(pwd); TMP=$(mktemp -d); mkdir -p render
N=$(grep -c '<section class="dia' dia.html)
shot() {  # $1 kimenet, $2 lekérdezés, $3 extra kapcsoló
  "$CH" --headless=new --disable-gpu --hide-scrollbars --use-mock-keychain --password-store=basic --user-data-dir="$TMP" \
    --virtual-time-budget=2000 --force-device-scale-factor=2 --window-size=1920,1080 $3 \
    --screenshot="$P/render/$1" "file://$P/dia.html?$2" >/dev/null 2>&1
}
i=1; while [ $i -le $N ]; do
  shot "dia-$i.png" "s=$i" ""
  [ -n "$FEDO" ] && shot "fedo-$i.png" "s=$i&o=1" "--default-background-color=00000000"
  i=$((i+1))
done
rm -rf "$TMP"
