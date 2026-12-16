#!/usr/bin/env bash
# Corre los dos bots en la misma terminal, en la MISMA cuenta (.env):
#   [VOLUMEN] volumen.py    → market maker: mucho volumen al menor costo
#   [ROI]     portafolio.py → tendencia en 20 criptos para el ROI (no toca el par del de volumen)
# Ctrl+C detiene los dos: el de volumen cierra su posición; el de ROI deja las suyas abiertas
# (al volver a correrlo las retoma).
#
# Uso:
#   bash torneo/ambos.sh            PAPEL (precios reales, órdenes simuladas)
#   bash torneo/ambos.sh --real     REAL
#
# Para cambiar valores, ponlos antes del comando:
#   PAR=BTCUSDT USDT=300 CAPITAL_ROI=50 bash torneo/ambos.sh --real

set -m   # cada bot en su propio grupo: Ctrl+C llega solo a este script, que avisa a los dos
cd "$(dirname "$0")/.." || exit 1

PY=${PY:-.venv/bin/python}; [ -x "$PY" ] || PY=python3
PAR=${PAR:-ETHUSDT}            # par del bot de volumen (el de ROI no lo toca)
USDT=${USDT:-500}              # tamaño de cada orden del bot de volumen (nocional)
GASTO=${GASTO:-140}            # USDT que el bot de volumen puede perder antes de apagarse
META=${META:-400000}           # volumen al que se apaga solo
CAPITAL_ROI=${CAPITAL_ROI:-50} # USDT que administra el bot de ROI
FRENO_ROI=${FRENO_ROI:-40}     # % de CAPITAL_ROI que, si se pierde, cierra todo y apaga el de ROI

MODO=""
[ "$1" = "--real" ] && MODO="--live --real"

etiqueta() { trap '' INT; awk -v t="$1" '{ print t " " $0; fflush() }'; }

echo "Modo: ${MODO:-PAPEL} · volumen en $PAR · ROI con $CAPITAL_ROI USDT · Ctrl+C detiene los dos"

"$PY" -u torneo/volumen.py --symbol "$PAR" --usdt "$USDT" --perdida-max "$GASTO" \
  --meta-volumen "$META" $MODO > >(etiqueta "[VOLUMEN]") 2>&1 &
VOL=$!

"$PY" -u torneo/portafolio.py --capital "$CAPITAL_ROI" --excluir "$PAR" --solo-cripto \
  --perfil manual --tend-n 20 --apal 10 --peso-mom 0 --redondeo 0.75 \
  --perdida-max "$FRENO_ROI" --ahora $MODO > >(etiqueta "[ROI]    ") 2>&1 &
ROI=$!

trap 'echo; echo "Deteniendo los dos bots…"; kill -TERM $VOL $ROI 2>/dev/null' INT TERM

while kill -0 $VOL 2>/dev/null || kill -0 $ROI 2>/dev/null; do
  wait
done
sleep 0.5
echo "Los dos bots terminaron."
