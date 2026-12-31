#!/usr/bin/env bash
# From repository root. Restart this same command after an interruption.
set -eu
state=state/time-matches
mkdir -p "$state"
exec 9>"$state/run.lock"
flock -n 9
py=ops/.venv/bin/python
"$py" regression/time/calibrate.py
play() {
    "$py" regression/a2/matches/run.py adapt_time --state "$state" "$@"
}
play --smoke
play
if ! tail -1 "$state/adapt_time.jsonl" | grep -q '"decision": "reject"'; then
    play --confirm
fi
(cd engine && cargo test --release) >"$state/cargo.log" 2>&1 &
rust=$!
"$py" -m pytest ops/tests regression/{openings,losses,replies,a2} >"$state/pytest.log" 2>&1 &
python_tests=$!
status=0
wait "$rust" || status=1
wait "$python_tests" || status=1
echo "Tests finished with status $status"
exit "$status"
