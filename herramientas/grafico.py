#!/usr/bin/env python3
"""
Gráfico con análisis técnico de cualquier perpetuo de Bitget, en el navegador.

    .venv/bin/python herramientas/grafico.py BTCUSDT                 # 4H, 300 velas
    .venv/bin/python herramientas/grafico.py PIPPINUSDT --tf 1H --velas 500
    .venv/bin/python herramientas/grafico.py BTCUSDT --tf 1m --log logs/ambos_real_20261218_085749.log
    .venv/bin/python herramientas/grafico.py --scan                  # monedas con ±35 % en 24 h ahora mismo

Dibuja velas, EMA 20/50/200, soportes y resistencias (pivotes que se repiten), Fibonacci del último
tramo grande, canal de regresión de 200 velas (±2 desviaciones) y marca patrones: envolventes, martillos,
doble techo/piso, rupturas del rango y RSI extremo. Con --log pone encima las entradas y salidas del bot.
Escribe logs/grafico_<par>_<tf>.html y lo abre. Solo datos públicos: no necesita llaves ni toca tu cuenta.

Los patrones son descriptivos: en los backtests de data/resultados ninguno ganó solo, después de comisiones.
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
import time
import webbrowser

import numpy as np
import pandas as pd

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
from shared.bitget_client import BitgetClient, unwrap  # noqa: E402

HIST = "/api/v2/mix/market/history-candles"
DESFASE = int(dt.datetime.now().astimezone().utcoffset().total_seconds())   # para ver la hora de tu Mac
MS = {"1m": 60_000, "5m": 300_000, "15m": 900_000, "30m": 1_800_000, "1H": 3_600_000, "4H": 14_400_000, "1D": 86_400_000}


def velas(cli, sym, tf, n):
    fin, filas = int(time.time() * 1000), []
    while len(filas) < n:
        r = cli._get(HIST, {"symbol": sym, "productType": "USDT-FUTURES", "granularity": tf,
                            "limit": "200", "endTime": str(fin)}, signed=False)
        b = r.get("data") or []
        if not b:
            break
        filas = b + filas
        if int(b[0][0]) >= fin:
            break
        fin = int(b[0][0])
    d = pd.DataFrame(filas, columns=["ts", "open", "high", "low", "close", "vol", "turnover"]).astype(float)
    d = d.drop_duplicates("ts").sort_values("ts").tail(n).reset_index(drop=True)
    d["t"] = (d.ts // 1000).astype(int) + DESFASE
    return d


# ─── indicadores ─────────────────────────────────────────────────────────────
def rsi(c, n=14):
    d = c.diff()
    g = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    p = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + g / p.replace(0, np.nan))


def pivotes(d, k=5):
    """Máximos/mínimos locales: la vela es la más alta (baja) de k a cada lado."""
    h, l = d.high.values, d.low.values
    alt = [i for i in range(k, len(d) - k) if h[i] == h[i - k:i + k + 1].max()]
    baj = [i for i in range(k, len(d) - k) if l[i] == l[i - k:i + k + 1].min()]
    return alt, baj


def niveles(d, alt, baj, tol=0.006, minimo=2):
    """Soportes/resistencias: precios de pivotes que se repiten (dentro de ±tol), con cuántos toques."""
    pts = sorted([d.high[i] for i in alt] + [d.low[i] for i in baj])
    grupos = []
    for p in pts:
        if grupos and p <= grupos[-1][-1] * (1 + tol):
            grupos[-1].append(p)
        else:
            grupos.append([p])
    out = [(float(np.mean(g)), len(g)) for g in grupos if len(g) >= minimo]
    px = d.close.iloc[-1]
    out.sort(key=lambda x: abs(x[0] / px - 1))
    return out[:8]


def regresion(c, n=200):
    y = np.log(c.values[-n:])
    x = np.arange(len(y))
    b, a = np.polyfit(x, y, 1)
    fit = a + b * x
    s = (y - fit).std()
    return np.exp(fit), np.exp(fit + 2 * s), np.exp(fit - 2 * s), (y[-1] - fit[-1]) / s, b


def patrones(d, alt, baj, r):
    """Lista de (índice, 'arriba'/'abajo', color, texto)."""
    o, h, l, c = d.open.values, d.high.values, d.low.values, d.close.values
    m = []
    cuerpo = np.abs(c - o)
    rango = h - l + 1e-12
    for i in range(1, len(d)):
        if c[i] > o[i] and c[i - 1] < o[i - 1] and c[i] >= o[i - 1] and o[i] <= c[i - 1] and cuerpo[i] > cuerpo[i - 1]:
            m.append((i, "abajo", "#26a69a", "Envolvente alcista"))
        elif c[i] < o[i] and c[i - 1] > o[i - 1] and c[i] <= o[i - 1] and o[i] >= c[i - 1] and cuerpo[i] > cuerpo[i - 1]:
            m.append((i, "arriba", "#ef5350", "Envolvente bajista"))
        mecha_baja = min(o[i], c[i]) - l[i]
        mecha_alta = h[i] - max(o[i], c[i])
        if mecha_baja > 2 * cuerpo[i] and mecha_alta < cuerpo[i] and cuerpo[i] / rango[i] > 0.1:
            m.append((i, "abajo", "#26a69a", "Martillo"))
        elif mecha_alta > 2 * cuerpo[i] and mecha_baja < cuerpo[i] and cuerpo[i] / rango[i] > 0.1:
            m.append((i, "arriba", "#ef5350", "Estrella fugaz"))
    # doble techo / piso: dos pivotes seguidos a ±0.5 % con al menos 10 velas entre ellos
    for lista, lado, col, txt, serie in ((alt, "arriba", "#ef5350", "Doble techo", h), (baj, "abajo", "#26a69a", "Doble piso", l)):
        for a, b in zip(lista, lista[1:]):
            if b - a >= 10 and abs(serie[b] / serie[a] - 1) < 0.005:
                m.append((b, lado, col, txt))
    # ruptura del rango de 50 velas (cierre fuera del máximo/mínimo anterior)
    hh = pd.Series(h).rolling(50).max().shift(1).values
    ll = pd.Series(l).rolling(50).min().shift(1).values
    for i in range(51, len(d)):
        if c[i] > hh[i] and c[i - 1] <= hh[i - 1]:
            m.append((i, "abajo", "#42a5f5", "Rompe máx. 50"))
        elif c[i] < ll[i] and c[i - 1] >= ll[i - 1]:
            m.append((i, "arriba", "#ffa726", "Rompe mín. 50"))
    for i in range(1, len(d)):
        if r[i] >= 75 and r[i - 1] < 75:
            m.append((i, "arriba", "#ab47bc", "RSI > 75"))
        elif r[i] <= 25 and r[i - 1] > 25:
            m.append((i, "abajo", "#ab47bc", "RSI < 25"))
    return m


def fibonacci(d, n=100):
    """Fib del tramo entre el máximo y el mínimo de las últimas n velas (incluye el movimiento en curso).
    Si el máximo vino después del mínimo, el tramo es alcista y los retrocesos se miden hacia abajo."""
    w = d.tail(n)
    ih, il = w.high.idxmax(), w.low.idxmin()
    hi, lo, sube = w.high[ih], w.low[il], ih > il
    rng = hi - lo
    lv = {f: (hi - f * rng) if sube else (lo + f * rng) for f in (0.236, 0.382, 0.5, 0.618, 0.786)}
    return lo, hi, sube, lv


# ─── operaciones del bot desde su log ────────────────────────────────────────
def operaciones_log(ruta):
    """Lee entradas y salidas de torneo/volumen.py (y ambos.sh). Horas locales de la Mac → epoch."""
    m = re.search(r"(\d{8})_\d{6}", os.path.basename(ruta))
    dia = dt.datetime.strptime(m.group(1), "%Y%m%d").date() if m else dt.date.today()
    limpio = re.compile(r"\x1b\[[0-9;]*m")
    out = []
    for ln in open(ruta, errors="ignore"):
        ln = limpio.sub("", ln)
        h = re.search(r"(\d\d):(\d\d):(\d\d) │", ln)
        if not h:
            continue
        t = int(dt.datetime.combine(dia, dt.time(*map(int, h.groups()))).timestamp()) + DESFASE
        e = re.search(r"ENTRÉ (LARGO|CORTO)\s+[\d.]+ \S+ a ([\d,\.]+)", ln)
        s = re.search(r"✖ (TP|SL|SALIDA POR TIEMPO)\s+\S+ cerrado a ([\d,\.]+)\s+([+-][\d.]+) USDT", ln)
        if e:
            out.append(dict(t=t, tipo="entrada", lado=e.group(1), px=float(e.group(2).replace(",", ""))))
        elif s:
            out.append(dict(t=t, tipo=s.group(1), px=float(s.group(2).replace(",", "")), usdt=float(s.group(3))))
    return out


# ─── HTML ────────────────────────────────────────────────────────────────────
PLANTILLA = """<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><title>__TITULO__</title>
<script src="https://unpkg.com/lightweight-charts@4.2.3/dist/lightweight-charts.standalone.production.js"></script>
<style>body{margin:0;background:#0b0e11;color:#d1d4dc;font:13px -apple-system,Segoe UI,sans-serif}
#top{padding:10px 14px}#top b{color:#fff;font-size:16px}#c{height:66vh}#r{height:16vh}
#notas{padding:8px 14px;columns:2;column-gap:30px}.n{margin:2px 0}.v{color:#26a69a}.r{color:#ef5350}.g{color:#888}</style></head>
<body><div id="top"><b>__TITULO__</b> &nbsp; <span class="g">__SUB__</span></div><div id="c"></div><div id="r"></div>
<div id="notas">__NOTAS__</div><script>
const D=__DATOS__;const L=LightweightCharts;
const op={layout:{background:{color:'#0b0e11'},textColor:'#d1d4dc'},grid:{vertLines:{color:'#1e222d'},horzLines:{color:'#1e222d'}},
 timeScale:{timeVisible:true,secondsVisible:false},rightPriceScale:{borderColor:'#2a2e39'},crosshair:{mode:0}};
const ch=L.createChart(document.getElementById('c'),op);
const PF={type:'price',precision:D.dec,minMove:Math.pow(10,-D.dec)};
const v=ch.addCandlestickSeries({priceFormat:PF,upColor:'#26a69a',downColor:'#ef5350',borderVisible:false,wickUpColor:'#26a69a',wickDownColor:'#ef5350'});
v.setData(D.velas);
for(const [k,col] of [['ema20','#f0b90b'],['ema50','#42a5f5'],['ema200','#ab47bc'],['reg','#888'],['reg_up','#555'],['reg_dn','#555']]){
  if(!D[k].length)continue;const s=ch.addLineSeries({color:col,lineWidth:k.startsWith('reg_')?1:2,lineStyle:k.startsWith('reg')?2:0,
  priceFormat:PF,priceLineVisible:false,lastValueVisible:false,title:k.startsWith('reg_')?'':k});s.setData(D[k]);}
for(const p of D.lineas)v.createPriceLine({price:p.px,color:p.col,lineWidth:1,lineStyle:p.estilo,axisLabelVisible:true,title:p.txt});
v.setMarkers(D.marcas);
const rc=L.createChart(document.getElementById('r'),op);const rs=rc.addLineSeries({color:'#ab47bc',lineWidth:1});rs.setData(D.rsi);
rs.createPriceLine({price:70,color:'#555',lineStyle:2});rs.createPriceLine({price:30,color:'#555',lineStyle:2});
ch.timeScale().subscribeVisibleLogicalRangeChange(r=>{if(r)rc.timeScale().setVisibleLogicalRange(r)});
ch.timeScale().fitContent();
</script></body></html>"""


def serie(t, y):
    return [{"time": int(a), "value": float(b)} for a, b in zip(t, y) if b == b]


def grafico(a):
    cli = BitgetClient()
    d = velas(cli, a.symbol, a.tf, a.velas)
    if len(d) < 30:
        sys.exit(f"{a.symbol} {a.tf}: solo {len(d)} velas")
    c = d.close
    ema = {n: c.ewm(span=n, adjust=False).mean() for n in (20, 50, 200)}
    r = rsi(c)
    alt, baj = pivotes(d, a.pivote)
    nv = niveles(d, alt, baj)
    nreg = min(200, len(d))
    reg, up, dn, z, pend = regresion(c, nreg)
    fib = fibonacci(d, min(100, len(d)))
    pats = patrones(d, alt, baj, r.values)
    px = c.iloc[-1]

    lineas, notas = [], []
    for p, k in nv:
        es_res = p > px
        lineas.append(dict(px=p, col="#ef5350" if es_res else "#26a69a", estilo=0,
                           txt=f"{'R' if es_res else 'S'} ×{k}"))
    lineas.append(dict(px=float(d.high.max()), col="#9e9e9e", estilo=2, txt=f"máx. {len(d)} velas"))
    lineas.append(dict(px=float(d.low.min()), col="#9e9e9e", estilo=2, txt=f"mín. {len(d)} velas"))
    if fib:
        lo, hi, sube, lv = fib
        for f, p in lv.items():
            lineas.append(dict(px=p, col="#f0b90b", estilo=1, txt=f"Fib {f}"))
        notas.append(f"<div class=n>Fibonacci del último tramo {'alcista' if sube else 'bajista'}: "
                     f"{lo:,.6g} → {hi:,.6g}</div>")
    t = d.t.values
    reciente = len(d) - a.texto
    marcas = [{"time": int(t[i]), "position": "aboveBar" if lado == "arriba" else "belowBar", "color": col,
               "shape": "arrowDown" if lado == "arriba" else "arrowUp", "text": txt if i >= reciente else ""}
              for i, lado, col, txt in pats if not a.sin_patrones]
    if a.log:
        ops = operaciones_log(a.log)
        paso = MS[a.tf] // 1000
        for o in ops:
            tb = int(o["t"] // paso * paso)
            if tb < t[0] or tb > t[-1] + paso:
                continue
            if o["tipo"] == "entrada":
                marcas.append({"time": tb, "position": "belowBar" if o["lado"] == "LARGO" else "aboveBar",
                               "color": "#26a69a" if o["lado"] == "LARGO" else "#ef5350", "shape": "circle",
                               "text": "B" if o["lado"] == "LARGO" else "S"})
            else:
                marcas.append({"time": tb, "position": "inBar", "color": "#26a69a" if o["usdt"] > 0 else "#ffa726",
                               "shape": "square", "text": f"{o['usdt']:+.2f}"})
        n_sal = [o for o in ops if o["tipo"] != "entrada"]
        if n_sal:
            notas.append(f"<div class=n>Bot (log): {len(n_sal)} salidas · "
                         f"{sum(o['usdt'] for o in n_sal):+.2f} USDT según el bot · "
                         f"TP {sum(o['tipo'] == 'TP' for o in n_sal)} · tiempo {sum(o['tipo'] == 'SALIDA POR TIEMPO' for o in n_sal)} · "
                         f"SL {sum(o['tipo'] == 'SL' for o in n_sal)}</div>")
    marcas.sort(key=lambda m: m["time"])

    tend = ("alcista" if ema[20].iloc[-1] > ema[50].iloc[-1] > ema[200].iloc[-1] else
            "bajista" if ema[20].iloc[-1] < ema[50].iloc[-1] < ema[200].iloc[-1] else "mixta")
    cambio = (px / c.iloc[max(0, len(c) - 1 - int(86_400_000 / MS[a.tf]))] - 1) * 100 if MS[a.tf] < 86_400_000 else np.nan
    res = sorted([p for p, _ in nv if p > px])[:1]
    sop = sorted([p for p, _ in nv if p < px])[-1:]
    resumen = [
        f"Precio {px:,.6g} · tendencia EMA 20/50/200: <b>{tend}</b> · RSI {r.iloc[-1]:.0f}",
        f"Regresión {nreg} velas: z = <b>{z:+.2f}</b> ({'muy estirado arriba' if z > 2 else 'muy estirado abajo' if z < -2 else 'dentro del canal'})"
        f" · pendiente {pend * 100:+.3f} % por vela",
        f"Resistencia más cercana: {res[0]:,.6g} ({(res[0] / px - 1) * 100:+.2f} %)" if res else "Sin resistencia repetida arriba",
        f"Soporte más cercano: {sop[0]:,.6g} ({(sop[0] / px - 1) * 100:+.2f} %)" if sop else "Sin soporte repetido abajo",
    ]
    if cambio == cambio:
        resumen.insert(1, f"Cambio 24 h: {cambio:+.1f} %")
    ultimos = [txt for i, _, _, txt in pats if i >= len(d) - 5]
    if ultimos:
        resumen.append("Patrones en las últimas 5 velas: " + ", ".join(dict.fromkeys(ultimos)))
    notas = [f"<div class=n>{x}</div>" for x in resumen] + notas + [
        "<div class='n g'>R/S ×n = soporte o resistencia con n toques · amarillo punteado = Fibonacci · gris = regresión ±2σ. "
        "Los patrones son descriptivos: ninguno ganó solo en los backtests después de comisiones.</div>"]

    datos = dict(velas=[{"time": int(x.t), "open": x.open, "high": x.high, "low": x.low, "close": x.close} for x in d.itertuples()],
                 ema20=serie(t, ema[20]), ema50=serie(t, ema[50]), ema200=serie(t, ema[200]) if len(d) >= 200 else [],
                 reg=serie(t[-nreg:], reg), reg_up=serie(t[-nreg:], up), reg_dn=serie(t[-nreg:], dn),
                 rsi=serie(t, r), lineas=lineas, marcas=marcas,
                 dec=int(max(2, min(8, 4 - np.floor(np.log10(px))))))
    titulo = f"{a.symbol} · {a.tf}"
    sub = f"{len(d)} velas · última {dt.datetime.fromtimestamp(t[-1] - DESFASE):%d %b %H:%M} · eje en hora de tu Mac"
    html = (PLANTILLA.replace("__TITULO__", titulo).replace("__SUB__", sub)
            .replace("__NOTAS__", "".join(notas)).replace("__DATOS__", json.dumps(datos)))
    os.makedirs(os.path.join(RAIZ, "logs"), exist_ok=True)
    ruta = os.path.join(RAIZ, "logs", f"grafico_{a.symbol}_{a.tf}.html")
    open(ruta, "w").write(html)
    for x in resumen:
        print(re.sub("<[^>]+>", "", x))
    print(f"\nGráfico: {ruta}")
    if not a.no_abrir:
        webbrowser.open("file://" + ruta)


def scan(a):
    """Monedas con ±umbral % en 24 h ahora, con su z de regresión en 4H."""
    cli = BitgetClient()
    filas = []
    for x in unwrap(cli.get_tickers()):
        try:
            ch = float(x.get("price24hPcnt") or x.get("change24h") or 0) * 100
            vol = float(x.get("turnover24h") or x.get("usdtVolume") or 0)
        except (TypeError, ValueError):
            continue
        if abs(ch) >= a.umbral:
            filas.append((x["symbol"], ch, vol))
    filas.sort(key=lambda f: -abs(f[1]))
    if not filas:
        print(f"Ninguna moneda se mueve ±{a.umbral:g} % en 24 h ahora mismo.")
        return
    print(f"{'Par':<16}{'24 h':>9}{'Volumen 24h':>16}{'z 4H':>8}  Lectura")
    for sym, ch, vol in filas[:30]:
        try:
            d = velas(cli, sym, "4H", 200)
            z = regresion(d.close, min(200, len(d)))[3] if len(d) >= 30 else float("nan")
        except Exception:
            z = float("nan")
        lectura = ("pump muy estirado (z>2): el corto tras pump fue lo único positivo en el backtest, y frágil"
                   if ch >= 35 and z > 2 else "")
        print(f"{sym:<16}{ch:>+8.1f}%{vol:>16,.0f}{z:>8.2f}  {lectura}")
    print("\nVer una: .venv/bin/python herramientas/grafico.py <PAR> --tf 1H")


def main():
    ap = argparse.ArgumentParser(description="Gráfico con análisis técnico de un perpetuo de Bitget.")
    ap.add_argument("symbol", nargs="?", default="BTCUSDT")
    ap.add_argument("--tf", default="4H", choices=list(MS))
    ap.add_argument("--velas", type=int, default=300)
    ap.add_argument("--pivote", type=int, default=5, help="velas a cada lado para marcar un máximo/mínimo local")
    ap.add_argument("--texto", type=int, default=40, help="nombre del patrón solo en las últimas N velas")
    ap.add_argument("--sin-patrones", action="store_true", help="no dibujar patrones (útil con --log)")
    ap.add_argument("--log", help="log de torneo/volumen.py o ambos.sh para dibujar las operaciones del bot")
    ap.add_argument("--scan", action="store_true", help="lista las monedas con ±UMBRAL %% en 24 h")
    ap.add_argument("--umbral", type=float, default=35)
    ap.add_argument("--no-abrir", action="store_true")
    a = ap.parse_args()
    a.symbol = a.symbol.upper()
    scan(a) if a.scan else grafico(a)


if __name__ == "__main__":
    main()
