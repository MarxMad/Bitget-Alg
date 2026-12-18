#!/usr/bin/env python3
"""
BOT 5 · ROI DE CAJA (solo PAPEL) — BTC y ETH, 25 USDT de margen a 50x (1,250 de posición).

Cada minuto, con las últimas 200 velas de 1 minuto:
  · Caja = máximo y mínimo de esas 200 velas. Estado: RANGO si la eficiencia ER = |cambio 200| / suma de |cambios|
    es menor que --er; si no, TENDENCIA y no opera.
  · En rango pone órdenes pendientes a --margen % de la altura de la caja de cada extremo: afuera (atrapa las mechas
    que rompen la caja) o adentro. La primera que se llene gana; valen 30 min.
  · TP = +5 % neto del margen (7 % bruto = 0.14 % del precio). SL = 33 % del margen (0.66 % del precio).
  · Al cerrar (TP o SL) vuelve a analizar el gráfico.

Backtest de un año de 1m (data/resultados/estado_caja2.py): las 64 variantes pierden. La mejor (BTC, caja ≥ 2.5 %,
órdenes 10 % afuera) llega al TP el 84 % de las veces y necesita 88 %. Este bot lo mide en vivo sin mandar órdenes.

    caffeinate -i .venv/bin/python torneo/caja.py            # papel, BTC y ETH
    .venv/bin/python torneo/caja.py --resumen
"""
import argparse
import datetime as dt
import json
import os
import sys
import time

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
from shared.bitget_client import BitgetClient, unwrap  # noqa: E402

REGISTRO = os.path.join(RAIZ, "logs", "caja_papel.jsonl")
MK, TK = 0.0002, 0.0006


def log(m):
    print(f"{dt.datetime.now():%H:%M:%S} │ {m}", flush=True)


def velas(cli, sym):
    k = unwrap(cli.get_kline(sym, "1m", 202))
    ahora = time.time() * 1000
    k = [x for x in k if int(x[0]) + 60_000 <= ahora]          # solo velas cerradas
    k = k[-200:]
    return (np.array([float(x[2]) for x in k]), np.array([float(x[3]) for x in k]), np.array([float(x[4]) for x in k]))


def analizar(cli, sym, a):
    H, L, C = velas(cli, sym)
    if len(C) < 200:
        return None
    er = abs(C[-1] - C[0]) / np.abs(np.diff(C)).sum()
    hi, lo = H.max(), L.min()
    alto = hi - lo
    est = "rango" if er < a.er and alto / C[-1] >= a.caja_min / 100 else "tendencia" if er >= a.er else "caja angosta"
    m = a.margen / 100 * alto * (1 if a.lado == "adentro" else -1)
    return dict(estado=est, er=er, hi=hi, lo=lo, compra=lo + m, venta=hi - m, t=time.time())


def registrar(d):
    os.makedirs(os.path.dirname(REGISTRO), exist_ok=True)
    with open(REGISTRO, "a") as f:
        f.write(json.dumps(d) + "\n")


def resumen(a):
    if not os.path.exists(REGISTRO):
        return print("Todavía no hay operaciones.")
    s = [json.loads(l) for l in open(REGISTRO) if '"salida"' in l]
    if not s:
        return print("Todavía no hay operaciones cerradas.")
    u = [x["usdt"] for x in s]
    tp = sum(x["motivo"] == "TP" for x in s)
    print(f"{len(s)} operaciones · TP {tp} ({tp / len(s) * 100:.0f} %) · SL {len(s) - tp} · total {sum(u):+.2f} USDT · por operación {np.mean(u):+.2f}")
    print("Para no perder hace falta ~88 % de TP. Backtest: 82–84 %.")


