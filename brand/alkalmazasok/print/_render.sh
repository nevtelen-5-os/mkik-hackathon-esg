#!/bin/sh
# Egyszerre egy Chrome fut; a végén egy sem marad.
cd "$(dirname "$0")"
CH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
P=$(pwd)
TMP=$(mktemp -d)
r() { "$CH" --headless=new --disable-gpu --hide-scrollbars --user-data-dir="$TMP" --virtual-time-budget=2000 --window-size=$2,$3 --screenshot="$P/$1.png" "file://$P/$1.html" >/dev/null 2>&1; }
r dia_cim 1920 1080
r dia_szam 1920 1080
r nevjegy 2400 1500
r avatar 1080 1080
r linkedin_boritas 1584 396
rm -rf "$TMP"
