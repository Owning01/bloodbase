#!/bin/bash
# Reinicia el servidor Blood con data/ limpia y corre test_part1.py.
DIR="$(cd "$(dirname "$0")" && pwd)"
bash "$DIR/../compare/up_pg.sh"
source "$DIR/../compare/env.sh"
pkill -x bloodbase 2>/dev/null || true
sleep 1
cd "$BLOOD_BUILD_DIR"
rm -rf data
nohup ./bloodbase serve > /tmp/rb.log 2>&1 &
sleep 2
curl -sS -m 5 http://127.0.0.1:8080/healthz; echo
cd "$DIR"
python3 test_part1.py > /tmp/part1.out 2>&1
tail -2 /tmp/part1.out
grep -c '\[PASS\]' /tmp/part1.out; grep '\[FAIL\]' /tmp/part1.out | head -20
