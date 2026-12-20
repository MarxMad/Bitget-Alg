#!/usr/bin/env bash
# Script padre: corre los dos bots en la misma terminal y en la MISMA cuenta (.env).
#   [VOLUMEN] volumen.py      → market maker: mucho volumen al menor costo
#   [ROI]     portafolio.py   → tendencia en 20 criptos para el ROI (no toca el par del de volumen)
#   [LIBRO]   grabar_libro.py → graba el libro de órdenes del par (datos públicos). GRABAR=0 lo apaga.
#
# Qué cuida solo:
#   · Revisa antes de arrancar: Python y librerías, internet con Bitget, que exista .env (demo/real).
#   · En REAL pide escribir REAL para confirmar.
#   · Si un bot se CAE (error inesperado, internet), lo vuelve a arrancar a los 30 s (hasta 10 veces).
#     No lo reinicia si terminó a propósito: meta alcanzada, freno de pérdida o error de configuración.
#   · El gasto del bot de volumen se suma entre reinicios: GASTO es el tope de toda la corrida.
#   · El freno del bot de ROI queda marcado: aunque lo vuelvas a correr, no reabre posiciones.
#   · La Mac no se duerme mientras corre (caffeinate) y todo queda en logs/ambos_<modo>_<fecha>.log.
# Ctrl+C detiene todo: el de volumen cierra su posición; el de ROI deja las suyas (al volver las retoma).
#
# Uso:
#   bash torneo/ambos.sh            PAPEL (precios reales, órdenes simuladas en tu compu)
#   bash torneo/ambos.sh --demo     DEMO  (órdenes en el entorno demo de Bitget, dinero de prueba)
#   bash torneo/ambos.sh --real     REAL  (dinero de verdad)
# Para cambiar valores, ponlos antes del comando:
#   GASTO=140 META=350000 bash torneo/ambos.sh --real
# Por fases (el plan del torneo: volumen → tarjeta de reinicio → ROI):
#   FASE=volumen META=100000 bash torneo/ambos.sh --real   solo el bot de volumen
#   FASE=roi bash torneo/ambos.sh --real                   solo el bot de ROI (después de la tarjeta)

set -m   # cada bot en su propio grupo: Ctrl+C llega solo a este script, que avisa a los dos
cd "$(dirname "$0")/.." || exit 1

PY=${PY:-.venv/bin/python}; [ -x "$PY" ] || PY=python3
PAR=${PAR:-BTCUSDT}            # par del bot de volumen (el de ROI no lo toca)
# Volumen: market maker puro por defecto (probado en real el 18 dic: ~35 USDT por cada 100k, ~150k por hora)
USDT=${USDT:-500}              # tamaño de cada orden del bot de volumen (nocional)
FLUJO=${FLUJO:-0}              # filtro de flujo (0.92 = solo del lado del flujo; 0 = market maker puro)
TP=${TP:-0.0003}               # % de ganancia de la salida maker (0.0003 = sale con 1 tick)
TIEMPO=${TIEMPO:-15}           # segundos esperando el TP antes de salir persiguiendo el mejor precio
SL=${SL:-0.25}                 # % en contra para salir a mercado
CADA_VOL=${CADA_VOL:-0.5}      # segundos entre ciclos del bot de volumen
RECOTIZAR=${RECOTIZAR:-0.003}  # % que se aleja el precio antes de mover las órdenes
GASTO=${GASTO:-90}             # USDT que el bot de volumen puede perder en toda la corrida (al llegar se apaga)
GASTO_DIA=${GASTO_DIA:-0}      # USDT que puede perder por día; al llegar cierra y vuelve a las 00:00 (0 = sin tope)
PISO=${PISO:-0}                # si el saldo de la cuenta baja de estos USDT, el de volumen cierra y se apaga (0 = sin piso)
META=${META:-300000}           # volumen al que se apaga solo
CAPITAL_ROI=${CAPITAL_ROI:-50} # USDT que administra el bot de ROI
FRENO_ROI=${FRENO_ROI:-40}     # % de CAPITAL_ROI que, si se pierde, cierra todo y apaga el de ROI
CADA_ROI=${CADA_ROI:-1}        # horas entre rebalanceos del ROI: 1, 2, 4, 8, 12 o 24
EXPO_ROI=${EXPO_ROI:-10}       # exposición total del ROI: 10 = posiciones por 10 × CAPITAL_ROI (500 USDT con 50)
SL_ROI=${SL_ROI:-4}            # % en contra que cierra cada posición del ROI (0 = sin SL)
TP_ROI=${TP_ROI:-15}           # % a favor que cierra cada posición del ROI (0 = sin TP)
N_ROI=${N_ROI:-20}             # cuántas criptos usa el ROI (5 con CAPITAL_ROI=100 y EXPO_ROI=20 = ~400 USDT por posición)
APAL_ROI=${APAL_ROI:-10}       # apalancamiento que se fija en cada par del ROI (20 = 20 USDT de margen por 400 de posición)
GRABAR=${GRABAR:-1}            # 1 = graba el libro de órdenes de PAR mientras corren los bots
MAX_REINICIOS=${MAX_REINICIOS:-10}
FASE=${FASE:-ambos}            # ambos | volumen | roi
EXTRAS=${EXTRAS:-0}            # 1 = corre también los bots de PAPEL caja.py (BTC/ETH) y pump.py, sin mandar órdenes

