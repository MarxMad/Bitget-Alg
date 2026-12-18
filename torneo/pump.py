#!/usr/bin/env python3
"""
BOT 4 · CORTO TRAS PUMP (solo PAPEL por ahora) — para medir en vivo si la ventaja del backtest se puede capturar.

Backtest (data/resultados/movers*.py, pump_real.py): tras una moneda que sube ≥ 35 % en 24 h (de cierre de 4H a cierre
de 4H) y queda muy estirada sobre su regresión de 200 velas de 4H (z > 2), un CORTO justo al cierre de la vela con
TP −2 % y SL +4 % ganó en las dos mitades del año... pero SOLO entrando en el mismo segundo del cierre:
1 minuto tarde la ventaja casi desaparece y 5 minutos tarde pierde. Este bot mide justo eso en vivo, sin mandar órdenes:

  · En el minuto 59 antes de cada cierre de 4H (00, 04, 08, 12, 16, 20 UTC) busca candidatas.
  · Al segundo 0 del cierre toma el precio (bid = lo que obtendría un corto a mercado) y abre un corto de papel.
  · Sigue el precio cada segundo hasta TP, SL o 7 días, y guarda todo en logs/pump_papel.jsonl.

    .venv/bin/python torneo/pump.py                 # corre para siempre (déjalo con caffeinate -i)
    .venv/bin/python torneo/pump.py --resumen       # resultados de lo que lleva
    .venv/bin/python torneo/pump.py --ahora         # prueba: evalúa ya con el precio actual (no espera al cierre)

Hora de los cierres en CDMX (UTC−6): 18:00, 22:00, 02:00, 06:00, 10:00, 14:00.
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

H4 = 4 * 3600
REGISTRO = os.path.join(RAIZ, "logs", "pump_papel.jsonl")
ESTADO = os.path.join(RAIZ, "logs", "pump_papel_estado.json")
MK, TK = 0.0002, 0.0006


def log(msg):
    print(f"{dt.datetime.now():%H:%M:%S} │ {msg}", flush=True)


def reintentar(fn, n=4):
    for i in range(n):
        try:
            return fn()
        except Exception:
            if i == n - 1:
                raise
            time.sleep(1 + i)


def tickers(cli):
    return {x["symbol"]: x for x in unwrap(reintentar(lambda: cli.get_tickers()))}


def cierres_4h(cli, sym):
    """Cierres de velas de 4H ya cerradas (la que se está formando no cuenta)."""
    k = unwrap(reintentar(lambda: cli.get_kline(sym, "4H", 200)))
    ahora = time.time() * 1000
    return [float(x[4]) for x in k if int(x[0]) + H4 * 1000 <= ahora + 5000]


def senal(cerrados, precio):
    """(cambio 24 h, z) tomando 'precio' como el cierre de la vela que está por cerrar."""
    if len(cerrados) < 30:
        return None, None
    c = np.array(cerrados[-199:] + [precio])
    cambio = c[-1] / c[-7] - 1                         # contra el cierre de hace 6 velas = 24 h
    y = np.log(c)
    x = np.arange(len(y))
    b, a = np.polyfit(x, y, 1)
    r = y - (a + b * x)
    return cambio, r[-1] / r.std()


def cargar_estado():
    if os.path.exists(ESTADO):
        return json.load(open(ESTADO))
    return {"abiertas": [], "ultimo_evento": {}}


def guardar_estado(st):
    os.makedirs(os.path.dirname(ESTADO), exist_ok=True)
    json.dump(st, open(ESTADO + ".tmp", "w"))
    os.replace(ESTADO + ".tmp", ESTADO)


def registrar(d):
    os.makedirs(os.path.dirname(REGISTRO), exist_ok=True)
    with open(REGISTRO, "a") as f:
        f.write(json.dumps(d) + "\n")


def candidatas(cli, a, st):
    """Monedas que, con el precio de ahora, cumplirían la señal al cierre."""
    tk = tickers(cli)
    pre = [s for s, x in tk.items() if float(x.get("price24hPcnt") or 0) * 100 >= a.umbral * 0.7
           and float(x.get("turnover24h") or 0) >= a.liquidez]
    out = {}
    for s in pre:
        try:
            cer = cierres_4h(cli, s)
        except Exception:
            continue
        out[s] = cer
    log(f"{len(pre)} monedas suben ≥ {a.umbral * 0.7:.0f} % en 24 h con ≥ {a.liquidez:,.0f} USDT negociados: las vigilo al cierre")
    return out


def abrir(cli, a, st, cands, t_cierre, prueba=False):
    """Justo al cierre: precio de cada candidata y, si cumple, corto de papel."""
    tk = tickers(cli)
    t_tom = time.time()
    for s, cer in cands.items():
        x = tk.get(s)
        if not x:
            continue
        ultimo = float(x["lastPrice"])
        bid = float(x.get("bid1Price") or ultimo)
        cambio, z = senal(cer, ultimo)
        if cambio is None:
            continue
        reciente = t_cierre - st["ultimo_evento"].get(s, 0) < 3 * 86400
        ok = cambio * 100 >= a.umbral and z > a.z and not reciente
        log(f"{s:<16} 24 h {cambio * 100:+6.1f} %  z {z:+5.2f}  {'→ CORTO de papel' if ok else '(no cumple)' if not reciente else '(ya hubo evento en 3 días)'}")
        if ok and not prueba:
            st["ultimo_evento"][s] = t_cierre
            p = dict(sym=s, t_cierre=t_cierre, t_entrada=t_tom, retraso_s=round(t_tom - t_cierre, 2), entrada=bid,
                     ultimo=ultimo, tp=bid * (1 - a.tp / 100), sl=bid * (1 + a.sl / 100), cambio=cambio, z=z,
                     min_precio=bid, max_precio=bid)
            st["abiertas"].append(p)
            registrar(dict(tipo="entrada", **p))
    if not prueba:
        guardar_estado(st)


def vigilar(cli, a, st):
    if not st["abiertas"]:
        return
    tk = tickers(cli)
    siguen = []
    for p in st["abiertas"]:
        x = tk.get(p["sym"])
        if not x:
            siguen.append(p)
            continue
        px = float(x["lastPrice"])
        p["min_precio"], p["max_precio"] = min(p["min_precio"], px), max(p["max_precio"], px)
        fin = None
        if px >= p["sl"]:
            fin = ("SL", float(x.get("ask1Price") or px), TK + TK)
        elif px <= p["tp"]:
            fin = ("TP", p["tp"], TK + MK)
        elif time.time() - p["t_entrada"] > 7 * 86400:
            fin = ("tiempo", float(x.get("ask1Price") or px), TK + TK)
        if fin:
            motivo, salida, fee = fin
            neto = (1 - salida / p["entrada"]) - fee
            usdt = neto * a.usdt
            registrar(dict(tipo="salida", sym=p["sym"], t_cierre=p["t_cierre"], motivo=motivo, salida=salida,
                           neto_pct=neto * 100, usdt=usdt, minutos=round((time.time() - p["t_entrada"]) / 60, 1)))
            log(f"✖ {motivo} {p['sym']} a {salida:.6g} · {neto * 100:+.2f} % · {usdt:+.2f} USDT con {a.usdt:,.0f} de posición (papel)")
        else:
            siguen.append(p)
    st["abiertas"] = siguen
    guardar_estado(st)


def resumen(a):
    if not os.path.exists(REGISTRO):
        print("Todavía no hay operaciones.")
        return
    filas = [json.loads(l) for l in open(REGISTRO)]
    ent = [f for f in filas if f["tipo"] == "entrada"]
    sal = [f for f in filas if f["tipo"] == "salida"]
    print(f"{len(ent)} entradas · {len(sal)} cerradas · {len(ent) - len(sal)} abiertas")
    if ent:
        print(f"Retraso promedio al tomar el precio: {np.mean([e['retraso_s'] for e in ent]):.1f} s")
    if sal:
        u = [s["usdt"] for s in sal]
        print(f"TP {sum(s['motivo'] == 'TP' for s in sal)} · SL {sum(s['motivo'] == 'SL' for s in sal)} · "
              f"tiempo {sum(s['motivo'] == 'tiempo' for s in sal)} · total {sum(u):+.2f} USDT · por operación {np.mean(u):+.2f}")
        print("Backtest de referencia: ~73 % TP y +0.21 % por operación entrando en el mismo segundo del cierre.")


def siguiente_cierre(t=None):
    t = t or time.time()
    return (int(t) // H4 + 1) * H4


def main():
    ap = argparse.ArgumentParser(description="Corto tras pump, en papel, para medir la ventaja en vivo.")
    ap.add_argument("--umbral", type=float, default=35, help="%% de subida en 24 h")
    ap.add_argument("--z", type=float, default=2.0, help="z mínimo sobre la regresión de 200 velas de 4H")
    ap.add_argument("--tp", type=float, default=2.0, help="TP en %% del precio")
    ap.add_argument("--sl", type=float, default=4.0, help="SL en %% del precio")
    ap.add_argument("--usdt", type=float, default=400, help="tamaño de posición para mostrar resultados en USDT")
    ap.add_argument("--liquidez", type=float, default=2_000_000, help="USDT negociados en 24 h como mínimo")
    ap.add_argument("--resumen", action="store_true")
    ap.add_argument("--ahora", action="store_true", help="prueba con el precio actual, sin esperar el cierre")
    a = ap.parse_args()
    if a.resumen:
        return resumen(a)
    cli = BitgetClient()
    st = cargar_estado()
    log(f"PAPEL · corto tras pump ≥ {a.umbral:g} % con z > {a.z:g} · TP −{a.tp:g} % · SL +{a.sl:g} % · no manda órdenes")
    if a.ahora:
        cands = candidatas(cli, a, st)
        abrir(cli, a, st, cands, time.time(), prueba=True)
        log("Fue solo una prueba con el precio actual: no se guardó nada.")
        return
    cands, objetivo = {}, None        # objetivo = cierre para el que ya se preparó la lista
    log(f"Siguiente cierre: {dt.datetime.fromtimestamp(siguiente_cierre()):%H:%M} (hora de tu Mac)")
    try:
        while True:
            if objetivo is None and siguiente_cierre() - time.time() <= 60:     # minuto 59: preparar la lista
                objetivo = siguiente_cierre()
                cands = candidatas(cli, a, st)
            if objetivo is not None and time.time() >= objetivo + 0.2:
                abrir(cli, a, st, cands, objetivo)
                objetivo, cands = None, {}
                log(f"Siguiente cierre: {dt.datetime.fromtimestamp(siguiente_cierre()):%H:%M} (hora de tu Mac)")
            vigilar(cli, a, st)
            cerca = objetivo is not None and objetivo - time.time() < 2
            time.sleep(0.05 if cerca else 1)
    except KeyboardInterrupt:
        log("Detenido. Las posiciones de papel abiertas se retoman al volver a correrlo.")
        resumen(a)


if __name__ == "__main__":
    main()
