#!/usr/bin/env python3
"""
Mide con lo que grabó herramientas/grabar_libro.py si el libro de órdenes
predice el precio lo suficiente para que el market maker gane MÁS que la
comisión (0.04 % por vuelta maker → maker).

    python herramientas/analizar_libro.py                    # ETHUSDT
    python herramientas/analizar_libro.py --symbol BTCUSDT

1. ¿Predice?  Para cada señal, el movimiento promedio del precio medio a 5, 15, 30
   y 60 s en el 20 % de momentos más alcistas y el 20 % más bajistas. Para que una
   vuelta maker gane, la diferencia tiene que superar con holgura 0.04 %.

2. ¿Gana operando?  Simula el bot de volumen con el libro y los trades reales:
     - "siempre": cotiza compra y venta siempre (como volumen.py hoy).
     - "<señal> ≥ x": solo cotiza del lado que dice la señal.
   Llenados conservadores: la orden entra AL FINAL de la fila de su precio, y solo
   se llena cuando se negoció todo lo que estaba antes, o el precio la atravesó. El
   TP solo se llena si el precio lo atraviesa. Salida por tiempo al peor lado del
   libro (maker). Se elige con la 1a mitad del tiempo y se confirma en la 2a.

Señales (todas entre −1 y +1; positivo = presión compradora):
    imb1   (tamaño bid1 − ask1) / suma               el mejor nivel
    imb5   igual con los 5 primeros niveles
    imb15  igual con 15 niveles
    flujo  (compras − ventas a mercado) / total en los últimos 10 s
    combo  promedio de imb5 y flujo
    ia     modelo (regresión ridge) que combina todas las anteriores + el movimiento de
           los últimos 10 y 30 s para predecir los próximos 15 s. Se entrena SOLO con
           la 1a mitad; su resultado de la 1a mitad está inflado, el que cuenta es la 2a.
"""
import argparse
import glob
import os
import sys

import numpy as np
import pandas as pd

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAKER, TAKER = 0.0002, 0.0006
SENALES = ["imb1", "imb5", "imb15", "flujo", "combo"]


def cargar(symbol):
    d = os.path.join(RAIZ, "data", "libro", symbol)
    libros = sorted(glob.glob(os.path.join(d, "*_libro.csv")))
    trades = sorted(glob.glob(os.path.join(d, "*_trades.csv")))
    if not libros:
        sys.exit(f"No hay datos en {d}. Primero: python herramientas/grabar_libro.py --symbols {symbol}")
    L = pd.concat([pd.read_csv(f) for f in libros]).drop_duplicates("ts").sort_values("ts").reset_index(drop=True)
    T = pd.concat([pd.read_csv(f) for f in trades]).drop_duplicates("id").sort_values("ts").reset_index(drop=True)
    return L, T


def senales(L, T, ventana_s=10):
    L = L.copy()
    L["mid"] = (L.bid + L.ask) / 2
    b5 = L[[f"bsz{i}" for i in range(1, 6)]].sum(axis=1)
    a5 = L[[f"asz{i}" for i in range(1, 6)]].sum(axis=1)
    L["imb1"] = (L.bsz1 - L.asz1) / (L.bsz1 + L.asz1)
    L["imb5"] = (b5 - a5) / (b5 + a5)
    L["imb15"] = (L.bsz15 - L.asz15) / (L.bsz15 + L.asz15)
    signo = np.where(T.lado.values == "buy", 1.0, -1.0)
    cs = np.concatenate([[0.0], np.cumsum(signo * T.tam.values)])
    ct = np.concatenate([[0.0], np.cumsum(T.tam.values)])
    hi = np.searchsorted(T.ts.values, L.ts.values, side="right")
    lo = np.searchsorted(T.ts.values, L.ts.values - ventana_s * 1000, side="right")
    tot = ct[hi] - ct[lo]
    L["flujo"] = np.where(tot > 0, (cs[hi] - cs[lo]) / np.where(tot > 0, tot, 1), 0.0)
    L["combo"] = (L.imb5 + L.flujo) / 2
    for seg in (10, 30):
        idx = np.searchsorted(L.ts.values, L.ts.values - seg * 1000)
        L[f"mov{seg}"] = (L.mid.values / L.mid.values[idx] - 1) * 100
    return L.fillna(0.0)


RASGOS = ["imb1", "imb5", "imb15", "flujo", "mov10", "mov30"]


