#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(realpath "$0")")"
python3 -m unittest discover -s tests -p 'test_*.py' -v
if [[ ${1:-} == --python-only ]]; then exit 0; fi
[[ -x .build/gordian-engine ]] || { echo 'Run ./build.sh first for native semantic tests.' >&2; exit 1; }
state=$(mktemp -d)
trap 'rm -rf -- "$state"' EXIT
for fixture in structural original extended contexts; do
    args=()
    if [[ $fixture == contexts ]]; then args+=(--tests --package context-lab); fi
    ./gordian extract --frontend rust "tests/$fixture" --output "$state/$fixture" --trust-workspace --offline "${args[@]}"
    python3 tests/verify_live.py "$state/$fixture" "$fixture"
    ./gordian verify "$state/$fixture"
done
./gordian extract --frontend rust tests/structural --output "$state/repeat" --trust-workspace --offline
cmp "$state/structural/snapshot.json" "$state/repeat/snapshot.json"
cmp "$state/structural/vault/dependencies.json" "$state/repeat/vault/dependencies.json"
diff -r "$state/structural/vault" "$state/repeat/vault"
./gordian export "$state/extended" --output "$state/exported"
diff -r "$state/extended/vault" "$state/exported"
for lens in combined behaviour structure api; do
    ./gordian analyse "$state/structural" --lens "$lens"
    ./gordian verify "$state/structural" --analysis "$state/structural/analysis-$lens.json"
    ./gordian export "$state/structural" --analysis "$state/structural/analysis-$lens.json" --output "$state/grouped-$lens"
done
./gordian audit "$state/structural" --analysis "$state/structural/analysis-behaviour.json" --max-lines 200
./gordian verify "$state/structural" --analysis "$state/structural/analysis-behaviour.json" --audit "$state/structural/audit-community.json"
./gordian export "$state/structural" --analysis "$state/structural/analysis-behaviour.json" --audit "$state/structural/audit-community.json" --output "$state/audited"
./gordian audit "$state/structural" --analysis "$state/structural/analysis-combined.json" --seams
./gordian verify "$state/structural" --audit "$state/structural/audit-seams.json"
./gordian context "$state/structural" --file src/lib.rs --lens behaviour --format json --output "$state/briefing.json"
./gordian context "$state/structural" --file src/lib.rs --detail evidence --max-bytes 8192 --output "$state/evidence.md"
./gordian context "$state/structural" --file src/lib.rs --detail complete --output "$state/complete.json"
python3 - "$state/briefing.json" "$state/evidence.md" "$state/complete.json" <<'PYTEST'
import json,sys
from pathlib import Path
brief,evidence,complete=map(Path,sys.argv[1:])
assert brief.stat().st_size <= 4096 and evidence.stat().st_size <= 8192
assert json.loads(brief.read_bytes())['summary']['source_lines']==0
assert json.loads(complete.read_bytes())['summary']['omitted_records']==0
PYTEST
echo 'PASS native witnesses, structural repeat, independent export, four lenses, audit and context workflow'   
