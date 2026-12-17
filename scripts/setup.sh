#!/bin/sh
# Installs what the app needs into .venv, inside this folder.
set -e
cd "$(dirname "$0")/.."

PYTHON=""
for name in python3.13 python3.12 python3.14 python3.11 python3.10 python3; do
    if command -v "$name" >/dev/null 2>&1 &&
        "$name" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
        PYTHON="$name"
        break
    fi
done

if [ -z "$PYTHON" ]; then
    echo ""
    echo "  Python 3.10 or newer is needed."
    if [ "$(uname)" = "Darwin" ]; then
        echo "  Download it from https://www.python.org/downloads/ and install it like any app."
    else
        echo "  Install it with:  sudo apt install python3 python3-venv"
    fi
    echo "  Then run the same command again."
    echo ""
    exit 1
fi

echo "Setting up. This takes a minute, only the first time."
# A copied or half-made .venv does not work, so always start clean.
rm -rf .venv
if ! "$PYTHON" -m venv .venv >/dev/null 2>&1; then
    rm -rf .venv
    echo ""
    echo "  One more piece is needed. Run:  sudo apt install python3-venv"
    echo "  Then run the same command again."
    echo ""
    exit 1
fi
if ! .venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt; then
    echo ""
    echo "  The download did not finish. Check your internet connection and try again."
    echo ""
    exit 1
fi
touch .venv/.ready
echo "Ready."
