"""Bandas de Bollinger: apuesta a que el precio regresa a su media."""
from estrategias.indicadores import desviacion, sma
from shared.consola import px

DESCRIPCION = "Largo bajo la banda inferior, corto sobre la superior; sale al tocar la media."
PARAMS = {"periodo": 20, "desv": 2.0}


def velas_necesarias(p):
    return p["periodo"] * 2


def senal(velas, p, pos):
    cierres = [v["close"] for v in velas]
    media, d, c = sma(cierres, p["periodo"])[-1], desviacion(cierres, p["periodo"])[-1], cierres[-1]
    if c < media - p["desv"] * d:
        return 1
    if c > media + p["desv"] * d:
        return -1
    if pos == 1 and c < media:
        return 1
    if pos == -1 and c > media:
        return -1
    return 0


def info(velas, p):
    cierres = [v["close"] for v in velas]
    media, d = sma(cierres, p["periodo"])[-1], desviacion(cierres, p["periodo"])[-1]
    return f"bandas {px(media - p['desv'] * d)} | {px(media)} | {px(media + p['desv'] * d)}"
