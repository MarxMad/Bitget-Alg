#!/usr/bin/env python3
"""
Bot de cruce de medias para Bitget: el bot del taller.

    python bot.py                       # PAPEL: precios reales, órdenes simuladas, sin llaves
    python bot.py --live                # DEMO: órdenes de verdad en el entorno demo (BITGET_DEMO=1)
    python bot.py --once                # un solo ciclo y termina

La regla: EMA rápida arriba de la lenta → largo; abajo → corto. Solo decide con
velas cerradas, así que nunca cambia de opinión a media vela.

Frenos: tamaño fijo por operación, stop por operación y pérdida máxima de la
sesión. Ctrl+C lo detiene; con --live y --cerrar-al-salir también cierra la posición.
"""
import argparse
import logging
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dotenv import load_dotenv

from shared.bitget_client import unwrap
from shared.config import client_from_env, is_demo, missing_credentials
from shared.orders import BitgetError, load_specs, ok, qty_for

log = logging.getLogger("bot")
SEG = {"1m": 60, "3m": 180, "5m": 300, "15m": 900, "30m": 1800, "1H": 3600, "4H": 14400}


def ema(xs, n):
    k, out = 2 / (n + 1), [xs[0]]
    for x in xs[1:]:
        out.append(out[-1] + (x - out[-1]) * k)
    return out


def senal(closes, rapida, lenta):
    """+1 largo, -1 corto. Devuelve también las dos medias para mostrarlas."""
    f, s = ema(closes, rapida)[-1], ema(closes, lenta)[-1]
    return (1 if f > s else -1), f, s


class Bot:
    def __init__(self, a):
        self.a = a
        self.pub = client_from_env(public_only=True)
        self.cli = client_from_env() if a.live else None
        self.specs = load_specs(self.cli or self.pub)
        if a.symbol not in self.specs:
            raise SystemExit(f"{a.symbol} no existe en este entorno. Prueba BTCUSDT o ETHUSDT.")
        self.hedge = False
        self.pos = 0          # +1 largo, -1 corto, 0 sin posición
        self.entrada = None
        self.pnl = 0.0        # P&L realizado de la sesión (papel)
        self.qty = None
        self.ultima_vela = None

    # ─── datos ──────────────────────────────────────────────────────────────
    def velas(self):
        rows = unwrap(ok(self.pub.get_kline(self.a.symbol, self.a.tf, limit=self.a.lenta * 3 + 2)))
        rows = sorted(rows, key=lambda r: int(r[0]))
        abierta_hasta = int(rows[-1][0]) + SEG[self.a.tf] * 1000
        if abierta_hasta > time.time() * 1000:
            rows = rows[:-1]       # la última vela sigue abierta: no se usa
        return int(rows[-1][0]), [float(r[4]) for r in rows]

    def precio(self):
        return float(unwrap(ok(self.pub.get_tickers(self.a.symbol)))[0]["lastPrice"])

    # ─── cuenta (solo --live) ───────────────────────────────────────────────
    def preparar_cuenta(self):
        st = ok(self.cli.get_settings()).get("data") or {}
        self.hedge = st.get("holdMode") == "hedge_mode"
        r = self.cli.set_leverage(self.a.symbol, self.a.apalancamiento)
        if r.get("code") != "00000":
            log.warning(f"No pude fijar apalancamiento ({r.get('msg')}); sigo con el actual.")
        eq = float((ok(self.cli.get_account()).get("data") or {}).get("accountEquity") or 0)
        log.info(f"Cuenta {'DEMO' if is_demo() else 'REAL'} · equity {eq:,.2f} USDT · "
                 f"modo {'cobertura' if self.hedge else 'una dirección'}")
        p = self.posicion_real()
        if p:
            self.pos, self.entrada = p
            log.info(f"Ya tenías una posición {'larga' if self.pos > 0 else 'corta'}; el bot la administra.")

    def posicion_real(self):
        for p in unwrap(ok(self.cli.get_positions(self.a.symbol))):
            if float(p.get("total") or 0) > 0:
                return (1 if p.get("posSide") == "long" else -1), float(p.get("avgPrice") or 0)
        return None

    # ─── órdenes ────────────────────────────────────────────────────────────
    def cerrar(self, px, motivo):
        if not self.pos:
            return
        ganancia = (px / self.entrada - 1) * self.pos * self.a.usdt
        if self.a.live:
            ok(self.cli.close_positions(self.a.symbol))
            log.info(f"  ✖ Cierro {'largo' if self.pos > 0 else 'corto'} ({motivo}) ~{ganancia:+.2f} USDT")
        else:
            costo = self.a.usdt * 0.0006 * 2
            self.pnl += ganancia - costo
            log.info(f"  ✖ [PAPEL] Cierro {'largo' if self.pos > 0 else 'corto'} ({motivo}) "
                     f"{ganancia - costo:+.2f} USDT con comisiones")
        self.pos, self.entrada = 0, None

    def abrir(self, lado, px):
        qty = qty_for(self.a.usdt, px, self.specs[self.a.symbol], at_least_min=True)
        nombre = "LARGO" if lado > 0 else "CORTO"
        if self.a.live:
            kw = {"pos_side": "long" if lado > 0 else "short"} if self.hedge else {}
            r = ok(self.cli.place_order(self.a.symbol, "BUY" if lado > 0 else "SELL", "MARKET", qty, **kw))
            log.info(f"  ✔ Abro {nombre} {qty} {self.a.symbol} a mercado · orden {r['data'].get('orderId')}")
            time.sleep(1)
            real = self.posicion_real()
            self.entrada = real[1] if real else px
        else:
            log.info(f"  ✔ [PAPEL] Abro {nombre} {qty} {self.a.symbol} a {px:,.4f}")
            self.entrada = px
        self.pos = lado

    # ─── ciclo ──────────────────────────────────────────────────────────────
    def ciclo(self):
        t, closes = self.velas()
        lado, f, s = senal(closes, self.a.rapida, self.a.lenta)
        px = self.precio()
        flotante = (px / self.entrada - 1) * self.pos * self.a.usdt if self.pos else 0.0
        estado = {1: "largo", -1: "corto", 0: "sin posición"}[self.pos]
        log.info(f"{self.a.symbol} {px:,.4f} · EMA{self.a.rapida} {f:,.4f} · EMA{self.a.lenta} {s:,.4f} "
                 f"· señal {'LARGO' if lado > 0 else 'CORTO'} · {estado} {flotante:+.2f} USDT")

        if self.pos and flotante < -self.a.usdt * self.a.stop:
            self.cerrar(px, f"stop {self.a.stop:.0%}")
            self.bloqueado = lado      # no reabrir hasta que la señal cambie
            return
        if getattr(self, "bloqueado", None) == lado:
            return
        self.bloqueado = None
        if self.pnl < -self.a.usdt * self.a.perdida_max:
            raise SystemExit(f"🛑 Pérdida de la sesión {self.pnl:.2f} USDT: me detengo.")
        if lado != self.pos:
            self.cerrar(px, "cruce")
            self.abrir(lado, px)

    def correr(self):
        modo = "DEMO con órdenes reales" if self.a.live and is_demo() else \
               "⚠️  REAL, DINERO DE VERDAD" if self.a.live else "PAPEL (simulado)"
        log.info(f"Bot cruce de medias · {modo} · {self.a.symbol} {self.a.tf} · "
                 f"EMA {self.a.rapida}/{self.a.lenta} · {self.a.usdt} USDT por operación")
        if self.a.live:
            self.preparar_cuenta()
        while True:
            try:
                self.ciclo()
            except BitgetError as e:
                log.error(f"Bitget respondió {e}")
            except (OSError, ValueError, KeyError, IndexError) as e:
                log.error(f"Ciclo falló: {type(e).__name__}: {e}")
            if self.a.once:
                return
            time.sleep(self.a.cada)


