"""
Indicadores en Python puro, sin pandas: se leen de arriba a abajo.

Todas reciben una lista de números (normalmente los cierres) y devuelven
una lista del mismo largo, salvo `maximo` y `minimo`, que devuelven un número.
"""


def sma(xs, n):
    """Media simple de n periodos. Las primeras n-1 posiciones usan lo que hay."""
    out, suma = [], 0.0
    for i, x in enumerate(xs):
        suma += x
        if i >= n:
            suma -= xs[i - n]
        out.append(suma / min(i + 1, n))
    return out


def ema(xs, n):
    """Media exponencial: pesa más lo reciente."""
    k, out = 2 / (n + 1), [xs[0]]
    for x in xs[1:]:
        out.append(out[-1] + (x - out[-1]) * k)
    return out


def rsi(xs, n=14):
    """RSI de Wilder: 0–100. Abajo de 30 suele leerse como sobreventa."""
    out, sube, baja = [50.0], 0.0, 0.0
    for i in range(1, len(xs)):
        d = xs[i] - xs[i - 1]
        g, p = max(d, 0.0), max(-d, 0.0)
        if i <= n:
            sube += g / n
            baja += p / n
        else:
            sube = (sube * (n - 1) + g) / n
            baja = (baja * (n - 1) + p) / n
        out.append(100.0 if baja == 0 else 100 - 100 / (1 + sube / baja))
    return out


def desviacion(xs, n):
    """Desviación estándar móvil de n periodos."""
    medias, out = sma(xs, n), []
    for i in range(len(xs)):
        v = xs[max(0, i - n + 1): i + 1]
        m = medias[i]
        out.append((sum((x - m) ** 2 for x in v) / len(v)) ** 0.5)
    return out


def atr(velas, n=14):
    """Rango verdadero promedio: cuánto se mueve el precio por vela."""
    tr = [velas[0]["high"] - velas[0]["low"]]
    for a, v in zip(velas, velas[1:]):
        tr.append(max(v["high"] - v["low"], abs(v["high"] - a["close"]), abs(v["low"] - a["close"])))
    return ema(tr, n)


def maximo(velas, n):
    return max(v["high"] for v in velas[-n:])


def minimo(velas, n):
    return min(v["low"] for v in velas[-n:])
