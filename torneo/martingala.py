#!/usr/bin/env python3
"""
BOT 3 · GRID MARTINGALA — para el torneo Copa LATAM de Bitget (equipo CriptoUNAM).

Abre un LARGO y un CORTO pequeños al mismo tiempo (necesita la cuenta en MODO COBERTURA).
Cada lado es una escalera:

  · Si el precio va --paso % en contra del último escalón, compra (o vende) otro escalón
    más grande, con la escalera de tamaños de abajo (×1, ×1.6, ×2, ×2.6 … hasta --niveles).
  · Cuando el precio regresa lo suficiente, cierra TODO ese lado con una ganancia pequeña
    (primer escalón: +0.37 × paso; varios escalones: una ganancia fija en USDT) y vuelve a empezar.
  · Escalones y TP son órdenes limit post-only (maker, 0.02 %). Solo el primer escalón entra a mercado.

El riesgo: si el precio se va muy lejos en una sola dirección, la escalera crece mucho.
Por eso --freno: si la pérdida (realizada + flotante) llega a ese número de USDT, cierra todo
a mercado y se detiene. Sin freno, en el backtest algunas ventanas de 25 días perdían la cuenta entera.

Backtest (BTC, velas de 5m, un año, cada ventana de 25 días): ver torneo/README.md.

Uso:
    python torneo/martingala.py                                   # PAPEL: precio real, órdenes simuladas
    BITGET_DEMO=1 python torneo/martingala.py --live              # DEMO
    BITGET_DEMO=0 python torneo/martingala.py --live --real       # REAL (cuenta en modo cobertura)
"""
import argparse
import json
import logging
import os
import signal
import sys
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

from dotenv import load_dotenv

from shared import consola as C
from shared.bitget_client import BitgetClient, unwrap
from shared.config import client_from_env, is_demo, missing_credentials
from shared.orders import BitgetError, load_specs, ok, qty_for

log = logging.getLogger("martingala")
MAKER, TAKER = 0.0002, 0.0006
# Escalera de tamaños (múltiplos del primer escalón), la misma del backtest.
ESCALERA = [1, 1.6, 2, 2.6, 3.4, 4.4, 7.4, 12.4, 21, 22, 40.8, 50, 70, 78, 90, 98,
            110, 118, 130, 138, 150, 158, 170, 178]
NOMBRE = {1: "LARGO", -1: "CORTO"}
POS_SIDE = {1: "long", -1: "short"}


def error_config(msg):
    print(msg, file=sys.stderr, flush=True)
    raise SystemExit(2)


class Lado:
    """Una escalera (larga o corta). Guarda cada escalón como (precio, nocional USDT, qty)."""

    def __init__(self, s, d=None):
        self.s = s
        self.esc = [tuple(x) for x in (d or {}).get("esc", [])]

    def dump(self):
        return {"esc": self.esc}

    @property
    def qty(self):
        return sum(q for _, _, q in self.esc)

    @property
    def nocional(self):
        return sum(n for _, n, _ in self.esc)

    def flotante(self, px):
        return self.s * (self.qty * px - self.nocional)

    def objetivo(self, base, paso):
        """Precio de TP de todo el lado (misma regla que el backtest)."""
        tp1 = paso * 0.37
        if len(self.esc) == 1:
            return self.esc[0][0] * (1 + self.s * tp1)
        meta = 40 * base * tp1                      # ganancia fija en USDT al cerrar una escalera
        return (self.nocional + self.s * (meta + self.nocional * MAKER)) / self.qty

    def siguiente(self, paso):
        return self.esc[-1][0] * (1 - self.s * paso)


