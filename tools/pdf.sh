#!/bin/sh
# HTML -> PDF headless Chrome/Chromiummal (a böngésző a nyomtatás után kilép).  tools/pdf.sh be.html ki.pdf
set -u
be=$1; ki=$2
for c in "${CHROME:-}" "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
         "/Applications/Chromium.app/Contents/MacOS/Chromium" \
         "$(command -v chromium 2>/dev/null)" "$(command -v chromium-browser 2>/dev/null)" \
         "$(command -v google-chrome 2>/dev/null)"; do
  [ -n "$c" ] && [ -x "$c" ] && break
  c=""
done
if [ -z "$c" ]; then echo "PDF kihagyva: nincs Chrome/Chromium ($be nyomtatható)"; exit 0; fi
tmp=$(mktemp -d)
"$c" --headless --disable-gpu --no-first-run --no-pdf-header-footer --user-data-dir="$tmp" \
  --print-to-pdf="$ki" "file://$be" >/dev/null 2>&1
rm -rf "$tmp"
if [ -s "$ki" ]; then echo "PDF: $ki"; else echo "PDF nem készült ($c)"; exit 1; fi