# El modo lo decide el argumento, no el .env: así --real nunca cae en demo ni al revés.
MODO=""; NOMBRE_MODO=PAPEL; CLAVE=papel
case "$1" in
  --real) export BITGET_DEMO=0; MODO="--live --real"; NOMBRE_MODO="REAL (dinero de verdad)"; CLAVE=real ;;
  --demo) export BITGET_DEMO=1; MODO="--live"; NOMBRE_MODO=DEMO; CLAVE=demo ;;
  "")     ;;
  *) echo "Uso: [FASE=volumen|roi] bash torneo/ambos.sh [--demo | --real]"; exit 1 ;;
esac
case "$FASE" in ambos|volumen|roi) ;; *) echo "FASE debe ser ambos, volumen o roi"; exit 1 ;; esac

# ── Revisión antes de arrancar ─────────────────────────────────────────────────
falla() { echo "✖ $1"; exit 1; }
"$PY" -c "import pandas, numpy, requests, dotenv" 2>/dev/null \
  || falla "Faltan librerías. Corre: source .venv/bin/activate && pip install -r requirements.txt"
curl -s -m 10 -o /dev/null https://api.bitget.com/api/v2/public/time \
  || falla "No hay conexión con api.bitget.com. Revisa tu internet."
if [ -n "$MODO" ]; then
  [ -f .env ] || falla "No existe .env con tus llaves de Bitget (cópialo de .env.example)."
fi
if [ "$CLAVE" = real ] && [ -t 0 ]; then
  echo "⚠  Vas a operar con DINERO DE VERDAD: volumen hasta $GASTO USDT de gasto ($([ "$GASTO_DIA" = 0 ] && echo sin tope diario || echo "máx. $GASTO_DIA por día")), ROI con $CAPITAL_ROI USDT y posiciones por $(( CAPITAL_ROI * EXPO_ROI )) USDT (×$EXPO_ROI), freno −$FRENO_ROI %."
  printf "   Escribe REAL para continuar: "; read -r ok
  [ "$ok" = "REAL" ] || falla "Cancelado."
fi

mkdir -p logs data
SELLO=$(date +%Y%m%d_%H%M%S)
LOG="logs/ambos_${CLAVE}_${SELLO}.log"
SESION="data/sesion_volumen_${CLAVE}_${SELLO}.json"   # gasto y volumen acumulados de esta corrida
[ -t 1 ] && export FORCE_COLOR=1   # colores aunque la salida pase por las etiquetas y el log
exec > >(trap '' INT; tee -a "$LOG") 2>&1
command -v caffeinate >/dev/null && { caffeinate -i -w $$ & }

# etiqueta con el color de cada estrategia: ROI morado, VOLUMEN cian, LIBRO gris
etiqueta() { trap '' INT; awk -v t="$1" -v k="${2:-1;36}" -v c="${FORCE_COLOR:+1}" '{ print (c ? "\033[" k "m" t "\033[0m" : t) " " $0; fflush() }'; }

echo "Modo: $NOMBRE_MODO · fase: $FASE · volumen en $PAR (gasto máx. $GASTO, por día $([ "$GASTO_DIA" = 0 ] && echo sin tope || echo $GASTO_DIA), piso $([ "$PISO" = 0 ] && echo no || echo $PISO), meta $META, costo esperado ~$(( META * 35 / 100000 )) USDT) · ROI con $CAPITAL_ROI USDT ×$EXPO_ROI (SL $SL_ROI % · TP $TP_ROI %) cada $CADA_ROI h" \
     "· grabar libro: $([ "$GRABAR" = 1 ] && echo sí || echo no) · log: $LOG · Ctrl+C detiene todo"