class Bot:
    def __init__(self, a, pub, spec, cli=None):
        self.a, self.pub, self.spec, self.cli = a, pub, spec, cli
        self.paso = a.paso / 100
        self.lados = {1: Lado(1), -1: Lado(-1)}
        self.pnl = 0.0              # realizado, con comisiones (aprox. en real)
        self.volumen = 0.0
        self.cierres = 0
        self.puestas = None         # firma de las órdenes que hay en Bitget
        self.t_resumen = 0
        self.peor = 0.0

    # ─── estado entre reinicios ─────────────────────────────────────────────
    def cargar(self, ruta):
        if ruta and os.path.exists(ruta):
            d = json.load(open(ruta))
            self.pnl, self.volumen, self.cierres = d["pnl"], d["volumen"], d.get("cierres", 0)
            self.lados = {1: Lado(1, d["largo"]), -1: Lado(-1, d["corto"])}
            log.info(f"Sigo la sesión anterior: {self.cierres} cierres{C.SEP}volumen {self.volumen:,.0f}"
                     f"{C.SEP}resultado {C.dinero(self.pnl)}")

    def guardar(self, ruta):
        if ruta:
            tmp = ruta + ".tmp"
            json.dump({"pnl": self.pnl, "volumen": self.volumen, "cierres": self.cierres,
                       "largo": self.lados[1].dump(), "corto": self.lados[-1].dump()}, open(tmp, "w"))
            os.replace(tmp, ruta)

    # ─── utilidades ─────────────────────────────────────────────────────────
    def precio(self):
        return float(unwrap(ok(self.pub.get_tickers(self.a.symbol)))[0]["lastPrice"])

    def qty_escalon(self, i, px):
        return qty_for(self.a.base * ESCALERA[i], px, self.spec, at_least_min=True)

    def pnl_total(self, px):
        return self.pnl + sum(l.flotante(px) for l in self.lados.values())

    def registrar_escalon(self, L, px, qty, taker=False):
        n = float(qty) * px
        L.esc.append((px, n, float(qty)))
        self.pnl -= n * (TAKER if taker else MAKER)
        self.volumen += n
        txt = f"escalón {len(L.esc)} · {qty} a {C.px(px)} · {L.qty:g} en total (~{L.nocional:,.0f} USDT)"
        log.info(C.evento(f"＋ {NOMBRE[L.s]}", txt, C.fondo_verde if L.s > 0 else C.fondo_rojo))

    def registrar_cierre(self, L, px, taker=False):
        g = L.flotante(px) - L.qty * px * (TAKER if taker else MAKER)
        self.pnl += L.flotante(px) - L.qty * px * (TAKER if taker else MAKER)
        self.volumen += L.qty * px
        self.cierres += 1
        log.info(C.evento(f"✔ TP {NOMBRE[L.s]}", f"{len(L.esc)} escalones a {C.px(px)}", C.fondo_verde)
                 + f"  {C.dinero(g)}{C.SEP}sesión {C.dinero(self.pnl)}")
        L.esc = []

    # ─── papel: el precio real decide los llenados ──────────────────────────
    def ciclo_papel(self, px):
        for s, L in self.lados.items():
            if not L.esc:
                self.registrar_escalon(L, px, self.qty_escalon(0, px), taker=True)
                continue
            n0 = len(L.esc)
            while len(L.esc) < self.a.niveles and (px - L.siguiente(self.paso)) * s <= 0:
                p = L.siguiente(self.paso)
                self.registrar_escalon(L, p, self.qty_escalon(len(L.esc), p))
            if len(L.esc) == n0 and (px - L.objetivo(self.a.base, self.paso)) * s >= 0:
                self.registrar_cierre(L, L.objetivo(self.a.base, self.paso))

    # ─── real / demo: las órdenes viven en Bitget ───────────────────────────
    def posiciones(self):
        out = {1: 0.0, -1: 0.0}
        for p in unwrap(ok(self.cli.get_positions(self.a.symbol))):
            q = float(p.get("total") or 0)
            if q > 0:
                out[1 if p.get("posSide") == "long" else -1] += q
        return out

    def orden(self, s, abrir, tipo, qty, precio=None):
        """abrir=True suma a la posición de ese lado; abrir=False la reduce."""
        compra = (s > 0) == abrir
        return self.cli.place_order(self.a.symbol, "BUY" if compra else "SELL", tipo, qty,
                                    price=None if precio is None else self.fmt(precio),
                                    time_in_force="POST_ONLY" if tipo == "LIMIT" else "GTC",
                                    pos_side=POS_SIDE[s])

    def fmt(self, p):
        t = self.tick
        return f"{round(round(p / t) * t, 10):.10f}".rstrip("0").rstrip(".")

    def ciclo_real(self, px):
        pos = self.posiciones()
        cambio = False
        for s, L in self.lados.items():
            q = pos[s]
            eps = float(self.spec.qty_step) / 2
            if L.esc and q < eps:
                # Bitget cerró el lado: se llenó el TP (o lo cerraste a mano).
                self.registrar_cierre(L, L.objetivo(self.a.base, self.paso))
                cambio = True
            while L.esc and q > L.qty + eps and len(L.esc) < self.a.niveles:
                # se llenó el siguiente escalón (o parte): registro lo que de verdad hay en Bitget;
                # el resto de una orden a medio llenar se cancela al volver a poner las órdenes
                p = L.siguiente(self.paso)
                nominal = float(self.qty_escalon(len(L.esc), p))
                qty = min(nominal, q - L.qty)
                self.registrar_escalon(L, p, f"{qty:.8f}".rstrip("0").rstrip("."))
                cambio = True
            if not L.esc and q < eps:
                qty = self.qty_escalon(0, px)
                ok(self.orden(s, True, "MARKET", qty))
                self.registrar_escalon(L, px, qty, taker=True)
                cambio = True
        firma = tuple((s, len(L.esc)) for s, L in self.lados.items())
        if cambio or firma != self.puestas:
            self.poner_ordenes(px)
            self.puestas = firma

    def poner_ordenes(self, px):
        ok(self.cli.cancel_all_orders(self.a.symbol))
        for s, L in self.lados.items():
            if not L.esc:
                continue
            tgt = L.objetivo(self.a.base, self.paso)
            if (px - tgt) * s >= 0:
                # el precio ya pasó el TP: post-only sería rechazada; cierro a mercado (en ganancia)
                ok(self.cli.close_positions(self.a.symbol, POS_SIDE[s]))
                self.registrar_cierre(L, px, taker=True)
                continue
            r = self.orden(s, False, "LIMIT", f"{L.qty:.8f}".rstrip("0").rstrip("."), tgt)
            if r.get("code") != "00000":
                log.warning(C.gris(f"   TP {NOMBRE[s]} no aceptado ({r.get('msg')}); reintento en el siguiente ciclo"))
                self.puestas = None
            if len(L.esc) < self.a.niveles:
                p = L.siguiente(self.paso)
                r = self.orden(s, True, "LIMIT", self.qty_escalon(len(L.esc), p), p)
                if r.get("code") != "00000":
                    log.warning(C.gris(f"   escalón {NOMBRE[s]} no aceptado ({r.get('msg')}); reintento"))
                    self.puestas = None

    def cerrar_todo(self, px):
        if self.cli:
            self.cli.cancel_all_orders(self.a.symbol)
        for s, L in self.lados.items():
            if L.esc:
                if self.cli:
                    ok(self.cli.close_positions(self.a.symbol, POS_SIDE[s]))
                self.registrar_cierre(L, px, taker=True)

    def resumen(self, px, forzar=False):
        if not forzar and time.time() - self.t_resumen < self.a.cada_linea:
            return
        self.t_resumen = time.time()
        partes = []
        for s, L in self.lados.items():
            if L.esc:
                partes.append(f"{NOMBRE[s]} {len(L.esc)} esc. {C.dinero(L.flotante(px))} → TP {C.px(L.objetivo(self.a.base, self.paso))}")
        log.info(f"{C.px(px)}{C.SEP}{' · '.join(partes)}{C.SEP}realizado {C.dinero(self.pnl)}"
                 f"{C.SEP}total {C.dinero(self.pnl_total(px))}{C.SEP}vol {self.volumen:,.0f}")


