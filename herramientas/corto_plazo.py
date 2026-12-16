#!/usr/bin/env python3
"""
Banco de pruebas de estrategias de corto plazo (1m, 5m, 15m) con comisiones.

Cada estrategia devuelve una posición por vela (+1, -1, 0) decidida al cierre de
la vela y ejecutada en la siguiente. Se mide:
  - bruto (sin comisión): ¿hay ventaja de verdad?
  - neto taker (0.06 % por lado) y neto maker (0.02 % por lado)
  - entrenamiento (2/3 primeros) contra prueba (1/3 final), por moneda

Uso:
    python herramientas/corto_plazo.py                     # todo
    python herramientas/corto_plazo.py --tf 5m --top 20
"""
import argparse
import itertools
import os
import sys

import numpy as np
import pandas as pd

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATOS = os.path.join(RAIZ, "data", "bitget")
FEES = {"taker": 0.0006, "maker": 0.0002}


def cargar(sym, tf):
    df = pd.read_csv(os.path.join(DATOS, f"{sym}_1m.csv"))
    df["ts"] = pd.to_datetime(df["ts"], unit="ms", utc=True)
    df = df.set_index("ts").sort_index()[["open", "high", "low", "close", "volume"]].astype(float)
    if tf != "1m":
        regla = {"5m": "5min", "15m": "15min"}[tf]
        df = df.resample(regla).agg({"open": "first", "high": "max", "low": "min",
                                     "close": "last", "volume": "sum"}).dropna()
    return df


# ─── indicadores ─────────────────────────────────────────────────────────────
def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()


