#!/bin/bash
# Entorno del servidor Blood (se ejecuta dentro de WSL).
export BLOOD_BUILD_DIR="${BLOOD_BUILD_DIR:-/root/port/bloodbase}"
export PG_ADMIN_URL="${PG_ADMIN_URL:-postgres://postgres:postgres@localhost:5432/postgres}"
export RUSTBASE_ADMIN_TOKEN="${RUSTBASE_ADMIN_TOKEN:-e2e-admin-token-0123456789abcdef0123456789}"
export RUSTBASE_DATA_DIR="${RUSTBASE_DATA_DIR:-$BLOOD_BUILD_DIR/data}"
export RUSTBASE_BIND="${RUSTBASE_BIND:-0.0.0.0:8080}"
