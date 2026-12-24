#!/bin/bash
# Arranca el servidor Blood para la comparación.
# uso: restart_cmp.sh fresh|keep   (fresh borra data/ y las DBs de prueba)
DIR="$(cd "$(dirname "$0")" && pwd)"
MODE="${1:-keep}"
bash "$DIR/up_pg.sh" >/dev/null 2>&1 || true
if [ "$MODE" = "fresh" ]; then
for db in $(su - postgres -c "psql -Atc \"select datname from pg_database where datname like 'rb_compare%' or datname like 'rb_mcp%' or datname like 'rb_nort%' or datname like 'rb_temp%'\"" 2>/dev/null); do
  su - postgres -c "psql -Atc \"select pg_terminate_backend(pid) from pg_stat_activity where datname = '$db'\"" >/dev/null 2>&1
  su - postgres -c "dropdb --if-exists '$db'" >/dev/null 2>&1
done
fi
source "$DIR/env.sh"
pkill -x bloodbase 2>/dev/null
sleep 1
cd "$BLOOD_BUILD_DIR"
if [ "$MODE" = "fresh" ]; then rm -rf data; fi
nohup ./bloodbase serve > /tmp/rb.log 2>&1 &
for i in 1 2 3 4 5 6 7 8 9 10; do
  if curl -sf -m 2 http://127.0.0.1:8080/healthz >/dev/null 2>&1; then break; fi
  sleep 0.5
done
curl -s -m 3 http://127.0.0.1:8080/healthz; echo " blood-up"
