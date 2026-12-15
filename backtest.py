#!/usr/bin/env python3
"""
Backtest de cualquier estrategia de estrategias/ con velas reales de Bitget.
No necesita llaves.

    python backtest.py                                    # cruce_ema, BTCUSDT, 1H
    python backtest.py --estrategia rsi --tf 15m
    python backtest.py --estrategia ruptura --canal 30    # cambia un parámetro
    python backtest.py --estrategia rsi --azar 20         # ¿le gana al azar?
    python backtest.py --todas                            # compara todas las estrategias
    python backtest.py --estrategia tendencia --tf 4H --dias 900   # más historia (2,5 años)
    python backtest.py --csv data/bitget/BTCUSDT_1H.csv   # historia guardada (herramientas/descargar_datos.py)

Usa la MISMA función `senal` que bot.py, vela por vela, así que lo que ves aquí
es lo que haría el bot. Cobra comisión en cada cambio de posición y separa el
periodo en entrenamiento (2/3) y prueba (1/3): si solo gana en uno, desconfía.
"""
import argparse
import csv
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import estrategias
from shared.bitget_client import BitgetClient, unwrap
from shared.orders import ok

COMISION = 0.0006   # 0.06 % por lado, orden a mercado
TFS = ["1m", "3m", "5m", "15m", "30m", "1H", "4H", "1D"]
VELAS_POR_DIA = {"1m": 1440, "3m": 480, "5m": 288, "15m": 96, "30m": 48, "1H": 24, "4H": 6, "1D": 1}


def bajar_velas(symbol, tf, n=1000):
    """Las últimas n velas cerradas (Bitget entrega hasta 1000 sin paginar)."""
    rows = unwrap(ok(BitgetClient().get_kline(symbol, tf, limit=n)))
    return estrategias.velas_de_bitget(rows)[:-1]   # la última sigue abierta


def bajar_historia(symbol, tf, dias):
    """Más de 1000 velas: pagina el historial público de Bitget (tarda unos segundos)."""
    from herramientas.descargar_datos import fetch_symbol
    rows = fetch_symbol(BitgetClient(), symbol, tf, dias)
    return estrategias.velas_de_bitget(rows)[:-1]


def leer_csv(ruta):
    with open(ruta) as f:
        r = csv.DictReader(f)
        t = "ts" if "ts" in r.fieldnames else "time"
        return [{"ts": int(float(x[t])), "open": float(x["open"]), "high": float(x["high"]),
                 "low": float(x["low"]), "close": float(x["close"]),
                 "volumen": float(x.get("volume") or x.get("baseVol") or 0)} for x in r]


def simular(est, p, velas, desde=0):
    """Corre la estrategia vela por vela. Devuelve rendimientos por vela y operaciones."""
    m = est.velas_necesarias(p)
    pos, rets, ops, entrada = 0, [], [], None
    for i in range(max(m, desde), len(velas) - 1):
        nueva = est.senal(velas[i - m + 1: i + 1], p, pos)
        c = velas[i]["close"]
        costo = abs(nueva - pos) * COMISION
        if nueva != pos:
            if pos:
                ops.append((c / entrada - 1) * pos - 2 * COMISION)
            entrada = c if nueva else None
            pos = nueva
        rets.append(pos * (velas[i + 1]["close"] / c - 1) - costo)
    if pos:
        ops.append((velas[-1]["close"] / entrada - 1) * pos - 2 * COMISION)
    return rets, ops


def resumen(rets, ops):
    eq, pico, dd = 1.0, 1.0, 0.0
    for r in rets:
        eq *= 1 + r
        pico = max(pico, eq)
        dd = min(dd, eq / pico - 1)
    ganadoras = sum(o > 0 for o in ops)
    return {"total": eq - 1, "dd": dd, "ops": len(ops),
            "acierto": ganadoras / len(ops) if ops else 0.0}


def barajar(velas, semilla):
    """Mismas velas en otro orden: conserva volatilidad pero borra cualquier patrón."""
    rel = [(v["open"] / a["close"], v["high"] / a["close"], v["low"] / a["close"], v["close"] / a["close"])
           for a, v in zip(velas, velas[1:])]
    random.Random(semilla).shuffle(rel)
    out, c = [velas[0]], velas[0]["close"]
    for (o, h, l, cc), v in zip(rel, velas[1:]):
        out.append({"ts": v["ts"], "open": c * o, "high": c * h, "low": c * l, "close": c * cc, "volumen": 0})
        c = c * cc
    return out


