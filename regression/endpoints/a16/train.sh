#!/usr/bin/env bash
# Run from the repository root with the A1.5 converted corpus.
set -euo pipefail
base=${BASE:-state/train/bootstrap-cpu/shards}
endpoints=${ENDPOINTS:-state/a15/endpoints}
initial=${INITIAL:-state/pilot/champ.vknn}
out=${OUT:-state/a16}
export OMP_NUM_THREADS=4
cmp "$endpoints/manifest.json" regression/endpoints/corpus/conversion.json
for arm in control targeted; do
    share=0
    if [[ $arm == targeted ]]; then share=0.01; fi
    uv run --project trainer python -m vektr_trainer.train \
        --shards "$base" --endpoints "$endpoints" --init "$initial" \
        --hidden 512 --seed 1 --steps 2500 --batch 4000 --checkpoint-s 30 \
        --endpoint-share "$share" --out "$out/$arm"
done
