#!/usr/bin/env python3
"""
BOT 3 · PORTAFOLIO DE ROI — para el torneo Copa LATAM de Bitget (equipo CriptoUNAM).

Corre AL MISMO TIEMPO que el bot de volumen (torneo/volumen.py). Cada uno hace lo
suyo: volumen.py genera volumen en UN par; este bot busca ROI en muchos activos
y casi no genera volumen. Pásale a este bot el par del bot de volumen con
--excluir para que nunca toquen la misma posición.

Dos estrategias que casi no se mueven juntas (correlación 0.06 en 2026):

  TENDENCIA (mitad del riesgo)
    Activos: los --tend-n más líquidos de torneo/universo_tendencia.txt
    (cripto + oro, plata, petróleo, acciones y forex de Bitget).
    Cada uno: LARGO si EMA 20 > EMA 100 en velas de 4H, CORTO si está abajo.
    Peso por volatilidad inversa: el oro (poco volátil) lleva más nocional
    que una altcoin, para que todos aporten el mismo riesgo.

  MOMENTUM (la otra mitad)
    Entre las 100 monedas cripto con más volumen de los últimos 30 días:
    LARGO en las --mom-n que más subieron en 30 días, CORTO en las --mom-n
    que más cayeron. Se recalcula cada 3 días.

Una vez al día, a las 16:05 UTC (10:05 en CDMX, cuando cierra la vela diaria
de Bitget), calcula el nocional objetivo de cada activo y manda órdenes de
mercado solo por la diferencia. Si la diferencia es chica (menos de
--histeresis de la posición, o menos que el mínimo del contrato) no opera:
eso ahorra comisiones.

Sin TP ni SL por operación (las salidas son las propias señales), pero con un
freno general: si el portafolio pierde --perdida-max % del capital, cierra
todo lo suyo y se detiene.

Uso:
    python torneo/portafolio.py --backtest --capital 200            # con mínimos reales de Bitget
    python torneo/portafolio.py --backtest --comparar --capital 200 # qué tamaño de universo conviene
    python torneo/portafolio.py --capital 200 --excluir ETHUSDT     # PAPEL (precios reales, órdenes simuladas)
    python torneo/portafolio.py --capital 200 --excluir ETHUSDT --live --real   # REAL
"""
import argparse
import glob
import json
import logging
import math
import os
import signal
import sys
import time
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

from dotenv import load_dotenv

from shared import consola as C
from shared.bitget_client import BitgetClient, unwrap
from shared.config import client_from_env, is_demo, missing_credentials
from shared.orders import BitgetError, load_specs, ok, qty_for


# Códigos de salida (torneo/ambos.sh los lee para saber si reiniciar un bot caído):
#   0 terminó a propósito (meta, Ctrl+C) · 2 error de configuración · 3 se activó el freno de pérdida
#   cualquier otro = se cayó, y ambos.sh lo vuelve a arrancar
def error_config(msg):
    print(msg, file=sys.stderr, flush=True)
    raise SystemExit(2)

log = logging.getLogger("portafolio")
TAKER = 0.0006
HORA_UTC = 16                      # la vela diaria de Bitget cierra a las 16:00 UTC
DATA = os.path.join(RAIZ, "data", "bitget")
ESTADO_DIR = os.path.join(RAIZ, "data", "torneo")
UNIVERSO_TEND = os.path.join(RAIZ, "torneo", "universo_tendencia.txt")
UNIVERSO_RWA = os.path.join(RAIZ, "herramientas", "universo_rwa.txt")


@dataclass
class Params:
    apal: float = 2.0          # exposición: 2 = el portafolio "normal" escalado ×2
    tend_n: int = 75           # cuántos activos de tendencia (los más líquidos)
    rapida: int = 20           # EMA rápida en velas de 4H
    lenta: int = 100           # EMA lenta en velas de 4H
    vol_obj: float = 0.40      # volatilidad anual objetivo de cada activo antes de promediar
    mom_n: int = 20            # monedas por lado en momentum
    mom_dias: int = 30         # ventana de momentum
    mom_cada: int = 3          # cada cuántos días se recalcula momentum
    mom_universo: int = 100    # entre cuántas monedas líquidas se elige
    peso_mom: float = 0.47     # iguala el riesgo de momentum al de tendencia
    tope: float = 0.25         # máximo por activo, en fracción de capital × apal
    histeresis: float = 0.30   # no reajusta si la diferencia es < 30 % de la posición
    redondeo: float = 0.5      # si el objetivo es menor al mínimo del contrato: lo sube al mínimo
                               # cuando llega a esta fracción del mínimo (1.0 = nunca lo infla)
    bruto: float = 0.0         # >0: exposición TOTAL objetivo (10 = suma de posiciones = 10 × capital),
                               # repartida por volatilidad inversa. 0 = fórmula anterior (~1-2x real)
    sl_pos: float = 0.0        # % en contra desde la entrada que cierra ESA posición (0 = sin SL)
    tp_pos: float = 0.0        # % a favor desde la entrada que cierra ESA posición (0 = sin TP)
                               # tras un SL/TP la moneda no se reabre en ese lado hasta que su señal cambie


