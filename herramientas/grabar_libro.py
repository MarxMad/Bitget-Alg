#!/usr/bin/env python3
"""
Graba el libro de órdenes y los trades públicos de Bitget (USDT-M) para medir
si el libro predice el precio lo suficiente como para que el market maker gane
más que la comisión (0.04 % por vuelta maker → maker).

Solo usa endpoints públicos: no necesita claves ni toca tu cuenta.

    python herramientas/grabar_libro.py                          # ETHUSDT, cada 1 s
    python herramientas/grabar_libro.py --symbols ETHUSDT,BTCUSDT,SOLUSDT
    python herramientas/grabar_libro.py --horas 24               # se detiene solo

Escribe en data/libro/<SÍMBOLO>/ un par de archivos por día (UTC):
    AAAA-MM-DD_libro.csv    ts, bid, ask, tamaños de los 5 primeros niveles y sumas a 15 niveles
    AAAA-MM-DD_trades.csv   ts, precio, tamaño, lado (buy = alguien compró a mercado), id

Déjalo corriendo varios días (mejor con mercado tranquilo y con mercado movido) y
luego mide con:  python herramientas/analizar_libro.py
"""
import argparse
import csv
import os
import signal
import sys
import time
from collections import deque
from datetime import datetime, timezone

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

from shared.bitget_client import BitgetClient  # noqa: E402

NIVELES = 5
COLS_LIBRO = (["ts", "bid", "ask"]
              + [f"bsz{i}" for i in range(1, NIVELES + 1)]
              + [f"asz{i}" for i in range(1, NIVELES + 1)]
              + ["bsz15", "asz15", "bpx15", "apx15"])
COLS_TRADES = ["ts", "precio", "tam", "lado", "id"]


class Grabador:
    def __init__(self, cli, symbol):
        self.cli, self.symbol = cli, symbol
        self.dir = os.path.join(RAIZ, "data", "libro", symbol)
        os.makedirs(self.dir, exist_ok=True)
        self.vistos = deque(maxlen=5000)
        self.vistos_set = set()
        self.dia = None
        self.f_libro = self.f_trades = None
        self.n_libro = self.n_trades = self.huecos = 0

    def abrir(self, dia):
        for f in (self.f_libro, self.f_trades):
            if f:
                f.close()
        self.dia = dia
        rutas = []
        for nombre, cols in (("libro", COLS_LIBRO), ("trades", COLS_TRADES)):
            ruta = os.path.join(self.dir, f"{dia}_{nombre}.csv")
            nuevo = not os.path.exists(ruta)
            f = open(ruta, "a", newline="")
            w = csv.writer(f)
            if nuevo:
                w.writerow(cols)
            rutas.append((f, w))
        (self.f_libro, self.w_libro), (self.f_trades, self.w_trades) = rutas

    def tomar(self):
        dia = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        if dia != self.dia:
            self.abrir(dia)
        d = self.cli.get_depth(self.symbol, 15)
        if d.get("code") == "00000":
            b, a = d["data"]["b"], d["data"]["a"]
            if b and a:
                ts = int(d["data"].get("ts") or d.get("requestTime"))
                fila = [ts, b[0][0], a[0][0]]
                fila += [float(b[i][1]) if i < len(b) else 0.0 for i in range(NIVELES)]
                fila += [float(a[i][1]) if i < len(a) else 0.0 for i in range(NIVELES)]
                fila += [round(sum(float(x[1]) for x in b), 6), round(sum(float(x[1]) for x in a), 6),
                         b[-1][0], a[-1][0]]
                self.w_libro.writerow(fila)
                self.n_libro += 1
        t = self.cli.get_recent_fills(self.symbol, 100)
        if t.get("code") == "00000":
            nuevos = [x for x in t["data"] if x["execId"] not in self.vistos_set]
            # si los 100 son nuevos, probablemente hubo más trades de los que alcanzamos a ver
            if self.n_trades and len(nuevos) == len(t["data"]) == 100:
                self.huecos += 1
            for x in sorted(nuevos, key=lambda x: int(x["ts"])):
                if len(self.vistos) == self.vistos.maxlen:
                    self.vistos_set.discard(self.vistos[0])
                self.vistos.append(x["execId"])
                self.vistos_set.add(x["execId"])
                self.w_trades.writerow([x["ts"], x["price"], x["size"], x["side"], x["execId"]])
                self.n_trades += 1
        self.f_libro.flush()
        self.f_trades.flush()

    def cerrar(self):
        for f in (self.f_libro, self.f_trades):
            if f:
                f.close()


def _parar(*_):
    raise KeyboardInterrupt


def main():
    signal.signal(signal.SIGINT, _parar)
    signal.signal(signal.SIGTERM, _parar)
    ap = argparse.ArgumentParser(description="Graba libro de órdenes y trades públicos de Bitget.")
    ap.add_argument("--symbols", default="ETHUSDT", help="pares separados por coma")
    ap.add_argument("--cada", type=float, default=1.0, help="segundos entre fotos del libro")
    ap.add_argument("--horas", type=float, default=0, help="detenerse tras estas horas (0 = nunca)")
    a = ap.parse_args()
    cli = BitgetClient(demo=False)   # datos públicos de la cuenta REAL (el demo tiene otro libro)
    grab = [Grabador(cli, s.strip().upper()) for s in a.symbols.split(",") if s.strip()]
    inicio = time.time()
    ultimo_reporte = 0
    print(f"Grabando {', '.join(g.symbol for g in grab)} cada {a.cada}s en data/libro/ · Ctrl+C para parar", flush=True)
    try:
        while True:
            t0 = time.time()
            for g in grab:
                try:
                    g.tomar()
                except Exception as e:   # red caída, respuesta rara: se salta esta foto
                    print(f"  {g.symbol}: error {type(e).__name__}: {e}", flush=True)
            if time.time() - ultimo_reporte > 300:
                ultimo_reporte = time.time()
                h = (time.time() - inicio) / 3600
                for g in grab:
                    print(f"{datetime.now():%H:%M:%S} │ {g.symbol} │ {h:.1f} h │ {g.n_libro:,} fotos del libro │ "
                          f"{g.n_trades:,} trades │ huecos {g.huecos}", flush=True)
            if a.horas and time.time() - inicio > a.horas * 3600:
                break
            time.sleep(max(0.0, a.cada - (time.time() - t0)))
    except KeyboardInterrupt:
        pass
    finally:
        for g in grab:
            g.cerrar()
            print(f"{g.symbol}: {g.n_libro:,} fotos · {g.n_trades:,} trades · huecos {g.huecos}")


if __name__ == "__main__":
    main()
