#!/usr/bin/env bash
# Download the 3-, 4- and 5-piece Syzygy tables (about 1 GB, 290 files) into bot/syzygy.
# Files already there are skipped, so it is safe to rerun after an interruption.
set -euo pipefail
cd "$(dirname "$0")/.."

BASE="https://tablebase.lichess.ovh/tables/standard"
DEST="bot/syzygy"
EXPECTED=290
mkdir -p "$DEST"

for set in 3-4-5-wdl 3-4-5-dtz; do
    names=$(curl -fsSL --retry 3 -A vektr-ops "$BASE/$set/" | grep -oE '[A-Za-z0-9]+\.rtb[wz]' | sort -u)
    for name in $names; do
        [ -s "$DEST/$name" ] && continue
        curl -fsSL --retry 3 -A vektr-ops -o "$DEST/$name.part" "$BASE/$set/$name"
        mv "$DEST/$name.part" "$DEST/$name"
    done
done

count=$(find "$DEST" -maxdepth 1 \( -name '*.rtbw' -o -name '*.rtbz' \) | wc -l)
echo "syzygy: $count of $EXPECTED files"
[ "$count" -ge "$EXPECTED" ] || exit 1