def fila(nombre, r):
    return (f"  {nombre:<14} {r['total']:+8.1%}   máx. caída {r['dd']:7.1%}   "
            f"{r['ops']:4d} operaciones   {r['acierto']:5.0%} ganadoras")


def parametros(est, extra, ap):
    """Convierte --clave valor de la terminal en los PARAMS de la estrategia."""
    p = dict(est.PARAMS)
    i = 0
    while i < len(extra):
        k = extra[i].lstrip("-").replace("-", "_")
        if k not in p or i + 1 >= len(extra):
            ap.error(f"opción desconocida {extra[i]}. Parámetros de esta estrategia: "
                     + ", ".join(f"--{x} ({v})" for x, v in p.items()))
        p[k] = type(p[k])(extra[i + 1])
        i += 2
    return p


def main():
    ap = argparse.ArgumentParser(description="Backtest de las estrategias de estrategias/",
                                 epilog="Estrategias: " + ", ".join(estrategias.disponibles()))
    ap.add_argument("--estrategia", default="cruce_ema")
    ap.add_argument("--symbol", default="BTCUSDT")
    ap.add_argument("--tf", default="1H", choices=TFS)
    ap.add_argument("--dias", type=int, default=0, help="bajar N días de historia (más de 1000 velas)")
    ap.add_argument("--csv", help="usar un CSV de herramientas/descargar_datos.py en lugar de bajar velas")
    ap.add_argument("--azar", type=int, default=0, metavar="N", help="repetir sobre N series barajadas")
    ap.add_argument("--todas", action="store_true", help="comparar todas las estrategias con sus parámetros por defecto")
    a, extra = ap.parse_known_args()

    velas = leer_csv(a.csv) if a.csv else bajar_historia(a.symbol, a.tf, a.dias) if a.dias \
        else bajar_velas(a.symbol, a.tf)
    dias = len(velas) / VELAS_POR_DIA.get(a.tf, 24)
    print(f"\n{a.csv or a.symbol} · {len(velas)} velas de {a.tf} (~{dias:.0f} días) · comisión {COMISION:.2%} por lado")
    mantener = velas[-1]["close"] / velas[0]["close"] - 1
    print(f"  {'comprar y mantener':<14} {mantener:+8.1%}\n")

    nombres = [n for n in estrategias.disponibles() if n != "plantilla"] if a.todas else [a.estrategia]
    for nombre in nombres:
        est = estrategias.cargar(nombre)
        p = dict(est.PARAMS) if a.todas else parametros(est, extra, ap)
        if not a.todas:
            print(f"{nombre}: {getattr(est, 'DESCRIPCION', '')}")
            print("  parámetros: " + ", ".join(f"{k}={v}" for k, v in p.items()) + "\n")
        if est.velas_necesarias(p) * 2 > len(velas):
            print(f"  {nombre}: necesita {est.velas_necesarias(p)} velas por decisión; hay muy pocas. "
                  f"Agrega --dias 365 para bajar más historia.\n")
            continue
        corte = len(velas) * 2 // 3
        todo = resumen(*simular(est, p, velas))
        if a.todas:
            print(fila(nombre, todo))
            continue
        ent = resumen(*simular(est, p, velas[:corte]))
        pru = resumen(*simular(est, p, velas, desde=corte))
        print(fila("todo", todo))
        print(fila("entrenamiento", ent))
        print(fila("prueba", pru))
        if a.azar:
            mejores = sum(resumen(*simular(est, p, barajar(velas, s)))["total"] >= todo["total"]
                          for s in range(a.azar))
            print(f"\n  En {mejores} de {a.azar} series al azar la estrategia ganó igual o más.")
            print("  " + ("Pocas: puede haber una ventaja real." if mejores <= a.azar * 0.1 else
                          "Muchas: el resultado no se distingue de la suerte."))
        if todo["total"] < 0 or pru["total"] < 0:
            print("\n  Pierde en algún periodo. Cambia parámetros o la regla en estrategias/" + nombre + ".py")
    print("\nMaterial educativo. Un buen backtest no garantiza ganancias.\n")


if __name__ == "__main__":
    main()
