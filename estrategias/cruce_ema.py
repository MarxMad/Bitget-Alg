"""Cruce de medias: sigue la tendencia."""
from estrategias.indicadores import ema
from shared.consola import px

DESCRIPCION = "Largo si la EMA rápida está arriba de la lenta; corto si está abajo."
PARAMS = {"rapida": 9, "lenta": 21}


def velas_necesarias(p):
    return p["lenta"] * 3


def senal(velas, p, pos):
    cierres = [v["close"] for v in velas]
    rapida, lenta = ema(cierres, p["rapida"])[-1], ema(cierres, p["lenta"])[-1]
    return 1 if rapida > lenta else -1


def info(velas, p):
    cierres = [v["close"] for v in velas]
    return f"EMA{p['rapida']} {px(ema(cierres, p['rapida'])[-1])} · EMA{p['lenta']} {px(ema(cierres, p['lenta'])[-1])}"
