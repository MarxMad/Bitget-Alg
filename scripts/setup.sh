#!/usr/bin/env bash
# Instala todo en un paso (macOS / Linux):  bash scripts/setup.sh
set -e
cd "$(dirname "$0")/.."
PY=$(command -v python3 || command -v python)
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else "Necesitas Python 3.10 o mayor")'
[ -d .venv ] || "$PY" -m venv .venv
.venv/bin/python -m pip install -q --upgrade pip
.venv/bin/python -m pip install -q -r requirements.txt
[ -f .env ] || cp .env.example .env
.venv/bin/python herramientas/check_conexion.py || true
echo
echo "Listo. Activa el entorno con:  source .venv/bin/activate"
echo "Prueba el bot en papel con:    python bot.py --once"
echo "Compara las estrategias con:   python backtest.py --todas"