arrancar_vol() {
  "$PY" -u torneo/volumen.py --symbol "$PAR" --usdt "$USDT" --perdida-max "$GASTO" \
    --meta-volumen "$META" --gasto-dia "$GASTO_DIA" --piso "$PISO" --flujo "$FLUJO" --tp "$TP" --tiempo "$TIEMPO" --sl "$SL" --cada "$CADA_VOL" --recotizar "$RECOTIZAR" --sesion "$SESION" $1 $MODO > >(etiqueta "[VOLUMEN]" "1;36") 2>&1 &
  VOL=$!
}
arrancar_roi() {
  "$PY" -u torneo/portafolio.py --capital "$CAPITAL_ROI" --excluir "$PAR" --solo-cripto \
    --perfil manual --tend-n "$N_ROI" --apal-simbolo "$APAL_ROI" --apal 10 --peso-mom 0 --redondeo 0.75 \
    --bruto "$EXPO_ROI" --sl-pos "$SL_ROI" --tp-pos "$TP_ROI" --cada 120 \
    --perdida-max "$FRENO_ROI" --cada-horas "$CADA_ROI" --ahora $MODO > >(etiqueta "[ROI]    " "1;35") 2>&1 &
  ROI=$!
}
arrancar_extras() {
  "$PY" -u torneo/caja.py > >(etiqueta "[CAJA]   " "1;33") 2>&1 &
  CAJA=$!
  "$PY" -u torneo/pump.py > >(etiqueta "[PUMP]   " "1;32") 2>&1 &
  PUMP=$!
}
arrancar_lib() {
  "$PY" -u herramientas/grabar_libro.py --symbols "$PAR" > >(etiqueta "[LIBRO]  " "90") 2>&1 &
  LIB=$!
}

PARANDO=0
trap 'echo; echo "Deteniendo los bots…"; PARANDO=1; kill -TERM $VOL $ROI $LIB $CAJA $PUMP 2>/dev/null' INT TERM
esperar() { sleep "$1" & wait $! 2>/dev/null; }

# ¿Vuelvo a arrancar un bot que terminó con este código? (0 a propósito · 2 configuración · 3 freno)
reiniciar() {   # nombre código reinicios
  case "$2" in
    0) echo "[$1] terminó."; return 1 ;;
    2) echo "[$1] se detuvo por un problema de configuración (ver arriba). No lo reinicio."; return 1 ;;
    3) echo "[$1] se activó su freno de pérdida. No lo reinicio."; return 1 ;;
  esac
  [ "$PARANDO" = 1 ] && return 1
  if [ "$3" -ge "$MAX_REINICIOS" ]; then
    echo "[$1] se cayó $3 veces. Ya no lo reinicio; revisa el log ($LOG)."; return 1
  fi
  echo "[$1] se cayó (código $2). Lo vuelvo a arrancar en 30 s ($(( $3 + 1 ))/$MAX_REINICIOS)…"
  esperar 30
  [ "$PARANDO" = 0 ]
}

V_VIVO=0; R_VIVO=0; V_N=0; R_N=0; L_N=0; LIB=""; CAJA=""; PUMP=""
[ "$FASE" != roi ] && { arrancar_vol ""; V_VIVO=1; }
[ "$FASE" != volumen ] && { arrancar_roi; R_VIVO=1; }
[ "$GRABAR" = 1 ] && [ "$FASE" != roi ] && arrancar_lib
[ "$EXTRAS" = 1 ] && arrancar_extras

while [ $V_VIVO = 1 ] || [ $R_VIVO = 1 ]; do
  esperar 2
  if [ $V_VIVO = 1 ] && ! kill -0 $VOL 2>/dev/null; then
    wait $VOL; c=$?
    if reiniciar VOLUMEN $c $V_N; then V_N=$((V_N + 1)); arrancar_vol --cerrar-previa; else V_VIVO=0; fi
  fi
  if [ $R_VIVO = 1 ] && ! kill -0 $ROI 2>/dev/null; then
    wait $ROI; c=$?
    if reiniciar ROI $c $R_N; then R_N=$((R_N + 1)); arrancar_roi; else R_VIVO=0; fi
  fi
  if [ -n "$LIB" ] && [ $PARANDO = 0 ] && ! kill -0 $LIB 2>/dev/null && [ $L_N -lt $MAX_REINICIOS ]; then
    L_N=$((L_N + 1)); arrancar_lib
  fi
done
[ -n "$LIB" ] && kill -TERM $LIB 2>/dev/null && wait $LIB 2>/dev/null
[ -n "$CAJA" ] && kill -TERM $CAJA $PUMP 2>/dev/null && wait $CAJA $PUMP 2>/dev/null
sleep 0.5
echo "Los dos bots terminaron. Log completo: $LOG"
