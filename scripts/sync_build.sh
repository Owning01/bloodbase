#!/bin/bash
# Copia src/ del repo al directorio de build en WSL y compila.
set -e
DIR="$(cd "$(dirname "$0")/.." && pwd)"
BUILD_DIR="${BLOOD_BUILD_DIR:-/root/port/bloodbase}"
mkdir -p "$BUILD_DIR/src"
cp "$DIR"/package.blood "$DIR"/package.lock "$BUILD_DIR/"
cp "$DIR"/src/*.blood "$BUILD_DIR/src/"
cd "$BUILD_DIR"
blood check
blood build
