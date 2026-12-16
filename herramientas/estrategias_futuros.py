#!/usr/bin/env python3
"""
Banco de pruebas de estrategias de PORTAFOLIO para perpetuos USDT-M de Bitget
(cripto + "RWA": oro, plata, petróleo, acciones, forex).

Cuatro familias con respaldo en la literatura de futuros:

  tendencia   cada activo largo/corto según EMA rápida vs lenta, peso por
              volatilidad inversa (todos aportan el mismo riesgo)
  momentum    entre monedas: largo en las que más subieron en L días,
              corto en las que más cayeron, rebalanceo cada H días
  funding     corto en los perpetuos con funding más alto (cobra cada 8 h),
              largo en los de funding más negativo
  listados    corto a los perpetuos recién listados, D días después de su
              primera vela, durante H días

Todas cobran comisión taker (0.06 %) sobre cada cambio de posición, para
quedarse del lado pesimista. Se elige con la PRIMERA mitad del periodo y se
mide con la SEGUNDA, que no se usó para elegir.

    .venv/bin/python herramientas/estrategias_futuros.py tendencia
    .venv/bin/python herramientas/estrategias_futuros.py momentum
    .venv/bin/python herramientas/estrategias_futuros.py funding
    .venv/bin/python herramientas/estrategias_futuros.py listados

Datos: herramientas/descargar_datos.py (velas) y data/bitget/funding/*.csv.
"""
import argparse
import glob
import itertools
import os
import sys

import numpy as np
import pandas as pd

DATA = "data/bitget"
TAKER = 0.0006
RWA_FX = {"EURUSDUSDT", "USDJPYUSDT", "GBPUSDUSDT"}


# ── datos ─────────────────────────────────────────────────────────────────
def panel(tf, simbolos=None, min_velas=200, turnover=False):
    """close/high/low como DataFrames (filas = tiempo UTC, columnas = símbolo).
    Con turnover=True devuelve además el volumen en USDT de cada vela."""
    c, h, l, v = {}, {}, {}, {}
    for p in glob.glob(f"{DATA}/*_{tf}.csv"):
        s = os.path.basename(p)[: -len(f"_{tf}.csv")]
        if simbolos and s not in simbolos:
            continue
        df = pd.read_csv(p)
        if len(df) < min_velas:
            continue
        df.index = pd.to_datetime(df.ts, unit="ms", utc=True)
        df = df[~df.index.duplicated()]
        c[s], h[s], l[s], v[s] = df.close, df.high, df.low, df.turnover
    out = (pd.DataFrame(c).sort_index(), pd.DataFrame(h).sort_index(), pd.DataFrame(l).sort_index())
    return out + (pd.DataFrame(v).sort_index(),) if turnover else out


def lista(nombre):
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"universo_{nombre}.txt")
    return set(open(p).read().split(",")) if os.path.exists(p) else None


# ── motor ─────────────────────────────────────────────────────────────────
def simular(W, R, fee=TAKER, F=None):
    """W = pesos decididos al CIERRE de la barra t (se aplican a t+1).
    Devuelve la serie de retornos del portafolio por barra."""
    W = W.reindex_like(R).fillna(0.0)
    Wp = W.shift(1).fillna(0.0)
    pnl = (Wp * R.fillna(0.0)).sum(axis=1)
    pnl -= fee * W.diff().abs().fillna(W.abs()).sum(axis=1).shift(1).fillna(0.0)
    if F is not None:
        pnl -= (Wp * F.reindex_like(R).fillna(0.0)).sum(axis=1)
    return pnl


def metricas(r, barras_dia):
    r = r.dropna()
    if len(r) < 10 or r.abs().sum() == 0:
        return dict(total=0, anual=0, sharpe=0, dd=0, v27=0)
    eq = (1 + r).cumprod()
    dias = len(r) / barras_dia
    anual = eq.iloc[-1] ** (365 / dias) - 1 if eq.iloc[-1] > 0 else -1
    sharpe = r.mean() / (r.std() + 1e-12) * np.sqrt(365 * barras_dia)
    dd = (eq / eq.cummax() - 1).min()
    w = int(27 * barras_dia)
    v = eq.shift(-w) / eq - 1
    v27 = (v.dropna() > 0).mean() if v.notna().any() else 0
    return dict(total=eq.iloc[-1] - 1, anual=anual, sharpe=sharpe, dd=dd, v27=v27)


def mitades(r, barras_dia):
    r = r[r.ne(0).cummax()]  # empieza cuando la estrategia opera
    m = len(r) // 2
    return metricas(r.iloc[:m], barras_dia), metricas(r.iloc[m:], barras_dia), metricas(r, barras_dia)


def fila(nombre, a, b, t):
    return (f"{nombre:<44} {a['sharpe']:>6.2f} {a['anual']*100:>7.1f}% │ "
            f"{b['sharpe']:>6.2f} {b['anual']*100:>7.1f}% {b['dd']*100:>6.1f}% {b['v27']*100:>4.0f}% │ "
            f"{t['total']*100:>7.1f}%")