def correr(a):
    if a.live:
        falta = missing_credentials()
        if falta:
            error_config(f"Faltan llaves en .env: {', '.join(falta)}")
        if not is_demo() and not a.real:
            error_config("BITGET_DEMO=0 es tu cuenta REAL. Agrega --real si de verdad quieres operar.")
    pub = client_from_env(public_only=True) if a.live else BitgetClient()
    spec = load_specs(pub)[a.symbol]
    inst = unwrap(ok(pub.get_instruments(a.symbol)))[0]
    tick = 10 ** -int(inst.get("pricePrecision") or 2) if not inst.get("priceMultiplier") else float(inst["priceMultiplier"])
    cli = None
    if a.live:
        cli = client_from_env()
        try:
            st = ok(cli.get_settings()).get("data") or {}
        except BitgetError as e:
            if str(e.code) == "40099":
                error_config("Bitget dice que la llave no es de este entorno (40099). Con BITGET_DEMO=1 necesitas una "
                             "llave DEMO: en Bitget cambia a 'Trading demo' y crea ahí la API key. Tu .env tiene una llave "
                             "de la cuenta real. Sin llave demo, pruébalo en PAPEL (sin --live).")
            raise
        if st.get("holdMode") != "hedge_mode":
            error_config("Este bot necesita la cuenta en MODO COBERTURA (largo y corto a la vez). "
                         "Cámbialo en Bitget: Futuros → ajustes → modo de posición. "
                         "Ojo: el bot de volumen pide 'una dirección', así que no pueden ir en la misma cuenta.")
        r = cli.set_leverage(a.symbol, a.apal)
        if r.get("code") != "00000":
            log.warning(f"No pude fijar apalancamiento ({r.get('msg')}).")
    bot = Bot(a, pub, spec, cli)
    bot.tick = tick
    sesion = a.sesion or os.path.join(RAIZ, "logs", f"martingala_{a.symbol}_{'demo' if is_demo() else 'real'}.json" if a.live
                                      else f"martingala_{a.symbol}_papel.json")
    os.makedirs(os.path.dirname(sesion), exist_ok=True)
    if a.nueva and os.path.exists(sesion):
        os.remove(sesion)
    bot.cargar(sesion)
    if a.live:
        pos = bot.posiciones()
        for s in (1, -1):
            if pos[s] > 0 and not bot.lados[s].esc:
                error_config(f"Ya hay un {NOMBRE[s]} abierto en {a.symbol} que este bot no conoce. "
                             f"Ciérralo en Bitget o usa otro --symbol.")
    modo = (C.amarillo("DEMO") if is_demo() else C.fondo_rojo(" ⚠  REAL · DINERO DE VERDAD ")) if a.live \
        else C.verde("PAPEL · precio real, órdenes simuladas")
    print(C.encabezado(f"GRID MARTINGALA · {a.symbol} · Torneo Bitget × CriptoUNAM", [
        ("Modo", modo),
        ("Escalón 1", f"~{a.base:g} USDT por lado (largo y corto) · apalancamiento {a.apal}x"),
        ("Escalera", f"otro escalón cada {a.paso}% en contra, hasta {a.niveles} (×1, ×1.6, ×2, ×2.6, ×3.4 …)"),
        ("Máximo", f"{a.base * sum(ESCALERA[:a.niveles]):,.0f} USDT por lado si llena los {a.niveles} escalones"),
        ("TP", f"1 escalón: +{a.paso * 0.37:.2f}% · varios: +{40 * a.base * a.paso / 100 * 0.37:.2f} USDT por escalera (maker)"),
        ("Freno", f"pérdida de {a.freno:g} USDT (realizada + flotante): cierra todo y se detiene"),
    ]), flush=True)
    frenado = False
    px = None
    try:
        while True:
            try:
                px = bot.precio()
                bot.ciclo_real(px) if a.live else bot.ciclo_papel(px)
                bot.peor = min(bot.peor, bot.pnl_total(px))
                bot.resumen(px)
            except BitgetError as e:
                log.error(f"Bitget respondió {e}")
            except (OSError, ValueError, KeyError, IndexError) as e:
                log.error(f"Ciclo falló: {type(e).__name__}: {e}")
            bot.guardar(sesion)
            if px and bot.pnl_total(px) <= -a.freno:
                log.warning(C.evento("🛑 FRENO", f"pérdida {bot.pnl_total(px):.2f} USDT: cierro todo", C.fondo_rojo))
                bot.cerrar_todo(px)
                frenado = True
                break
            if a.once:
                break
            time.sleep(a.cada)
    except KeyboardInterrupt:
        log.info("Detenido con Ctrl+C.")
    finally:
        if a.live and not frenado:
            if a.cerrar_al_salir and px:
                bot.cerrar_todo(px)
                log.info("Cerré las dos escaleras a mercado.")
            else:
                log.info("Las escaleras y sus órdenes siguen en Bitget; al volver a correr el bot las retoma.")
        bot.guardar(sesion)
    if px:
        bot.resumen(px, forzar=True)
    log.info(f"{C.negritas('Sesión')}{C.SEP}{bot.cierres} escaleras cerradas{C.SEP}volumen {bot.volumen:,.0f}"
             f"{C.SEP}realizado {C.dinero(bot.pnl)} (aprox., con comisiones){C.SEP}peor momento {C.dinero(bot.peor)}")
    if frenado:
        raise SystemExit(3)


