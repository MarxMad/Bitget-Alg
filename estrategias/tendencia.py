"""Seguimiento de tendencia lento: la estrategia que mejor aguantó 2,5 años de datos."""
from estrategias.indicadores import ema
from shared.consola import px

DESCRIPCION = ("Cruce EMA 12/100 en velas de 4H: largo arriba, corto abajo. "
               "Usar con --tf 4H. Opera poco (unas 2 veces al mes).")
PARAMS = {"rapida": 12, "lenta": 100}

# Backtest jun 2024 – dic 2026 (31 meses), BTCUSDT 4H, comisión 0.06 % por lado, sin apalancamiento:
#   +210 % en total (~3.7 % al mes de promedio), máxima caída −29 %, 30 % de operaciones
#   ganadoras, 55 % de meses positivos, peor mes −21 %. Ganó en la primera y en la segunda
#   mitad, y solo 1 de 20 series al azar le igualó. La misma regla ganó en ETH (+124 %) y
#   SOL (+59 %), pero con caídas de −48 % y −57 %. Ningún mes está garantizado.


def velas_necesarias(p):
    return p["lenta"] * 3


def senal(velas, p, pos):
    cierres = [v["close"] for v in velas]
    return 1 if ema(cierres, p["rapida"])[-1] > ema(cierres, p["lenta"])[-1] else -1


def info(velas, p):
    cierres = [v["close"] for v in velas]
    r, l = ema(cierres, p["rapida"])[-1], ema(cierres, p["lenta"])[-1]
    return f"EMA{p['rapida']} {px(r)} · EMA{p['lenta']} {px(l)} · {'alcista' if r > l else 'bajista'}"