def rsi(s, n):
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def atr(df, n=14):
    pc = df["close"].shift()
    tr = pd.concat([df["high"] - df["low"], (df["high"] - pc).abs(), (df["low"] - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def mantener(entradas, salidas):
    """Convierte señales de entrada (+1/-1) y salidas (True) en posición con estado."""
    pos = np.zeros(len(entradas))
    e, x = entradas.values, salidas.values
    p = 0
    for i in range(len(e)):
        if p and x[i]:
            p = 0
        if e[i] and not p:
            p = e[i]
        pos[i] = p
    return pd.Series(pos, index=entradas.index)


def con_tiempo(entradas, barras):
    """Posición que dura `barras` velas después de cada entrada."""
    pos = np.zeros(len(entradas))
    e = entradas.values
    p, resto = 0, 0
    for i in range(len(e)):
        if resto:
            resto -= 1
            if not resto:
                p = 0
        if e[i] and not p:
            p, resto = e[i], barras
        pos[i] = p
    return pd.Series(pos, index=entradas.index)


# ─── estrategias ─────────────────────────────────────────────────────────────
def cruce_ema(df, f, s):
    return pd.Series(np.where(ema(df.close, f) > ema(df.close, s), 1.0, -1.0), index=df.index)


def donchian(df, n, m):
    """Ruptura de máximo/mínimo de n velas; sale al romper el extremo de m velas en contra."""
    hi, lo = df.high.rolling(n).max().shift(), df.low.rolling(n).min().shift()
    ent = pd.Series(np.where(df.close > hi, 1, np.where(df.close < lo, -1, 0)), index=df.index)
    sal_l = df.close < df.low.rolling(m).min().shift()
    sal_c = df.close > df.high.rolling(m).max().shift()
    pos = np.zeros(len(df)); p = 0
    for i, (e, sl, sc) in enumerate(zip(ent.values, sal_l.values, sal_c.values)):
        if (p > 0 and sl) or (p < 0 and sc):
            p = 0
        if e and e != p:
            p = e
        pos[i] = p
    return pd.Series(pos, index=df.index)


def rsi2(df, bajo, tend):
    """Connors: compra RSI(2) muy bajo a favor de la EMA larga; sale cuando cierra sobre la SMA 5."""
    r, t, m5 = rsi(df.close, 2), ema(df.close, tend), df.close.rolling(5).mean()
    ent = pd.Series(np.where((r < bajo) & (df.close > t), 1, np.where((r > 100 - bajo) & (df.close < t), -1, 0)), index=df.index)
    pos = np.zeros(len(df)); p = 0
    for i, (e, c, mm) in enumerate(zip(ent.values, df.close.values, m5.values)):
        if (p > 0 and c > mm) or (p < 0 and c < mm):
            p = 0
        if e and not p:
            p = e
        pos[i] = p
    return pd.Series(pos, index=df.index)


def bollinger_fade(df, n, k):
    m, sd = df.close.rolling(n).mean(), df.close.rolling(n).std()
    ent = pd.Series(np.where(df.close < m - k * sd, 1, np.where(df.close > m + k * sd, -1, 0)), index=df.index)
    sal = ((df.close > m) & (df.close.shift() <= m.shift())) | ((df.close < m) & (df.close.shift() >= m.shift()))
    return mantener(ent, sal)


def vwap_z(df, z):
    """Reversión a la VWAP del día (UTC): entra cuando el precio se aleja z desviaciones."""
    dia = df.index.floor("D")
    tp = (df.high + df.low + df.close) / 3
    pv = (tp * df.volume).groupby(dia).cumsum()
    v = df.volume.groupby(dia).cumsum()
    vw = pv / v
    dist = (df.close - vw) / df.close.rolling(60).std()
    ent = pd.Series(np.where(dist < -z, 1, np.where(dist > z, -1, 0)), index=df.index)
    sal = (dist.abs() < 0.2) | (df.index.hour == 23)
    return mantener(ent, sal)


def apertura_ny(df, minutos, horas):
    """Ruptura del rango de los primeros `minutos` tras la apertura de NY (14:30 UTC en dic); sale tras `horas`."""
    pos = pd.Series(0.0, index=df.index)
    for d, g in df.groupby(df.index.floor("D")):
        ini = d + pd.Timedelta(hours=14, minutes=30)
        rango = g[(g.index >= ini) & (g.index < ini + pd.Timedelta(minutes=minutos))]
        if rango.empty:
            continue
        hi, lo = rango.high.max(), rango.low.min()
        resto = g[(g.index >= ini + pd.Timedelta(minutes=minutos)) & (g.index < ini + pd.Timedelta(hours=horas))]
        p = 0
        for t, c in resto.close.items():
            if not p:
                p = 1 if c > hi else -1 if c < lo else 0
            pos[t] = p
    return pos


def momentum(df, n, k, barras):
    """Sigue un movimiento fuerte: si las últimas n velas subieron más de k ATR, largo por `barras` velas."""
    mov = (df.close - df.close.shift(n)) / atr(df)
    ent = pd.Series(np.where(mov > k, 1, np.where(mov < -k, -1, 0)), index=df.index)
    return con_tiempo(ent, barras)


def reversa_vela(df, k, barras):
    """Apuesta contra una vela gigante (más de k ATR) durante `barras` velas."""
    cuerpo = (df.close - df.open) / atr(df).shift()
    ent = pd.Series(np.where(cuerpo > k, -1, np.where(cuerpo < -k, 1, 0)), index=df.index)
    return con_tiempo(ent, barras)


ESTRATEGIAS = {
    "cruce_ema":      (cruce_ema,      dict(f=[9, 20, 50], s=[50, 100, 200])),
    "donchian":       (donchian,       dict(n=[20, 60, 120], m=[10, 30])),
    "rsi2":           (rsi2,           dict(bajo=[5, 10], tend=[100, 200])),
    "bollinger_fade": (bollinger_fade, dict(n=[20, 60], k=[2.0, 3.0])),
    "vwap_z":         (vwap_z,         dict(z=[2.0, 3.0])),
    "apertura_ny":    (apertura_ny,    dict(minutos=[15, 30], horas=[2, 6])),
    "momentum":       (momentum,       dict(n=[3, 12], k=[2.0, 4.0], barras=[4, 12])),
    "reversa_vela":   (reversa_vela,   dict(k=[2.0, 3.0], barras=[2, 6])),
}


# ─── medición ────────────────────────────────────────────────────────────────
def medir(df, pos):
    ret = df.close.pct_change().fillna(0)
    p = pos.shift().fillna(0)               # decide al cierre, opera la vela siguiente
    cambios = p.diff().abs().fillna(0)
    bruto = p * ret
    out = {"ops": int((cambios > 0).sum() / 2), "exp": float((p != 0).mean())}
    out["bruto"] = float(bruto.sum())
    for k, f in FEES.items():
        out[k] = float((bruto - cambios * f).sum())
    return out


def evaluar(syms, tfs):
    filas = []
    for tf in tfs:
        datos = {s: cargar(s, tf) for s in syms}
        for nombre, (fn, grid) in ESTRATEGIAS.items():
            for combo in itertools.product(*grid.values()):
                kw = dict(zip(grid.keys(), combo))
                if nombre == "cruce_ema" and kw["f"] >= kw["s"]:
                    continue
                if nombre == "apertura_ny" and tf == "15m" and kw["minutos"] == 15:
                    pass
                fila = dict(tf=tf, estrategia=nombre, params=kw)
                for s, df in datos.items():
                    pos = fn(df, **kw)
                    c = int(len(df) * 2 / 3)
                    e, t = medir(df.iloc[:c], pos.iloc[:c]), medir(df.iloc[c:], pos.iloc[c:])
                    fila[s] = (e, t)
                filas.append(fila)
                print(".", end="", flush=True)
    print()
    return filas


def tabla(filas, syms, costo, top):
    def peor(f):
        return min(min(f[s][0][costo], f[s][1][costo]) for s in syms)
    filas = sorted(filas, key=lambda f: -peor(f))
    print(f"\n{'='*110}\nOrden por el PEOR resultado ({costo}) entre {len(syms)} monedas × 2 mitades\n{'='*110}")
    for f in filas[:top]:
        celdas = " │ ".join(f"{s[:3]} {f[s][0][costo]*100:+6.1f}/{f[s][1][costo]*100:+6.1f}" for s in syms)
        ops = sum(f[s][0]["ops"] + f[s][1]["ops"] for s in syms)
        print(f"{f['tf']:>3} {f['estrategia']:<15} {str(f['params']):<34} peor {peor(f)*100:+6.1f}% │ {celdas} │ ops {ops}")
    return filas


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbols", default="BTCUSDT,ETHUSDT,SOLUSDT,XRPUSDT")
    ap.add_argument("--tf", default="1m,5m,15m")
    ap.add_argument("--top", type=int, default=15)
    a = ap.parse_args()
    syms, tfs = a.symbols.split(","), a.tf.split(",")
    filas = evaluar(syms, tfs)
    for costo in ("bruto", "maker", "taker"):
        tabla(filas, syms, costo, a.top)


if __name__ == "__main__":
    main()