def main():
    ap = argparse.ArgumentParser(description="ROI de caja de 200 velas de 1m, en papel.")
    ap.add_argument("--pares", default="BTCUSDT,ETHUSDT")
    ap.add_argument("--margen", type=float, default=10, help="%% de la altura de la caja para las órdenes")
    ap.add_argument("--lado", default="afuera", choices=["afuera", "adentro"], help="órdenes afuera o adentro de la caja")
    ap.add_argument("--er", type=float, default=0.2, help="eficiencia máxima para considerar RANGO")
    ap.add_argument("--caja-min", type=float, default=1.0, help="altura mínima de la caja en %%")
    ap.add_argument("--tp", type=float, default=0.14, help="TP en %% del precio (0.14 = 5 %% neto del margen a 50x)")
    ap.add_argument("--sl", type=float, default=0.66, help="SL en %% del precio (0.66 = 33 %% del margen a 50x)")
    ap.add_argument("--nocional", type=float, default=1250, help="25 USDT × 50")
    ap.add_argument("--resumen", action="store_true")
    a = ap.parse_args()
    if a.resumen:
        return resumen(a)
    cli = BitgetClient()
    pares = [p.strip().upper() for p in a.pares.split(",")]
    est = {p: {"plan": None, "pos": None} for p in pares}
    log(f"PAPEL · caja de 200 velas de 1m en {', '.join(pares)} · órdenes {a.margen:g} % {a.lado} · TP {a.tp}% · SL {a.sl}% · "
        f"{a.nocional:,.0f} de posición · no manda órdenes")
    try:
        while True:
            tk = {x["symbol"]: float(x["lastPrice"]) for x in unwrap(cli.get_tickers()) if x["symbol"] in est}
            for p, e in est.items():
                px = tk.get(p)
                if px is None:
                    continue
                if e["pos"]:
                    q = e["pos"]
                    fin = None
                    if (px <= q["sl"]) if q["lado"] > 0 else (px >= q["sl"]):
                        fin = ("SL", q["sl"], MK + TK)
                    elif (px >= q["tp"]) if q["lado"] > 0 else (px <= q["tp"]):
                        fin = ("TP", q["tp"], 2 * MK)
                    if fin:
                        mot, sal, fee = fin
                        neto = q["lado"] * (sal / q["entrada"] - 1) - fee
                        registrar(dict(tipo="salida", par=p, motivo=mot, entrada=q["entrada"], salida=sal,
                                       usdt=neto * a.nocional, minutos=round((time.time() - q["t"]) / 60, 1)))
                        log(f"✖ {mot} {p} {'LARGO' if q['lado'] > 0 else 'CORTO'} {q['entrada']:,.2f} → {sal:,.2f} · "
                            f"{neto * a.nocional:+.2f} USDT (papel)")
                        e["pos"], e["plan"] = None, None
                    continue
                pl = e["plan"]
                if pl is None or time.time() - pl["t"] > 30 * 60 or (pl["estado"] != "rango" and time.time() - pl["t"] > 60):
                    pl = e["plan"] = analizar(cli, p, a)
                    if pl:
                        txt = (f"compra {pl['compra']:,.2f} · venta {pl['venta']:,.2f}" if pl["estado"] == "rango" else "no opera")
                        log(f"{p} · {pl['estado']} (ER {pl['er']:.2f}) · caja {pl['lo']:,.2f}–{pl['hi']:,.2f} · {txt}")
                if not pl or pl["estado"] != "rango":
                    continue
                lado = 1 if px < pl["compra"] else -1 if px > pl["venta"] else 0
                if lado:
                    ent = pl["compra"] if lado > 0 else pl["venta"]
                    e["pos"] = dict(lado=lado, entrada=ent, t=time.time(), tp=ent * (1 + lado * a.tp / 100),
                                    sl=ent * (1 - lado * a.sl / 100))
                    registrar(dict(tipo="entrada", par=p, lado=lado, entrada=ent, caja=[pl["lo"], pl["hi"]], er=pl["er"]))
                    log(f"✔ {'COMPRA' if lado > 0 else 'VENTA'} {p} a {ent:,.2f} · TP {e['pos']['tp']:,.2f} · SL {e['pos']['sl']:,.2f} (papel)")
            time.sleep(2)
    except KeyboardInterrupt:
        log("Detenido.")
        resumen(a)


if __name__ == "__main__":
    main()
