#!/bin/bash
# Live demo on Studionet. Principal = throwaway test wallet; agent = portal agent test wallet address.
cd /workspace/genlayer-mandate-guard
C=../genlayer-builder/.worker_test_wallet.json
AGENT=$(python3 -c "import json;print(json.load(open('/home/box/.genlayer-portal/agent_wallet.json'))['address'])")
run() { echo "=== $*"; "$@"; }
run .venv/bin/python scripts/studionet.py --key-file $C --call register_mandate --args "[\"$AGENT\", \"Release-notes auditor agent\", [\"The release must include an experimental free-threaded build that can run without the GIL\", \"The free-threaded build must be the default build\", \"The release must include an experimental JIT compiler\"]]"
run .venv/bin/python scripts/studionet.py --key-file /home/box/.genlayer-portal/agent_wallet.json --call accept_mandate --args '[1]'
run .venv/bin/python scripts/studionet.py --key-file $C --call file_report --args '[1, "https://docs.python.org/3.13/whatsnew/3.13.html", "Official release notes for the version the agent shipped"]'
run .venv/bin/python scripts/studionet.py --key-file $C --call audit --args '[1, 1]'
run .venv/bin/python scripts/studionet.py --key-file $C --view get_report --args '[1, 1]'
run .venv/bin/python scripts/studionet.py --key-file $C --view get_agent_record --args "[\"$AGENT\"]"
