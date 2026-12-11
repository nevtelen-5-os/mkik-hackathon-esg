#!/bin/zsh
# render.sh name W H
cd "${0:A:h}"
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --disable-gpu --hide-scrollbars --force-device-scale-factor=2 --window-size=$2,$3 --screenshot="$PWD/$1.png" "file://$PWD/$1.html" 2>/dev/null