ENCAB = (f"{'estrategia':<44} {'1ª mitad (elige)':>15} │ {'2ª mitad (prueba)':>30} │ {'total':>8}\n"
         f"{'':<44} {'sharpe':>6} {'anual':>8} │ {'sharpe':>6} {'anual':>8} {'DD':>7} {'v27':>5} │")


def vol_obj(R, barras_dia, ventana_dias=30, objetivo=0.40):
    """Peso para que cada activo, solo, tenga ~objetivo de volatilidad anual."""
    vol = R.rolling(int(ventana_dias * barras_dia), min_periods=int(10 * barras_dia)).std() * np.sqrt(365 * barras_dia)
    return (objetivo / vol).clip(upper=3.0)


# ── 1. tendencia ──────────────────────────────────────────────────────────
def tendencia(args):
    C, _, _ = panel("4H")
    R = C.pct_change(fill_method=None)
    bd = 6
    rwa = lista("rwa") or set()
    grupos = {
        "cripto": [s for s in C if s not in rwa],
        "rwa": [s for s in C if s in rwa],
        "todo": list(C),
    }
    print(f"{len(C.columns)} activos 4H · {C.index[0].date()} → {C.index[-1].date()}")
    print(f"  cripto={len(grupos['cripto'])} rwa={len(grupos['rwa'])}\n")
    print(ENCAB)
    salida = []
    for g, (f, s), modo in itertools.product(grupos, [(10, 30), (20, 50), (20, 100), (50, 200)], ["ls", "l"]):
        cols = grupos[g]
        if not cols:
            continue
        c = C[cols]
        sig = np.sign(c.ewm(span=f, adjust=False).mean() - c.ewm(span=s, adjust=False).mean())
        if modo == "l":
            sig = sig.clip(lower=0)
        w = sig * vol_obj(R[cols], bd)
        # promedio entre los activos que existen en esa barra
        n = c.notna().sum(axis=1).clip(lower=1)
        W = w.div(n, axis=0)
        # recálculo una vez al día (menos comisiones)
        W = W.fillna(0.0)
        W.loc[W.index.hour != 0] = np.nan
        W = W.ffill()
        r = simular(W, R[cols])
        a, b, t = mitades(r, bd)
        salida.append((a["sharpe"], fila(f"{g:<6} EMA {f}/{s} {'largo/corto' if modo=='ls' else 'solo largo'}", a, b, t)))
    for _, l in sorted(salida, reverse=True):
        print(l)


# ── 2. momentum entre monedas ─────────────────────────────────────────────
def momentum(args):
    C, _, _, V = panel("1D", min_velas=60, turnover=True)
    rwa = lista("rwa") or set()
    cols = [s for s in C if s not in rwa]
    C, V = C[cols], V[cols]
    R = C.pct_change(fill_method=None).clip(-0.9, 3)
    # universo SIN mirar al futuro: cada día, las N con más volumen en los 30 días previos
    liq30 = V.rolling(30, min_periods=20).mean()
    vivo = liq30.rank(axis=1, ascending=False) <= args.universo
    C = C.where(vivo)
    print(f"{len(cols)} monedas 1D · top {args.universo} por volumen de 30 días previos · "
          f"{C.index[0].date()} → {C.index[-1].date()}\n")
    print(ENCAB)
    salida = []
    for L, H, q, signo in itertools.product([1, 3, 7, 14, 30], [1, 3, 7], [0.1, 0.2], [1, -1]):
        mom = C.pct_change(L, fill_method=None)
        rk = mom.rank(axis=1, pct=True)
        n = mom.notna().sum(axis=1)
        largo = (rk >= 1 - q).astype(float)
        corto = (rk <= q).astype(float)
        W = signo * (largo.div(largo.sum(axis=1).clip(lower=1), axis=0) - corto.div(corto.sum(axis=1).clip(lower=1), axis=0)) / 2
        W[n < 20] = 0
        W = W.fillna(0.0)
        W = W.where(pd.Series(np.arange(len(W)) % H == 0, index=W.index), np.nan).ffill()
        r = simular(W, R)
        a, b, t = mitades(r, 1)
        nombre = f"{'momentum' if signo>0 else 'reversión'} L={L}d H={H}d q={int(q*100)}%"
        salida.append((a["sharpe"], fila(nombre, a, b, t)))
    for _, l in sorted(salida, reverse=True)[: args.top]:
        print(l)


