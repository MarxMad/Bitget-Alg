"""Combina dos ideas: solo compra retrocesos cuando la tendencia de fondo es alcista."""
from estrategias.indicadores import ema, rsi

DESCRIPCION = "Filtro de tendencia (EMA larga) + entrada en retroceso (RSI). Ejemplo de cómo combinar señales."
PARAMS = {"tendencia": 100, "periodo": 14, "entrada": 40, "salida": 60}


def velas_necesarias(p):
    return p["tendencia"] * 2


def senal(velas, p, pos):
    cierres = [v["close"] for v in velas]
    alcista = cierres[-1] > ema(cierres, p["tendencia"])[-1]
    r = rsi(cierres, p["periodo"])[-1]
    if alcista and r < p["entrada"]:
        return 1                                   # retroceso dentro de tendencia alcista
    if not alcista and r > p["salida"]:
        return -1                                  # rebote dentro de tendencia bajista
    if pos == 1 and alcista and r < p["salida"]:
        return 1
    if pos == -1 and not alcista and r > p["entrada"]:
        return -1
    return 0


def info(velas, p):
    cierres = [v["close"] for v in velas]
    t = "alcista" if cierres[-1] > ema(cierres, p["tendencia"])[-1] else "bajista"
    return f"tendencia {t} · RSI {rsi(cierres, p['periodo'])[-1]:.1f}"