# Con poco capital, muchas posiciones quedan bajo el mínimo de Bitget (5 USDT, o
# 0.01 XAU ≈ 40 USDT en oro). Inflarlas al mínimo concentra el riesgo, y el momentum
# con pocas monedas por lado llegó a caídas de −60 % a −130 % en el backtest.
PERFILES = {
    "completo": dict(tend_n=75, mom_n=20, peso_mom=0.47, redondeo=0.5),   # ≥ 500 USDT
    "chico": dict(tend_n=30, mom_n=20, peso_mom=0.0, redondeo=0.75),      # < 500 USDT: solo tendencia
}
CAPITAL_COMPLETO = 500


def lista(path):
    return [s for s in open(path).read().replace("\n", ",").split(",") if s.strip()] if os.path.exists(path) else []


# ── señales (las mismas en backtest y en vivo) ───────────────────────────
def senal_tendencia(C4, p):
    """C4: cierres de 4H indexados por hora de CIERRE. Devuelve peso crudo por activo
    (signo × volatilidad inversa), sin dividir entre el número de activos."""
    R = C4.pct_change(fill_method=None)
    sig = np.sign(C4.ewm(span=p.rapida, adjust=False).mean() - C4.ewm(span=p.lenta, adjust=False).mean())
    vol = R.rolling(180, min_periods=60).std() * math.sqrt(365 * 6)
    return sig * (p.vol_obj / vol).clip(upper=3.0)


def elegir_liquidos(liq_fila, candidatos, n):
    v = liq_fila.reindex(candidatos).dropna()
    return list(v.sort_values(ascending=False).index[:n])


def pesos_tendencia(wt_fila, elegidos):
    w = wt_fila.reindex(elegidos).dropna()
    w = w[w != 0] if len(w) else w
    n = len(wt_fila.reindex(elegidos).dropna())
    return (w / n).to_dict() if n else {}


def pesos_momentum(mom_fila, liq_fila, candidatos, p):
    univ = elegir_liquidos(liq_fila, candidatos, p.mom_universo)
    m = mom_fila.reindex(univ).dropna()
    if len(m) < max(20, 2 * p.mom_n):
        return {}
    m = m.sort_values()
    out = {s: -0.5 / p.mom_n for s in m.index[: p.mom_n]}
    out.update({s: 0.5 / p.mom_n for s in m.index[-p.mom_n:]})
    return out


def combinar(wt, wm, p):
    out = {}
    for s in set(wt) | set(wm):
        w = p.apal * (0.5 * wt.get(s, 0.0) + 0.5 * p.peso_mom * wm.get(s, 0.0))
        out[s] = max(-p.tope * p.apal, min(p.tope * p.apal, w))
    return out


def escalar(pesos, p):
    """Con --bruto: lleva la suma de |pesos| a exactamente p.bruto (× capital)."""
    tot = sum(abs(w) for w in pesos.values())
    if not p.bruto or not tot:
        return pesos
    return {s: w / tot * p.bruto for s, w in pesos.items()}


def nocionales(pesos, capital, minimo, actual, p):
    """Pesos → USDT por activo, respetando el mínimo de cada contrato y la histéresis."""
    obj = {}
    for s in set(pesos) | set(actual):
        n = pesos.get(s, 0.0) * capital
        m = minimo(s)
        cur = actual.get(s, 0.0)
        if abs(n) < m:
            n = math.copysign(m, n) if abs(n) >= p.redondeo * m else 0.0
        if cur and n and (cur > 0) == (n > 0):
            if abs(n - cur) < max(p.histeresis * abs(cur), m):
                n = cur
        obj[s] = n
    return {s: n for s, n in obj.items() if n or actual.get(s)}


def minimo_valido(min_qty, min_usdt, paso, precio):
    """El nocional más chico que Bitget acepta a este precio: max(mín. de cantidad,
    mín. en USDT + 5 %), redondeado HACIA ARRIBA al paso del contrato."""
    if not precio or not np.isfinite(precio):
        return float("inf")
    q = max(min_qty, min_usdt * 1.05 / precio)
    q = math.ceil(q / paso - 1e-9) * paso if paso else q
    return q * precio


