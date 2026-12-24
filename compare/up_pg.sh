#!/bin/bash
mkdir -p /run/postgresql
chown postgres:postgres /run/postgresql
chmod 755 /run/postgresql
if ! pg_isready -h 127.0.0.1 -p 5432 >/dev/null 2>&1; then
  su - postgres -c "/usr/bin/pg_ctl -D /var/lib/postgres/data -l /tmp/pg.log -o '-k /run/postgresql -c listen_addresses=127.0.0.1' start" >/dev/null 2>&1 || true
  sleep 2
fi
pg_isready -h 127.0.0.1 -p 5432
