set -eo pipefail
python3 tmp/pdfs/calib/report.py
O="$PWD/output/pdf/Carbon-Packing-20261213"
D="$PWD/tmp/pdfs/calib"
google-chrome --headless --disable-gpu --no-first-run --disable-background-networking --disable-extensions --user-data-dir="$D/browser" --no-pdf-header-footer --print-to-pdf="$O.pdf" "file://$O.html" > "$D/chrome.log" 2>&1
pdfinfo "$O.pdf" |grep -E 'Pages|File size'
pdftotext -layout "$O.pdf" "$D/p.txt"
pdftoppm -scale-to 590 -png "$O.pdf" "$D/check"
