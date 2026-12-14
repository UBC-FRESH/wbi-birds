#!/usr/bin/env bash
# Stamp ui/index.html with a content hash of ui/app.js, then sync to the live service.
#
# The cache-busting query must change whenever app.js changes. Reusing a fixed stamp meant a
# fixed deploy could sit behind a cached copy of a broken one, which is exactly what happened
# on 2026-12-14: the restored renderSweep was deployed to the same ?v= URL and browsers kept
# the broken script.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
DEST="${PORTAL_DEST:-/srv/shared-data/gep/jupyterhub16-projects/wbi-portal}"

STAMP=$(sha256sum "$SRC/ui/app.js" | cut -c1-12)
sed -i "s/app\.js?v=[0-9A-Za-z]*/app.js?v=${STAMP}/" "$SRC/ui/index.html"
echo "stamped app.js?v=${STAMP}"

rsync -a --exclude 'ui/data' --exclude 'ui/tiles' --exclude '*.log' --exclude '__pycache__' \
  "$SRC/" "$DEST/"
echo "synced $SRC -> $DEST"