# ── 3. funding ────────────────────────────────────────────────────────────
def funding(args):
    C, _, _ = panel("1D", min_velas=60)
    F8 = {}
    for p in glob.glob(f"{DATA}/funding/*.csv"):
        s = os.path.basename(p)[:-4]
        df = pd.read_csv(p)
        if len(df) < 30 or s not in C:
            continue
        idx = pd.to_datetime(df.ts, unit="ms", utc=True)
        F8[s] = pd.Series(df.rate.values, index=idx)
    F8 = pd.DataFrame(F8)
    # funding pagado DURANTE cada día (cobro si estás corto y es positivo)
    Fd = F8.resample("1D").sum(min_count=1)
    Fd.index = Fd.index  # velas 1D de Bitget abren a las 16:00 UTC; alineo por día
    C = C[F8.columns]
    C.index = C.index.normalize()
    C = C[~C.index.duplicated()]
    R = C.pct_change(fill_method=None).clip(-0.9, 3)
    Fd = Fd.reindex(R.index)
    R, Fd = R.loc[Fd.dropna(how="all").index], Fd.dropna(how="all")
    print(f"{len(F8.columns)} perpetuos con funding · {Fd.index[0].date()} → {Fd.index[-1].date()} ({len(Fd)} días)\n")
    # señal: funding de los últimos N días (conocido al cierre)
    print(ENCAB)
    salida = []
    for N, q, modo, umbral in itertools.product([1, 3, 7], [0.02, 0.05, 0.1], ["corto", "ls"], [0.0, 0.0003]):
        sig = Fd.rolling(N, min_periods=1).mean()
        rk = sig.rank(axis=1, pct=True)
        corto = ((rk >= 1 - q) & (sig > umbral)).astype(float)
        W = -corto.div(corto.sum(axis=1).clip(lower=1), axis=0)
        if modo == "ls":
            largo = ((rk <= q) & (sig < -umbral)).astype(float)
            W = (W + largo.div(largo.sum(axis=1).clip(lower=1), axis=0)) / 2
        r = simular(W, R, F=Fd)
        a, b, t = mitades(r, 1)
        solo_f = -(W.shift(1).fillna(0) * Fd.fillna(0)).sum(axis=1).sum()
        nombre = f"{modo:<5} top {int(q*100)}% fund {N}d >{umbral*100:.2f}% (cobro {solo_f*100:.0f}%)"
        salida.append((a["sharpe"], fila(nombre, a, b, t)))
    for _, l in sorted(salida, reverse=True)[: args.top]:
        print(l)


# ── 4. listados nuevos ────────────────────────────────────────────────────
def listados(args):
    C, H, L = panel("1D", min_velas=10)
    rwa = lista("rwa") or set()
    inicio = C.index[0] + pd.Timedelta(days=30)   # antes de esto no sé si es nuevo
    primeras = {s: C[s].first_valid_index() for s in C if s not in rwa}
    nuevos = {s: d for s, d in primeras.items() if d is not None and d > inicio}
    print(f"{len(nuevos)} perpetuos listados después de {inicio.date()} "
          f"(solo los que siguen vivos: los deslistados, que suelen caer más, no están)\n")
    filas = []
    for D, Hd, sl in itertools.product([0, 1, 3, 7], [3, 7, 14, 30], [0.0, 0.3, 0.5]):
        trades = []
        for s, d0 in nuevos.items():
            c = C[s].dropna()
            hh = H[s].reindex(c.index)
            i0 = D  # entro al cierre de la vela D
            if len(c) <= i0 + Hd:
                continue
            px = c.iloc[i0]
            fin = c.iloc[i0 + Hd]
            ret = -(fin / px - 1)
            if sl:
                maxi = hh.iloc[i0 + 1 : i0 + Hd + 1].max()
                if maxi >= px * (1 + sl):
                    ret = -sl
            trades.append((c.index[i0], max(ret, -1.0) - 2 * TAKER))
        if len(trades) < 20:
            continue
        t = pd.DataFrame(trades, columns=["fecha", "ret"]).sort_values("fecha")
        m = len(t) // 2
        a, b = t.ret.iloc[:m], t.ret.iloc[m:]
        filas.append((a.mean(), f"corto día {D:>2} · {Hd:>2} días · SL {'—' if not sl else f'{int(sl*100)}%':>4} │ "
                      f"n={len(a):>3} medio {a.mean()*100:>6.1f}% gana {(a>0).mean()*100:>3.0f}% │ "
                      f"n={len(b):>3} medio {b.mean()*100:>6.1f}% gana {(b>0).mean()*100:>3.0f}% mediana {b.median()*100:>6.1f}% peor {b.min()*100:>6.0f}%"))
    print(f"{'regla':<34} │ {'1ª mitad (elige)':^32} │ {'2ª mitad (prueba)':^60}")
    for _, l in sorted(filas, reverse=True)[: args.top]:
        print(l)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("familia", choices=["tendencia", "momentum", "funding", "listados"])
    ap.add_argument("--top", type=int, default=20)
    ap.add_argument("--universo", type=int, default=100, help="momentum: cuántas monedas líquidas")
    args = ap.parse_args()
    {"tendencia": tendencia, "momentum": momentum, "funding": funding, "listados": listados}[args.familia](args)


if __name__ == "__main__":
    main()