def _parar(*_):
    raise KeyboardInterrupt


def main():
    signal.signal(signal.SIGINT, _parar)
    signal.signal(signal.SIGTERM, _parar)
    load_dotenv(os.path.join(RAIZ, ".env"))
    ap = argparse.ArgumentParser(description="Grid martingala de dos lados para el torneo de Bitget.")
    ap.add_argument("--symbol", default="BTCUSDT")
    ap.add_argument("--base", type=float, default=9, help="USDT del primer escalón (BTC: mínimo ~9 = 0.0002 BTC)")
    ap.add_argument("--paso", type=float, default=0.8, help="%% en contra entre escalones")
    ap.add_argument("--niveles", type=int, default=16, help="máximo de escalones por lado (hasta 24)")
    ap.add_argument("--freno", type=float, default=150, help="USDT de pérdida que cierran todo y detienen el bot")
    ap.add_argument("--apal", type=int, default=20, help="apalancamiento del par")
    ap.add_argument("--cada", type=float, default=5, help="segundos entre ciclos")
    ap.add_argument("--cada-linea", type=float, default=60, help="segundos entre líneas de estado")
    ap.add_argument("--live", action="store_true", help="manda órdenes a Bitget")
    ap.add_argument("--real", action="store_true", help="confirma que es tu cuenta real")
    ap.add_argument("--cerrar-al-salir", action="store_true", help="al detenerlo, cierra las escaleras a mercado")
    ap.add_argument("--sesion", default="", help="archivo de estado (por defecto logs/martingala_<par>_<modo>.json)")
    ap.add_argument("--nueva", action="store_true", help="borra el estado guardado y empieza de cero")
    ap.add_argument("--once", action="store_true")
    a = ap.parse_args()
    a.niveles = max(1, min(a.niveles, len(ESCALERA)))
    logging.basicConfig(level=logging.INFO, format=C.gris("%(asctime)s") + C.SEP + "%(message)s", datefmt="%H:%M:%S")
    correr(a)


if __name__ == "__main__":
    main()
