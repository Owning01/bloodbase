#!/bin/bash
DIR="$(cd "$(dirname "$0")" && pwd)"
bash "$DIR/fresh_part1.sh"
source "$DIR/../compare/env.sh"
restart() {
  pkill -x bloodbase 2>/dev/null || true
  sleep 1
  (cd "$BLOOD_BUILD_DIR" && nohup ./bloodbase serve > /tmp/rb.log 2>&1 &)
  sleep 2
  curl -sS -m 5 http://127.0.0.1:8080/healthz >/dev/null
}
cd "$DIR"
restart
python3 test_part2.py > /tmp/part2.out 2>&1
echo "PART2: PASS=$(grep -c '\[PASS\]' /tmp/part2.out) FAIL=$(grep -c '\[FAIL\]' /tmp/part2.out)"
grep '\[FAIL\]' /tmp/part2.out | head -20
restart
python3 test_part3.py > /tmp/part3.out 2>&1
echo "PART3: PASS=$(grep -c '\[PASS\]' /tmp/part3.out) FAIL=$(grep -c '\[FAIL\]' /tmp/part3.out)"
grep '\[FAIL\]' /tmp/part3.out | head -20
tail -1 /tmp/part3.out