def entrenar_ia(m1, horizonte=15, ridge=1.0):
    """Regresión ridge del movimiento a 'horizonte' s. Devuelve una función L → señal en [-1, 1]."""
    y = futuro(m1, horizonte)
    ok = np.isfinite(y)
    X = m1.loc[ok, RASGOS].values
    mu, sd = X.mean(axis=0), X.std(axis=0) + 1e-12
    Z = np.column_stack([np.ones(ok.sum()), (X - mu) / sd])
    A = Z.T @ Z + ridge * np.eye(Z.shape[1])
    A[0, 0] -= ridge
    w = np.linalg.solve(A, Z.T @ y[ok])
    escala = np.quantile(np.abs(Z @ w - w[0]), 0.99) + 1e-12

    def predecir(L):
        Zl = (L[RASGOS].values - mu) / sd
        return np.clip((Zl @ w[1:]) / escala, -1, 1)
    return predecir, dict(zip(["const"] + RASGOS, w))


def futuro(L, seg):
    idx = np.searchsorted(L.ts.values, L.ts.values + seg * 1000)
    ok = idx < len(L)
    r = np.full(len(L), np.nan)
    r[ok] = L.mid.values[idx[ok]] / L.mid.values[ok] - 1
    return r * 100


def tabla_prediccion(L):
    horizontes = [5, 15, 30, 60]
    F = {h: futuro(L, h) for h in horizontes}
    print("\n1) ¿El libro predice el precio?  movimiento promedio del precio medio, en %")
    print(f"   {'señal':<7}" + "".join(f"{f'{h}s: alcista / bajista / dif':>34}" for h in horizontes))
    for s in SENALES:
        x = L[s].values
        q80, q20 = np.nanquantile(x, 0.8), np.nanquantile(x, 0.2)
        fila = f"   {s:<7}"
        for h in horizontes:
            arriba = np.nanmean(F[h][x >= q80]) if (x >= q80).any() else np.nan
            abajo = np.nanmean(F[h][x <= q20]) if (x <= q20).any() else np.nan
            fila += f"{arriba:>+11.4f} / {abajo:>+8.4f} / {arriba - abajo:>+8.4f}"
        print(fila)
    print("   Para ganar, la vuelta necesita ~0.04 % a favor ANTES de pagar el lugar en la fila;"
          "\n   una 'dif' de 0.01 % o menos no alcanza.")


def simular(L, T, señal=None, umbral=0.0, tp=0.02, tiempo=60, sl=1.0, recotizar=0.02):
    """Devuelve una lista de (ts_entrada, neto, bruto, motivo). neto/bruto en fracción del nocional."""
    lts, bid, ask = L.ts.values, L.bid.values, L.ask.values
    bsz, asz = L.bsz1.values, L.asz1.values
    sig = L[señal].values if señal else None
    tts, tpx, tsz = T.ts.values, T.precio.values, T.tam.values
    tsd = np.where(T.lado.values == "buy", 1, -1)
    n, nT = len(L), len(T)
    j = int(np.searchsorted(tts, lts[0]))
    ordenes = {}                 # lado → [precio, cola por delante]
    pos = None                   # (lado, entrada, t_entrada, tp_px, sl_px)
    res = []
    for i in range(n - 1):
        if pos is None:
            if señal is None:
                quiero = (1, -1)
            elif sig[i] >= umbral:
                quiero = (1,)
            elif sig[i] <= -umbral:
                quiero = (-1,)
            else:
                quiero = ()
            for lado in list(ordenes):
                if lado not in quiero:
                    del ordenes[lado]
            for lado in quiero:
                px = bid[i] if lado == 1 else ask[i]
                o = ordenes.get(lado)
                if o is None or abs(o[0] / px - 1) * 100 > recotizar:
                    ordenes[lado] = [px, bsz[i] if lado == 1 else asz[i]]
        t_sig = lts[i + 1]
        while j < nT and tts[j] < t_sig:
            p, q, sd = tpx[j], tsz[j], tsd[j]
            if pos is None:
                for lado, o in list(ordenes.items()):
                    # una compra limit se llena con ventas a mercado a su precio (o atravesándolo)
                    if sd != -lado:
                        continue
                    if (lado == 1 and p < o[0]) or (lado == -1 and p > o[0]):
                        lleno = True
                    elif p == o[0]:
                        o[1] -= q
                        lleno = o[1] < 0
                    else:
                        lleno = False
                    if lleno:
                        e = o[0]
                        pos = (lado, e, tts[j], e * (1 + lado * tp / 100), e * (1 - lado * sl / 100))
                        ordenes = {}
                        break
            else:
                lado, e, t0, tp_px, sl_px = pos
                if (p - sl_px) * lado <= 0:
                    bruto = (sl_px / e - 1) * lado
                    res.append((t0, bruto - MAKER - TAKER, bruto, "sl"))
                    pos = None
                elif (p - tp_px) * lado > 0:
                    bruto = (tp_px / e - 1) * lado
                    res.append((t0, bruto - 2 * MAKER, bruto, "tp"))
                    pos = None
            j += 1
        if pos is not None and lts[i + 1] - pos[2] >= tiempo * 1000:
            lado, e, t0 = pos[0], pos[1], pos[2]
            salida = bid[i + 1] if lado == 1 else ask[i + 1]
            bruto = (salida / e - 1) * lado
            res.append((t0, bruto - 2 * MAKER, bruto, "tiempo"))
            pos = None
    return res


