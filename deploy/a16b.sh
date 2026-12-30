#!/usr/bin/env bash
# A1.6B only. The launcher's command installs the watchdog before running this.
set -euo pipefail
: "${VEKTR_COMMIT:?}" "${A16B_BATCH:?}" "${HF_TOKEN:?}"
export PIP_BREAK_SYSTEM_PACKAGES=1 PIP_DISABLE_PIP_VERSION_CHECK=1
command -v git >/dev/null || { apt-get update -qq && apt-get install -y -qq git; }
[ -d /workspace/Vektr64/.git ] || git clone -q https://github.com/irom77/Vektr64.git /workspace/Vektr64
cd /workspace/Vektr64
git checkout -q "$VEKTR_COMMIT"
test "$(git rev-parse HEAD)" = "$VEKTR_COMMIT"
python3 -m pip install -q -e ops
python3 -m pip install -q --no-deps -e trainer
python3 -m pip install -q 'numpy>=2' zstandard
exec python3 -m vektr_ops.a16b worker