def es_slot(ts):
    """¿Toca recalcular momentum en esta fecha? (días desde 1970, cada mom_cada)."""
    return lambda cada: (int(ts.timestamp() // 86400) % cada) == 0


# ── backtest ──────────────────────────────────────────────────────────────
def cargar_panel(tf, simbolos=None, desplazar=None):
    c, v = {}, {}
    for f in glob.glob(f"{DATA}/*_{tf}.csv"):
        s = os.path.basename(f)[: -len(f"_{tf}.csv")]
        if simbolos is not None and s not in simbolos:
            continue
        df = pd.read_csv(f)
        if len(df) < 40:
            continue
        idx = pd.to_datetime(df.ts, unit="ms", utc=True) + desplazar
        c[s] = pd.Series(df.close.values, index=idx)
        v[s] = pd.Series(df.turnover.values, index=idx)
    C_, V_ = pd.DataFrame(c).sort_index(), pd.DataFrame(v).sort_index()
    return C_[~C_.index.duplicated()], V_[~V_.index.duplicated()]


def minimos_bitget():
    """(min_qty, min_usdt) de cada contrato, del endpoint público de la cuenta REAL
    (la demo tiene otros mínimos y otros pares, aunque .env diga BITGET_DEMO=1)."""
    cli = BitgetClient(demo=False)
    return {s: (float(sp.min_qty), float(sp.min_usdt), float(sp.qty_step)) for s, sp in load_specs(cli).items()}


def simular(p, capital, P, V1, WT, RWA, tend_lista, mins, fee=TAKER):
    """P/V1: cierres y volumen diarios indexados por hora de cierre (16:00 UTC).
    WT: señal de tendencia muestreada a esas mismas horas."""
    R = P.pct_change(fill_method=None).clip(-0.9, 3.0)
    liq = V1.rolling(30, min_periods=20).mean()
    mom = P.pct_change(p.mom_dias, fill_method=None)
    cripto = [s for s in P.columns if s not in RWA]
    tend = [s for s in tend_lista if s in WT.columns]
    N, wm = {}, {}
    filas = []
    for t in P.index[1:]:
        r = R.loc[t]
        px = P.loc[t]
        pnl = 0.0
        for s in list(N):
            x = r.get(s)
            if x is None or not np.isfinite(x):
                if not np.isfinite(px.get(s, np.nan)):
                    del N[s]           # sin precio: se cierra al último (ret 0)
                continue
            pnl += N[s] * x
            N[s] *= 1 + x
        elegidos = elegir_liquidos(liq.loc[t], tend, p.tend_n)
        wt = pesos_tendencia(WT.loc[t] if t in WT.index else pd.Series(dtype=float), elegidos)
        if es_slot(t)(p.mom_cada):
            wm = pesos_momentum(mom.loc[t], liq.loc[t], cripto, p)
        pesos = escalar(combinar(wt, wm, p), p)

        def minimo(s, px=px):
            q, u, paso = mins.get(s, (0.0, 5.0, 0.0))
            return minimo_valido(q, u, paso, px.get(s, np.nan))

        obj = nocionales(pesos, capital, minimo, N, p)
        giro = sum(abs(obj.get(s, 0) - N.get(s, 0)) for s in set(obj) | set(N))
        pnl -= fee * giro
        N = {s: n for s, n in obj.items() if n}
        filas.append((t, pnl, giro, len(N), sum(abs(n) for n in N.values())))
    df = pd.DataFrame(filas, columns=["t", "pnl", "volumen", "posiciones", "bruto"]).set_index("t")
    return df


def resumen(df, capital, desde=None):
    d = df.loc[desde:] if desde else df
    d = d[d.bruto.cummax() > 0]
    if d.empty:
        return dict(dias=0, ret=0, dd=0, v27=0, peor27=0, meses_pos="0/0", vol_mes=0, pos=0, bruto=0, meses=pd.Series(dtype=float))
    eq = capital + d.pnl.cumsum()
    ret = eq.iloc[-1] / capital - 1
    dd = ((eq - eq.cummax()) / capital).min()
    v = (eq.shift(-27) - eq).dropna()
    meses = d.pnl.resample("ME").sum() / capital
    return dict(
        dias=len(d), ret=ret, dd=dd, v27=(v > 0).mean() if len(v) else 0,
        peor27=v.min() / capital if len(v) else 0,
        meses_pos=f"{(meses > 0).sum()}/{len(meses)}",
        vol_mes=d.volumen.sum() / max(len(d) / 30, 1), pos=d.posiciones.mean(),
        bruto=d.bruto.mean() / capital,
        meses=meses,
    )


def correr_backtest(a, p):
    print("Cargando datos de data/bitget/ ...", flush=True)
    RWA = set(lista(UNIVERSO_RWA))
    tend_lista = [s for s in lista(UNIVERSO_TEND) if s not in a.excluir]
    P, V1 = cargar_panel("1D", desplazar=pd.Timedelta(days=1))
    P, V1 = P.drop(columns=[s for s in a.excluir if s in P]), V1.drop(columns=[s for s in a.excluir if s in V1])
    C4, _ = cargar_panel("4H", set(tend_lista), desplazar=pd.Timedelta(hours=4))
    mins = minimos_bitget()
    P = P.loc["2024-04-01":]
    V1 = V1.reindex(P.index)

    def correr(pp):
        WT = senal_tendencia(C4, pp).reindex(P.index, method="ffill", tolerance=pd.Timedelta(hours=4))
        return simular(pp, a.capital, P, V1, WT, RWA, tend_lista, mins)

    if a.comparar:
        print(f"\nCapital {a.capital:,.0f} USDT · apal {p.apal} · mínimos reales de Bitget · comisión taker\n")
        print(f"{'variante':<26} {'2026':>8} {'DD':>7} {'v27':>5} {'peor27':>7} {'meses+':>7} {'posic.':>6} {'bruto':>6} {'vol/mes':>9}")
        for nombre, extra in [("chico apal 2", dict(PERFILES["chico"], apal=2)),
                              ("chico apal 3", dict(PERFILES["chico"], apal=3)),
                              ("completo apal 2", dict(PERFILES["completo"], apal=2)),
                              ("completo apal 3", dict(PERFILES["completo"], apal=3))]:
            pp = Params(**{**asdict(p), **extra})
            m = resumen(correr(pp), a.capital, "2026-01-01")
            print(f"{nombre:<26} {m['ret']*100:>7.1f}% {m['dd']*100:>6.1f}% {m['v27']*100:>4.0f}% "
                  f"{m['peor27']*100:>6.1f}% {m['meses_pos']:>7} {m['pos']:>6.1f} {m['bruto']:>5.1f}x {m['vol_mes']:>9,.0f}")
        return

    df = correr(p)
    print(C.encabezado(f"BACKTEST PORTAFOLIO · capital {a.capital:,.0f} USDT · apal {p.apal} · perfil {a.perfil}", [
        ("Tendencia", f"{p.tend_n} activos · EMA {p.rapida}/{p.lenta} 4H"),
        ("Momentum", f"{p.mom_n} largos + {p.mom_n} cortos · {p.mom_dias} días · cada {p.mom_cada}" if p.peso_mom else "apagado"),
        ("Costos", "taker 0.06 % por lado · mínimos reales de cada contrato · sin funding"),
    ]))
    for nombre, desde in [("todo el periodo", None), ("2026 (con oro, acciones y forex)", "2026-01-01")]:
        m = resumen(df, a.capital, desde)
        print(f"  {C.negritas(nombre)}: {m['dias']} días")
        print(f"    resultado {C.dinero(m['ret']*a.capital)} ({m['ret']*100:+.1f} %) · caída máx {m['dd']*100:.1f} % · "
              f"meses positivos {m['meses_pos']}")
        print(f"    ventanas de 27 días en positivo {m['v27']*100:.0f} % · la peor {m['peor27']*100:+.1f} %")
        print(f"    {m['pos']:.1f} posiciones abiertas en promedio · exposición {m['bruto']:.1f}x · "
              f"volumen {m['vol_mes']:,.0f} USDT/mes")
    m = resumen(df, a.capital, "2026-01-01")
    print("\n  Meses de 2026: " + "  ".join(f"{d:%b} {x*100:+.1f}%" for d, x in m["meses"].items()))
    print(C.gris("\n  Backtest ≠ futuro. Los RWA solo tienen ~1 año de historia; falta el funding y las monedas deslistadas."))


# ── en vivo ───────────────────────────────────────────────────────────────
class Portafolio:
    def __init__(self, a, p):
        self.a, self.p = a, p
        self.real = a.live
        # en papel: precios y reglas de la cuenta REAL, aunque .env diga BITGET_DEMO=1
        self.cli = client_from_env() if a.live else BitgetClient(demo=False)
        self.specs = load_specs(self.cli)
        self.rwa = set(lista(UNIVERSO_RWA))
        os.makedirs(ESTADO_DIR, exist_ok=True)
        self.ruta = os.path.join(ESTADO_DIR, f"portafolio_{('demo' if is_demo() else 'real') if a.live else 'papel'}.json")
        self.e = self.cargar()
        self.apalancados = set()

    # estado: qty por símbolo (con signo), caja (USDT realizados), pesos de momentum, último slot
    def cargar(self):
        if os.path.exists(self.ruta):
            e = json.load(open(self.ruta))
            if not e["qty"] and e["capital"] != self.a.capital:
                e.update(capital=self.a.capital, caja=0.0)   # sin posiciones: toma el --capital nuevo
            elif e["capital"] != self.a.capital:
                log.info(f"Sigo con el capital guardado ({e['capital']:,.2f} USDT): hay posiciones abiertas.")
            return e
        return dict(capital=self.a.capital, qty={}, caja=0.0, wm={}, ultimo=None, volumen=0.0)

    def guardar(self):
        json.dump(self.e, open(self.ruta, "w"), indent=1)

    def precios(self):
        out = {}
        for d in unwrap(ok(self.cli.get_tickers())):
            try:
                out[d["symbol"]] = (float(d["lastPrice"]), float(d.get("turnover24h") or 0))
            except (KeyError, TypeError, ValueError):
                continue
        return out

    def velas(self, sym, tf, n):
        seg = {"4H": 14400, "1D": 86400}[tf]
        for i in range(3):
            try:
                filas = unwrap(ok(self.cli.get_kline(sym, tf, n)))
                break
            except (BitgetError, OSError):
                time.sleep(1 + i)
        else:
            return None
        ahora = time.time()
        filas = [f for f in filas if int(f[0]) / 1000 + seg <= ahora + 60]   # solo velas cerradas
        if not filas:
            return None
        idx = pd.to_datetime([int(f[0]) for f in filas], unit="ms", utc=True) + pd.Timedelta(seconds=seg)
        return pd.DataFrame({"c": [float(f[4]) for f in filas], "v": [float(f[6]) for f in filas]}, index=idx).sort_index()

    def equity(self, px):
        return self.e["capital"] + self.e["caja"] + sum(q * px.get(s, (0, 0))[0] for s, q in self.e["qty"].items())

    def posiciones_bitget(self):
        out = {}
        for x in unwrap(ok(self.cli.get_positions())):
            q = float(x.get("total") or 0)
            if q:
                out[x["symbol"]] = q if str(x.get("posSide", "")).lower() == "long" else -q
        return out

    def revisar_inicio(self):
        if not self.real:
            return
        st = ok(self.cli.get_settings()).get("data") or {}
        if st.get("holdMode") == "hedge_mode":
            error_config("Tu cuenta está en modo cobertura. Cambia a 'una dirección' en Bitget.")
        ajenas = {s: q for s, q in self.posiciones_bitget().items()
                  if s not in self.e["qty"] and s not in self.a.excluir}
        if ajenas and not self.a.adoptar:
            error_config(
                "Hay posiciones abiertas que este bot no abrió: " + ", ".join(ajenas) +
                ".\nSi son del bot de volumen, pásale su par con --excluir. Si quieres que este bot "
                "las administre, agrega --adoptar.")
        if ajenas:
            px = self.precios()
            for s, q in ajenas.items():
                self.e["qty"][s] = q
                self.e["caja"] -= q * px.get(s, (0, 0))[0]
            log.info(f"Adopté {len(ajenas)} posiciones: {', '.join(ajenas)}")
            self.guardar()

    def toca(self):
        ahora = pd.Timestamp.now(tz="UTC")
        h = self.a.cada_horas
        if h >= 24:
            slot = ahora.normalize() + pd.Timedelta(hours=HORA_UTC)
            if ahora < slot + pd.Timedelta(minutes=5):
                slot -= pd.Timedelta(days=1)
        else:   # al cierre de cada vela de h horas (las de 4H cierran a las 0, 4, 8… UTC), 5 min después
            slot = (ahora - pd.Timedelta(minutes=5)).floor(f"{h}h")
        return slot, self.e["ultimo"] != str(slot)

    def objetivo(self, slot, px):
        p = self.p
        excl = set(self.a.excluir)
        vivos = {s for s in self.specs}
        tend = [s for s in lista(UNIVERSO_TEND) if s in vivos and s not in excl]
        cripto = sorted([s for s in vivos if s not in self.rwa and s not in excl and s in px],
                        key=lambda s: -px[s][1])[:200] if p.peso_mom else []
        log.info(f"Bajando velas: {len(tend)} activos de tendencia (4H y 1D) y {len(cripto)} monedas (1D)…")
        c4, c1, v1 = {}, {}, {}
        for s in tend:
            d4 = self.velas(s, "4H", 540)
            if d4 is not None:
                c4[s] = d4.c
            time.sleep(0.08)
        for s in set(tend) | set(cripto):
            d1 = self.velas(s, "1D", 60)
            if d1 is not None:
                c1[s], v1[s] = d1.c, d1.v
            time.sleep(0.08)
        C4, C1, V1 = pd.DataFrame(c4).sort_index(), pd.DataFrame(c1).sort_index(), pd.DataFrame(v1).sort_index()
        liq = V1.rolling(30, min_periods=20).mean().iloc[-1]
        wt_fila = senal_tendencia(C4, p).ffill().iloc[-1]
        elegidos = elegir_liquidos(liq, tend, p.tend_n)
        wt = pesos_tendencia(wt_fila, elegidos)
        if not p.peso_mom:
            self.e["wm"] = {}
        elif es_slot(slot)(p.mom_cada) or not self.e["wm"]:
            mom = C1.pct_change(p.mom_dias, fill_method=None).iloc[-1]
            self.e["wm"] = pesos_momentum(mom, liq, [s for s in cripto], p)
            log.info(f"Momentum recalculado: {sum(1 for w in self.e['wm'].values() if w > 0)} largos, "
                     f"{sum(1 for w in self.e['wm'].values() if w < 0)} cortos")
        pesos = combinar(wt, self.e["wm"], p)
        veto = self.e.setdefault("veto", {})
        for s in list(veto):                       # la señal cambió de lado: ya se puede volver a entrar
            if (wt_fila.get(s, 0) > 0) != (veto[s] > 0) or not wt_fila.get(s, 0):
                del veto[s]
        pesos = {s: w for s, w in pesos.items() if not (s in veto and (w > 0) == (veto[s] > 0))}
        return escalar(pesos, p)

    def minimo(self, s, px):
        sp = self.specs.get(s)
        if not sp:
            return float("inf")
        return minimo_valido(float(sp.min_qty), float(sp.min_usdt), float(sp.qty_step), px.get(s, (0, 0))[0])

    def ejecutar(self, s, usdt, px):
        """Compra (usdt>0) o vende (usdt<0) ese nocional a mercado. Devuelve la qty con signo hecha."""
        pr = px[s][0]
        sp = self.specs[s]
        actual = self.e["qty"].get(s, 0.0)
        cerrar = abs(actual * pr + usdt) < self.minimo(s, px) * 0.5   # el objetivo es 0
        if cerrar:
            q = -actual
        else:
            qs = qty_for(abs(usdt) * 1.01, pr, sp, at_least_min=abs(usdt) >= 0.95 * self.minimo(s, px))
            if not qs:
                return 0.0
            q = math.copysign(float(qs), usdt)
        if not q:
            return 0.0
        if self.real:
            if s not in self.apalancados:
                self.cli.set_leverage(s, self.a.apal_simbolo)
                self.apalancados.add(s)
            if cerrar:
                r = self.cli.close_positions(s)
            elif actual and (actual > 0) != (q > 0) and abs(q) > abs(actual):
                # voltear: primero cerrar, luego abrir el resto
                ok(self.cli.close_positions(s))
                self.registrar(s, -actual, pr)
                resto = qty_for(abs(q + actual) * pr, pr, sp)
                if not resto:
                    return -actual
                q = math.copysign(float(resto), q)
                r = self.cli.place_order(s, "BUY" if q > 0 else "SELL", "MARKET", resto)
            else:
                r = self.cli.place_order(s, "BUY" if q > 0 else "SELL", "MARKET", format(abs(q), "f"))
            if str(r.get("code")) != "00000":
                log.info(C.gris(f"   {s}: orden rechazada ({r.get('msg')})"))
                return 0.0
        self.registrar(s, q, pr)
        return q

    def registrar(self, s, q, pr):
        prev = self.e["qty"].get(s, 0.0)
        self.e["qty"][s] = prev + q
        nueva = self.e["qty"][s]
        ent = self.e.setdefault("entrada", {})     # precio promedio de entrada, para el P&L de cada posición
        if abs(nueva) < 1e-12:
            del self.e["qty"][s]
            ent.pop(s, None)
        elif not prev or (prev > 0) != (nueva > 0):
            ent[s] = pr
        elif abs(nueva) > abs(prev):
            ent[s] = (ent.get(s, pr) * abs(prev) + pr * abs(q)) / abs(nueva)
        self.e["caja"] -= q * pr + abs(q * pr) * TAKER
        self.e["volumen"] += abs(q * pr)

    def rebalancear(self, slot):
        if self.real:
            self.conciliar()      # antes de calcular: si cerraste algo a mano en Bitget, el bot lo reabre ya
        px = self.precios()
        pesos = self.objetivo(slot, px)
        actual = {s: q * px[s][0] for s, q in self.e["qty"].items() if s in px}
        cap = self.e["capital"] + 0.0
        obj = nocionales(pesos, cap, lambda s: self.minimo(s, px), actual, self.p)
        cambios = sorted(((s, n - actual.get(s, 0.0)) for s, n in obj.items()
                          if abs(n - actual.get(s, 0.0)) > 1e-9), key=lambda x: (x[1] > 0, -abs(x[1])))
        log.info(C.negritas(f"Rebalanceo {slot:%Y-%m-%d %H:%M} UTC") +
                 f"{C.SEP}{len(obj)} posiciones objetivo{C.SEP}{len(cambios)} órdenes")
        for s, d in cambios:       # primero las ventas (liberan margen), luego las compras
            q = self.ejecutar(s, d, px)
            if q:
                lado = C.senal(1 if self.e["qty"].get(s, 0) > 0 else -1 if self.e["qty"].get(s, 0) < 0 else 0)
                log.info(f"   {s:<14} {'compra' if q > 0 else 'venta ':<6} {abs(q * px[s][0]):>9,.2f} USDT → {lado} "
                         f"{abs(self.e['qty'].get(s, 0) * px[s][0]):,.2f}")
            time.sleep(0.15)
        if self.real:
            self.conciliar()
        self.e["ultimo"] = str(slot)
        self.guardar()
        eq = self.equity(px)
        log.info(f"Portafolio{C.SEP}equity {eq:,.2f} USDT ({C.dinero(eq - self.e['capital'])}){C.SEP}"
                 f"volumen acumulado {self.e['volumen']:,.0f}")
        self.tabla(px)

    def conciliar(self):
        """Si Bitget dice otra cantidad (orden parcial o rechazada), manda Bitget."""
        real = self.posiciones_bitget()
        px = None
        for s in set(self.e["qty"]) | {s for s in real if s in self.e["qty"]}:
            q_b = real.get(s, 0.0)
            q_e = self.e["qty"].get(s, 0.0)
            if abs(q_b - q_e) > 1e-9:
                px = px or self.precios()
                self.e["caja"] -= (q_b - q_e) * px.get(s, (0, 0))[0]
                if q_b:
                    self.e["qty"][s] = q_b
                else:
                    self.e["qty"].pop(s, None)
                    self.e.get("entrada", {}).pop(s, None)

    def cerrar_todo(self, motivo):
        px = self.precios()
        log.info(C.evento("🛑 CIERRO TODO", motivo, C.fondo_rojo))
        for s in list(self.e["qty"]):
            if self.real:
                self.cli.close_positions(s)
            self.registrar(s, -self.e["qty"][s], px[s][0])
        self.guardar()

    def tabla(self, px):
        """Cada posición con su lado, tamaño, entrada, precio y resultado, en colores."""
        ent = self.e.get("entrada", {})
        filas = []
        for s, q in sorted(self.e["qty"].items(), key=lambda x: -abs(x[1] * px.get(x[0], (0, 0))[0])):
            p = px.get(s, (0, 0))[0]
            e = ent.get(s, p)
            pnl = (p - e) * q + 0.0
            pct = (p / e - 1) * 100 * (1 if q > 0 else -1) + 0.0 if e else 0.0
            filas.append(f"   {C.negritas(s[:-4].ljust(9))} {C.senal(1 if q > 0 else -1)}  {abs(q * p):>7,.2f} USDT"
                         f"  {C.gris(C.px(e))} → {C.px(p)}  "
                         f"{(C.verde if pct > 0 else C.rojo if pct < 0 else C.gris)(f'{pct:+6.2f}%')}  {C.dinero(pnl)}")
        if filas:
            log.info(C.magenta("   posiciones del ROI") + C.gris("  (moneda · lado · tamaño · entrada → ahora · resultado)")
                     + "\n" + "\n".join(filas))

    def stops(self, px):
        """SL/TP de cada posición contra su precio de entrada. Cierra a mercado y veta la moneda en ese
        lado hasta que su señal de tendencia cambie."""
        if not (self.p.sl_pos or self.p.tp_pos):
            return
        ent = self.e.get("entrada", {})
        for s, q in list(self.e["qty"].items()):
            e, pr = ent.get(s), px.get(s, (0, 0))[0]
            if not e or not pr:
                continue
            mov = (pr / e - 1) * 100 * (1 if q > 0 else -1)
            motivo = "SL" if self.p.sl_pos and mov <= -self.p.sl_pos else "TP" if self.p.tp_pos and mov >= self.p.tp_pos else None
            if not motivo:
                continue
            pnl = (pr - e) * q
            if self.real:
                r = self.cli.close_positions(s)
                if str(r.get("code")) != "00000":
                    log.info(C.gris(f"   {s}: no se pudo cerrar ({r.get('msg')})"))
                    continue
            self.registrar(s, -q, pr)
            self.e.setdefault("veto", {})[s] = 1 if q > 0 else -1
            log.info(C.evento(f"{'✖' if motivo == 'SL' else '✔'} {motivo} {s}",
                              f"{'largo' if q > 0 else 'corto'} cerrado a {C.px(pr)} ({mov:+.2f} %) {C.dinero(pnl)}",
                              C.fondo_rojo if motivo == "SL" else C.fondo_verde))
        self.guardar()

    def vigilar(self):
        px = self.precios()
        self.stops(px)
        eq = self.equity(px)
        perdida = (self.e["capital"] - eq) / self.e["capital"] * 100
        if perdida >= self.a.perdida_max:
            self.cerrar_todo(f"el portafolio perdió {perdida:.1f} % (límite {self.a.perdida_max} %)")
            self.e["frenado"] = f"{pd.Timestamp.now(tz='UTC'):%Y-%m-%d %H:%M} UTC, perdió {perdida:.1f} %"
            self.guardar()
            raise SystemExit(3)
        return eq


def correr_vivo(a, p):
    if a.live:
        falta = missing_credentials()
        if falta:
            error_config(f"Faltan llaves en .env: {', '.join(falta)}")
        if not is_demo() and not a.real:
            error_config("BITGET_DEMO=0 es tu cuenta REAL. Agrega --real si de verdad quieres operar.")
    bot = Portafolio(a, p)
    if bot.e.get("frenado"):
        # El freno ya cerró todo: no reabrir solo (ni al reiniciar ambos.sh).
        print(f"El freno de pérdida ya se activó ({bot.e['frenado']}). No vuelvo a operar.\n"
              f"Para empezar de cero, borra {os.path.relpath(bot.ruta, RAIZ)}.", file=sys.stderr, flush=True)
        raise SystemExit(3)
    bot.revisar_inicio()
    modo = (C.amarillo("DEMO") if is_demo() else C.fondo_rojo(" ⚠  REAL · DINERO DE VERDAD ")) if a.live \
        else C.verde("PAPEL · precios reales, órdenes simuladas")
    print(C.encabezado("BOT DE PORTAFOLIO (ROI) · Torneo Bitget × CriptoUNAM", [
        ("Modo", modo),
        ("Capital", f"{bot.e['capital']:,.2f} USDT · " + (f"exposición total ×{p.bruto:g} ({bot.e['capital'] * p.bruto:,.0f} USDT en posiciones)"
                     if p.bruto else f"exposición ×{p.apal}") + f" · apalancamiento por par {a.apal_simbolo}x"),
        ("SL / TP", (f"cada posición: SL −{p.sl_pos:g} % · " if p.sl_pos else "sin SL por posición · ")
                    + (f"TP +{p.tp_pos:g} %" if p.tp_pos else "sin TP") + " · revisa cada " + f"{a.cada:g} s"),
        ("Perfil", a.perfil),
        ("Tendencia", f"{p.tend_n} activos más líquidos · EMA {p.rapida}/{p.lenta} 4H"),
        ("Momentum", f"{p.mom_n} largos + {p.mom_n} cortos · {p.mom_dias} días · cada {p.mom_cada} días"
                     if p.peso_mom else C.gris(f"apagado (necesita ≥ {CAPITAL_COMPLETO} USDT para diversificar)")),
        ("Rebalanceo", f"diario a las {HORA_UTC}:05 UTC (10:05 CDMX)" if a.cada_horas >= 24
                       else f"cada {a.cada_horas} h, 5 min después de cerrar la vela (UTC)"),
        ("Freno", f"cierra todo si pierde {a.perdida_max} % del capital"),
        ("No toca", (", ".join(a.excluir_usuario) or "—") + (" + oro, plata, petróleo, acciones y forex" if a.solo_cripto else "")
         if a.excluir else C.amarillo("nada excluido: ¿y el par del bot de volumen?")),
        ("Estado", os.path.relpath(bot.ruta, RAIZ)),
    ]), flush=True)
    hist, vueltas = [], 0          # balance en cada revisión (mini gráfica) y contador para la tabla
    try:
        while True:
            try:
                slot, toca = bot.toca()
                if toca or a.ahora:
                    a.ahora = False
                    bot.rebalancear(slot)
                else:
                    eq = bot.vigilar()
                    hist.append(eq)
                    largos = sum(1 for q in bot.e["qty"].values() if q > 0)
                    cortos = len(bot.e["qty"]) - largos
                    log.info(C.fondo_cian(" 📈 ROI ") + f" balance {C.negritas(f'{eq:,.2f}')} USDT "
                             f"({C.dinero(eq - bot.e['capital'])}, {(eq / bot.e['capital'] - 1) * 100:+.2f} %) {C.chispas(hist)}{C.SEP}"
                             f"{C.verde(f'▲ {largos}')} · {C.rojo(f'▼ {cortos}')}{C.SEP}"
                             + C.gris(f"siguiente rebalanceo {slot + pd.Timedelta(hours=min(a.cada_horas, 24)):%d-%m %H:%M} UTC"))
                    vueltas += 1
                    if vueltas % 6 == 0:        # la tabla completa cada ~30 min
                        bot.tabla(bot.precios())
            except BitgetError as e:
                log.error(f"Bitget respondió {e}")
            except (OSError, ValueError, KeyError, IndexError) as e:
                log.error(f"Ciclo falló: {type(e).__name__}: {e}")
            except Exception as e:  # cualquier otra cosa: se registra y el bot sigue
                log.exception(f"Error inesperado: {type(e).__name__}: {e}")
            if a.once:
                break
            time.sleep(a.cada)
    except KeyboardInterrupt:
        log.info("Detenido con Ctrl+C.")
        if a.live and bot.e["qty"]:
            if a.cerrar_al_salir:
                bot.cerrar_todo("salida manual")
            else:
                log.info("Las posiciones siguen abiertas en Bitget. Al volver a correr el bot las retoma desde "
                         f"{os.path.relpath(bot.ruta, RAIZ)}.")


def _parar(*_):
    raise KeyboardInterrupt


def main():
    # Ctrl+C (o TERM, que manda torneo/ambos.sh) siempre termina en el cierre ordenado,
    # aunque el proceso haya heredado SIGINT ignorado por correr en segundo plano.
    signal.signal(signal.SIGINT, _parar)
    signal.signal(signal.SIGTERM, _parar)
    load_dotenv(os.path.join(RAIZ, ".env"))
    d = Params()
    ap = argparse.ArgumentParser(description="Bot de portafolio (tendencia + momentum) para el ROI del torneo de Bitget.")
    for k, v in asdict(d).items():
        ap.add_argument(f"--{k.replace('_', '-')}", dest=k, type=type(v), default=v)
    ap.add_argument("--capital", type=float, default=200, help="USDT que este bot administra")
    ap.add_argument("--perfil", choices=["auto", "chico", "completo", "manual"], default="auto",
                    help=f"auto: 'completo' (tendencia + momentum) con ≥ {CAPITAL_COMPLETO} USDT, "
                         "'chico' (solo tendencia) con menos. manual: usa los --parámetros tal cual")
    ap.add_argument("--excluir", default="", help="pares que NO toca (el del bot de volumen), separados por coma")
    ap.add_argument("--solo-cripto", action="store_true",
                    help="no opera oro, plata, petróleo, acciones ni forex (excluye la lista RWA)")
    ap.add_argument("--apal-simbolo", type=int, default=10, help="apalancamiento que se fija en cada par (margen)")
    ap.add_argument("--perdida-max", type=float, default=15, help="%% del capital para cerrar todo y parar")
    ap.add_argument("--cada", type=float, default=300, help="segundos entre revisiones")
    ap.add_argument("--cada-horas", type=int, default=24, choices=[1, 2, 4, 8, 12, 24],
                    help="cada cuántas horas rebalancea (24 = diario a las 16:05 UTC)")
    ap.add_argument("--ahora", action="store_true", help="rebalancea al arrancar sin esperar a las 16:05 UTC")
    ap.add_argument("--adoptar", action="store_true", help="administrar posiciones que ya estaban abiertas")
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--real", action="store_true")
    ap.add_argument("--cerrar-al-salir", action="store_true")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--backtest", action="store_true")
    ap.add_argument("--comparar", action="store_true", help="con --backtest: varios tamaños de universo")
    a = ap.parse_args()
    a.excluir = [s.strip().upper() for s in a.excluir.split(",") if s.strip()]
    a.excluir_usuario = list(a.excluir)
    if a.solo_cripto:
        a.excluir += [s for s in lista(UNIVERSO_RWA) if s not in a.excluir]
    logging.basicConfig(level=logging.INFO, format=C.gris("%(asctime)s") + C.SEP + "%(message)s", datefmt="%H:%M:%S")
    valores = {k: getattr(a, k) for k in asdict(d)}
    if a.perfil != "manual":
        perfil = a.perfil if a.perfil != "auto" else ("completo" if a.capital >= CAPITAL_COMPLETO else "chico")
        valores.update(PERFILES[perfil])
        a.perfil = perfil
    p = Params(**valores)
    if a.backtest:
        correr_backtest(a, p)
    else:
        correr_vivo(a, p)


if __name__ == "__main__":
    main()
