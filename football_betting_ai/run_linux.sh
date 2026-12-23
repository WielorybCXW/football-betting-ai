#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e '.[test]'
[ -f .env ] || cp .env.example .env
python -m app.cli init-db
printf '\nEdytuj .env, a następnie uruchom: python -m app.cli bot\n'
