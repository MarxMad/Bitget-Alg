#!/usr/bin/env python3
"""
Entradas de corto plazo (5m / 15m) SOLO a favor de la tendencia de 4H, con TP y SL en ATR.

Tendencia 4H: EMA 20 > EMA 50 de velas de 4H → solo largos; al revés → solo cortos.
Entradas probadas en la temporalidad corta:
  retroceso   RSI(14) baja de `nivel` en tendencia alcista (sube de 100-nivel en bajista)
  ruptura     cierra arriba del máximo de `n` velas en tendencia alcista
  ema_toque   el precio toca la EMA `n` y cierra de vuelta a favor
Salidas: TP = tp × ATR, SL = sl × ATR (ATR de la temporalidad corta), máximo `barras` velas.
Si en la misma vela se tocan TP y SL, cuenta el SL.

Comisión: entrada maker (limit) 0.02 %, TP maker 0.02 %, SL y salida por tiempo taker 0.06 %.
"""
import itertools
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from corto_plazo import cargar, ema, rsi, atr  # noqa: E402

MAKER, TAKER = 0.0002, 0.0006


def tendencia_4h(df):
    h4 = df.resample("4h").agg({"close": "last"}).dropna()
    t = np.where(ema(h4.close, 20) > ema(h4.close, 50), 1, -1)
    t = pd.Series(t, index=h4.index).shift()          # solo velas de 4H cerradas
    return t.reindex(df.index, method="ffill").fillna(0)


def entradas(df, tipo, n, nivel):
    t = tendencia_4h(df)
    if tipo == "retroceso":
        r = rsi(df.close, 14)
        return np.where((t > 0) & (r < nivel), 1, np.where((t < 0) & (r > 100 - nivel), -1, 0))
    if tipo == "ruptura":
        hi, lo = df.high.rolling(n).max().shift(), df.low.rolling(n).min().shift()
        return np.where((t > 0) & (df.close > hi), 1, np.where((t < 0) & (df.close < lo), -1, 0))
    if tipo == "ema_toque":
        e = ema(df.close, n)
        return np.where((t > 0) & (df.low < e) & (df.close > e), 1,
                        np.where((t < 0) & (df.high > e) & (df.close < e), -1, 0))
    raise ValueError(tipo)


def simular(df, ent, tp, sl, barras):
    o, h, l, c = (df[k].values for k in ("open", "high", "low", "close"))
    a = atr(df).values
    rets, motivos = [], []
    i, n = 0, len(df)
    while i < n - 1:
        lado = ent[i]
        if not lado or np.isnan(a[i]):
            i += 1
            continue
        e = o[i + 1]
        tpx, slx = e + lado * tp * a[i], e - lado * sl * a[i]
        j, salida = i + 1, None
        while j < n and j <= i + barras:
            if (l[j] if lado > 0 else h[j]) * lado <= slx * lado:
                salida = (slx, TAKER, "sl")
            elif (h[j] if lado > 0 else l[j]) * lado >= tpx * lado:
                salida = (tpx, MAKER, "tp")
            if salida:
                break
            j += 1
        if not salida:
            j = min(j, n - 1)
            salida = (c[j], TAKER, "tiempo")
        px, fee, m = salida
        rets.append((px / e - 1) * lado - MAKER - fee)
        motivos.append(m)
        i = j + 1
    return np.array(rets), motivos


def main():
    syms = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT"]
    filas = []
    for tf in ("5m", "15m"):
        datos = {s: cargar(s, tf) for s in syms}
        grid = []
        for tipo, ns, niveles in (("retroceso", [0], [25, 30, 35]), ("ruptura", [20, 48], [0]), ("ema_toque", [20, 50], [0])):
            for n, nivel, tp, sl, barras in itertools.product(ns, niveles, [1.5, 3.0, 5.0], [1.0, 2.0, 3.0], [16, 48]):
                grid.append((tipo, n, nivel, tp, sl, barras))
        for tipo, n, nivel, tp, sl, barras in grid:
            fila = dict(tf=tf, tipo=tipo, n=n, nivel=nivel, tp=tp, sl=sl, barras=barras)
            for s, df in datos.items():
                ent = entradas(df, tipo, n, nivel)
                cte = int(len(df) * 2 / 3)
                r1, _ = simular(df.iloc[:cte], ent[:cte], tp, sl, barras)
                r2, m2 = simular(df.iloc[cte:], ent[cte:], tp, sl, barras)
                fila[s] = (r1.sum(), r2.sum(), len(r1) + len(r2), np.mean(np.r_[r1, r2] > 0) if len(r1) + len(r2) else 0)
            fila["peor"] = min(min(fila[s][0], fila[s][1]) for s in syms)
            filas.append(fila)
    filas.sort(key=lambda f: -f["peor"])
    print(f"{len(filas)} combinaciones · rendimiento sumado por operación (sin apalancamiento) entren./prueba")
    for f in filas[:20]:
        celdas = " │ ".join(f"{s[:3]} {f[s][0]*100:+5.1f}/{f[s][1]*100:+5.1f}" for s in syms)
        ops = sum(f[s][2] for s in syms)
        gan = np.mean([f[s][3] for s in syms])
        print(f"{f['tf']:>3} {f['tipo']:<10} n={f['n']:<3} niv={f['nivel']:<3} TP {f['tp']} SL {f['sl']} máx {f['barras']:>2}v"
              f" │ peor {f['peor']*100:+5.1f}% │ {celdas} │ ops {ops} · ganan {gan:.0%}")


if __name__ == "__main__":
    main()