def resumen(res, horas):
    if not res:
        return dict(n=0, neto=np.nan, bruto=np.nan, por100k=np.nan, tp=0, vueltas_h=0)
    a = np.array([(r[1], r[2]) for r in res])
    return dict(n=len(res), neto=a[:, 0].mean() * 100, bruto=a[:, 1].mean() * 100,
                por100k=a[:, 0].mean() * 50_000, tp=np.mean([r[3] == "tp" for r in res]) * 100,
                vueltas_h=len(res) / max(horas, 1e-9))


def main():
    ap = argparse.ArgumentParser(description="¿El libro de órdenes hace ganar al market maker?")
    ap.add_argument("--symbol", default="ETHUSDT")
    a = ap.parse_args()
    L, T = cargar(a.symbol)
    horas = (L.ts.iloc[-1] - L.ts.iloc[0]) / 3_600_000
    print(f"{a.symbol}: {horas:.1f} horas · {len(L):,} fotos del libro · {len(T):,} trades")
    if horas < 1:
        print("Muy pocos datos: graba al menos unas horas (idealmente varios días) para que los números signifiquen algo.")
    L = senales(L, T)
    tabla_prediccion(L)

    corte = L.ts.iloc[0] + (L.ts.iloc[-1] - L.ts.iloc[0]) / 2
    m1, m2 = L[L.ts < corte].reset_index(drop=True), L[L.ts >= corte].reset_index(drop=True)
    T1, T2 = T[T.ts < corte].reset_index(drop=True), T[T.ts >= corte].reset_index(drop=True)
    h1, h2 = horas / 2, horas / 2

    predecir, pesos = entrenar_ia(m1)
    m1["ia"], m2["ia"] = predecir(m1), predecir(m2)
    y2 = futuro(m2, 15)
    ok = np.isfinite(y2)
    corr = np.corrcoef(m2.ia.values[ok], y2[ok])[0, 1] if ok.sum() > 10 else np.nan
    q80, q20 = np.quantile(m2.ia.values, 0.8), np.quantile(m2.ia.values, 0.2)
    dif = np.nanmean(y2[m2.ia.values >= q80]) - np.nanmean(y2[m2.ia.values <= q20])
    print("\n   IA (entrenada con la 1a mitad, medida en la 2a): "
          f"correlación con los próximos 15 s {corr:+.3f} · dif alcista − bajista {dif:+.4f} %")
    print("   pesos: " + " · ".join(f"{k} {v:+.4f}" for k, v in pesos.items()))

    variantes = [("siempre", None, 0.0)]
    for s in SENALES + ["ia"]:
        x = np.abs(m1[s].values)
        for q in (0.7, 0.9):
            variantes.append((f"{s} ≥ {np.quantile(x, q):.2f}", s, float(np.quantile(x, q))))
    filas = []
    for tp in (0.02, 0.04, 0.06):
        for tiempo in (30, 60):
            for nombre, s, u in variantes:
                r1 = resumen(simular(m1, T1, s, u, tp, tiempo), h1)
                filas.append((nombre, s, u, tp, tiempo, r1))
    filas = [f for f in filas if f[5]["n"] >= 20]
    filas.sort(key=lambda f: -f[5]["neto"])

    print("\n2) Simulación del market maker (neto = después de 0.04 % de comisión)")
    print(f"   {'variante':<18} {'TP':>5} {'t':>4} │ {'1a mitad: vueltas/h  bruto  neto  USDT/100k':>44} │ {'2a mitad: vueltas/h  bruto  neto  USDT/100k':>44}")
    base = [f for f in filas if f[0] == "siempre"]
    for nombre, s, u, tp, tiempo, r1 in filas[:12] + [f for f in base if f not in filas[:12]][:3]:
        r2 = resumen(simular(m2, T2, s, u, tp, tiempo), h2)
        def fmt(r):
            return f"{r['vueltas_h']:>8.1f} {r['bruto']:>+7.3f}% {r['neto']:>+7.3f}% {r['por100k']:>+8.1f}"
        print(f"   {nombre:<18} {tp:>4.2f}% {tiempo:>3}s │ {fmt(r1):>44} │ {fmt(r2):>44}")
    print("\n   Arriba están las 12 mejores de la 1a mitad (y 'siempre', que es el bot de hoy)."
          "\n   Solo cuenta si la 2a mitad también sale positiva y con suficientes vueltas.")


if __name__ == "__main__":
    main()
