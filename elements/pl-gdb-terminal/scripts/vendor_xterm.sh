#!/bin/bash
# Downloads xterm.js and its fit (auto-resize) add-on into the element so PrairieLearn serves it itself instead of
# the page loading it from a CDN. Run once (needs internet), then commit the files.
set -euo pipefail
VERSION="5.3.0"      # keep in sync with XTERM_VERSION in pl-gdb-terminal.py
FIT_VERSION="0.8.0"  # keep in sync with FIT_VERSION in pl-gdb-terminal.py
DEST="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/clientFilesElement"
BASE="https://cdn.jsdelivr.net/npm/xterm@${VERSION}"

mkdir -p "$DEST"
curl -fsSL -o "$DEST/xterm.js"  "$BASE/lib/xterm.js"
curl -fsSL -o "$DEST/xterm.css" "$BASE/css/xterm.css"
curl -fsSL -o "$DEST/xterm-addon-fit.js" "https://cdn.jsdelivr.net/npm/xterm-addon-fit@${FIT_VERSION}/lib/xterm-addon-fit.js"

echo "Downloaded xterm ${VERSION} and xterm-addon-fit ${FIT_VERSION} into $DEST"
( cd "$DEST" && (sha256sum xterm.js xterm.css xterm-addon-fit.js 2>/dev/null || shasum -a 256 xterm.js xterm.css xterm-addon-fit.js) )
echo "Commit these files with the element. The element uses them automatically."
