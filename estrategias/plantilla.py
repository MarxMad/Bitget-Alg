"""
PLANTILLA: copia este archivo para crear tu estrategia.

    cp estrategias/plantilla.py estrategias/mi_estrategia.py
    python backtest.py --estrategia mi_estrategia
    python bot.py --estrategia mi_estrategia          # papel
    python bot.py --estrategia mi_estrategia --live   # demo

Cada parámetro de PARAMS se puede cambiar desde la terminal: --umbral 0.01
"""
from estrategias.indicadores import ema, rsi, sma, atr, maximo, minimo  # noqa: F401  (úsalos si te sirven)

DESCRIPCION = "Momentum simple: largo si el precio subió más que el umbral en N velas, corto si bajó."
PARAMS = {"velas": 12, "umbral": 0.005}


def velas_necesarias(p):
    """Cuántas velas cerradas necesita tu regla (el bot pide estas a Bitget)."""
    return p["velas"] + 1


def senal(velas, p, pos):
    """
    velas: lista de {ts, open, high, low, close, volumen}, de la más vieja a la más nueva.
    p:     tus PARAMS (con los cambios de la terminal).
    pos:   tu posición actual: +1 largo, -1 corto, 0 nada.
    Devuelve +1 (quiero estar largo), -1 (corto) o 0 (fuera).
    """
    cambio = velas[-1]["close"] / velas[-1 - p["velas"]]["close"] - 1
    if cambio > p["umbral"]:
        return 1
    if cambio < -p["umbral"]:
        return -1
    return pos            # sin señal clara: me quedo como estoy


def info(velas, p):
    """Opcional: lo que el bot imprime en cada ciclo."""
    cambio = velas[-1]["close"] / velas[-1 - p["velas"]]["close"] - 1
    return f"cambio {p['velas']} velas {cambio:+.2%}"