def main():
    ap = argparse.ArgumentParser(description="Bot de cruce de medias para Bitget")
    ap.add_argument("--live", action="store_true", help="mandar órdenes (en demo si BITGET_DEMO=1)")
    ap.add_argument("--symbol", default="BTCUSDT")
    ap.add_argument("--tf", default="1m", choices=list(SEG), help="temporalidad de las velas")
    ap.add_argument("--rapida", type=int, default=9)
    ap.add_argument("--lenta", type=int, default=21)
    ap.add_argument("--usdt", type=float, default=50, help="tamaño de cada operación en USDT")
    ap.add_argument("--apalancamiento", type=int, default=2)
    ap.add_argument("--stop", type=float, default=0.02, help="pérdida por operación que la cierra (0.02 = 2%%)")
    ap.add_argument("--perdida-max", type=float, default=0.10, help="pérdida de la sesión que detiene el bot")
    ap.add_argument("--cada", type=int, default=20, help="segundos entre revisiones")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--cerrar-al-salir", action="store_true", help="con --live, cierra la posición al salir")
    ap.add_argument("--yo-se-que-es-real", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
    load_dotenv()
    if a.lenta <= a.rapida:
        ap.error("--lenta debe ser mayor que --rapida")
    if a.live:
        faltan = missing_credentials()
        if faltan:
            ap.error(f"--live necesita tus llaves en .env (falta {', '.join(faltan)}). "
                     "Sin --live corre en papel.")
        if not is_demo() and not a.yo_se_que_es_real:
            ap.error("BITGET_DEMO no está en 1: esto operaría dinero real. El taller es solo en demo.")

    bot = Bot(a)
    try:
        bot.correr()
    except KeyboardInterrupt:
        log.info("Detenido con Ctrl+C.")
        if a.live and a.cerrar_al_salir and bot.pos:
            bot.cerrar(bot.precio(), "salida")
        elif a.live and bot.pos:
            log.info("La posición sigue abierta en Bitget. Ciérrala en la app o corre con --cerrar-al-salir.")
    if not a.live:
        log.info(f"Resultado en papel: {bot.pnl:+.2f} USDT realizados.")


if __name__ == "__main__":
    main()
