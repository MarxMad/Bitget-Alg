"""Reversión a la media con RSI: compra el miedo, vende la euforia."""
from estrategias.indicadores import rsi

DESCRIPCION = "Largo con RSI en sobreventa, corto en sobrecompra; sale cuando el RSI cruza 50."
PARAMS = {"periodo": 14, "sobreventa": 30, "sobrecompra": 70}


def velas_necesarias(p):
    return p["periodo"] * 6


def senal(velas, p, pos):
    r = rsi([v["close"] for v in velas], p["periodo"])[-1]
    if r < p["sobreventa"]:
        return 1
    if r > p["sobrecompra"]:
        return -1
    if pos == 1 and r < 50:
        return 1          # sigue barato: mantengo el largo
    if pos == -1 and r > 50:
        return -1         # sigue caro: mantengo el corto
    return 0


def info(velas, p):
    return f"RSI{p['periodo']} {rsi([v['close'] for v in velas], p['periodo'])[-1]:.1f}"
