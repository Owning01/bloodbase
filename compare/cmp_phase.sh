#!/bin/bash
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
python3 cmp_run.py "$1" > /tmp/cmp_$1.out 2>&1
echo "exit=$?"
cat /tmp/cmp_$1.out | head -120
