"""Ruptura de canal (Donchian): entra cuando el precio rompe su rango."""
from estrategias.indicadores import maximo, minimo
from shared.consola import px

DESCRIPCION = "Largo si el cierre rompe el máximo de N velas; corto si rompe el mínimo. Sale con un canal más corto."
PARAMS = {"canal": 20, "salida": 10}


def velas_necesarias(p):
    return max(p["canal"], p["salida"]) + 2


def senal(velas, p, pos):
    previas, c = velas[:-1], velas[-1]["close"]   # el canal no incluye la vela actual
    if c > maximo(previas, p["canal"]):
        return 1
    if c < minimo(previas, p["canal"]):
        return -1
    if pos == 1 and c < minimo(previas, p["salida"]):
        return 0
    if pos == -1 and c > maximo(previas, p["salida"]):
        return 0
    return pos            # dentro del canal: no cambio nada


def info(velas, p):
    previas = velas[:-1]
    return f"canal {px(minimo(previas, p['canal']))}–{px(maximo(previas, p['canal']))}"
