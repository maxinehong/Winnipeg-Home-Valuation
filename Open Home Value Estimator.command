#!/bin/zsh
# Double-click to open the Home Value Estimator in your browser.
# Browsers block pages opened straight from a file from reading their data files,
# so this serves the site folder on your own computer only (http://localhost:8765).
# Close this Terminal window to stop it.
cd "$(dirname "$0")/site" || exit 1
PORT=8765
( sleep 1; open "http://localhost:$PORT/home-value.html" ) &
echo "Home Value Estimator running at http://localhost:$PORT/home-value.html"
echo "Close this window to stop."
exec python3 -m http.server $PORT --bind 127.0.0.1
