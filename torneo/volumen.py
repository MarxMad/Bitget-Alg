#!/usr/bin/env python3
"""
BOT 1 · VOLUMEN — para el torneo Copa LATAM de Bitget (equipo CriptoUNAM).

Objetivo: hacer el mayor volumen de futuros posible pagando lo mínimo en comisiones.
No busca ganar dinero: busca que cada 100,000 USDT de volumen cuesten lo menos posible.

Cómo funciona (un ciclo cada --cada segundos):

  1. SIN POSICIÓN  → pone dos órdenes limit "post-only" (solo maker):
                     una COMPRA en el mejor bid y una VENTA en el mejor ask.
                     Si el precio se aleja más de --recotizar %, las cancela y las vuelve a poner.
  2. SE LLENA UNA  → cancela la otra y pone la salida:
       TP  (take profit)  limit post-only a entrada ± --tp %          → comisión maker
       SL  (stop loss)    si el precio va --sl % en contra: cierra a mercado → comisión taker
       TIEMPO             si a los --tiempo segundos no tocó el TP, la salida persigue
                          el mejor precio del libro (sigue siendo maker) hasta cerrar.
  3. CERRADO       → suma el volumen (entrada + salida) y vuelve al paso 1.

Frenos: --perdida-max (USDT de la sesión) y --meta-volumen (se detiene al llegar).

Comisiones VIP 0 de futuros en Bitget: maker 0.02 %, taker 0.06 % por lado.
Una vuelta maker → maker cuesta 0.04 % del tamaño; con TP de 0.05 % la vuelta deja +0.01 %.
Backtest 14 días de 1m (BTC y ETH): cuesta 25-55 USDT por cada 100,000 de volumen.

Uso:
    python torneo/volumen.py --backtest --dias 7                 # medirlo con velas de 1m
    python torneo/volumen.py                                     # PAPEL: libro real, órdenes simuladas
    python torneo/volumen.py --live --real --usdt 100            # REAL (cuenta en modo una dirección)
"""
import argparse
import json
import logging
import os
import signal
import sys
import time
from dataclasses import dataclass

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

log = logging.getLogger("volumen")
MAKER, TAKER = 0.0002, 0.0006


@dataclass
class Params:
    tp: float = 0.04          # % sobre la entrada donde se pone la salida maker
    sl: float = 0.50          # % en contra que cierra a mercado
    tiempo: int = 600         # segundos antes de perseguir el precio para salir
    recotizar: float = 0.02   # % que se aleja el precio antes de mover las órdenes de entrada
    flujo: float = 0.92       # 0 = cotiza siempre los dos lados. >0: solo entra del lado del flujo de
                              # órdenes a mercado de los últimos 10 s, cuando |flujo| ≥ este umbral


def costo_vuelta(salida_maker=True):
    return MAKER + (MAKER if salida_maker else TAKER)


# ─── backtest con velas de 1m ────────────────────────────────────────────────
def recorrido(v):
    """Camino dentro de la vela. Pesimista: primero va en contra del cierre."""
    if v["close"] >= v["open"]:
        return (v["open"], v["low"], v["high"], v["close"])
    return (v["open"], v["high"], v["low"], v["close"])


def backtest(p: Params, velas, nocional, tick_pct=0.0001):
    """
    Supuestos (a propósito en contra nuestra, porque 1m no muestra el libro):
      - Las dos entradas se ponen en la apertura de la vela.
      - Se llena el lado que pierde: si la vela cierra abajo, se llenó la COMPRA.
        (Un market maker real a veces llena los dos lados y gana el spread; aquí nunca.)
      - El TP solo se llena si el precio lo cruza por un tick (no basta con tocarlo).
      - Si en la misma vela se tocan TP y SL, cuenta el SL.
      - La salida por tiempo cierra al cierre de esa vela como maker.
    """
    res = dict(vueltas=0, tp=0, sl=0, tiempo=0, pnl=0.0, volumen=0.0, peor=0.0)
    pico = 0.0
    lado, entrada, desde = 0, None, None
    t_vela = max(1, round(p.tiempo / 60))
    for i, v in enumerate(velas):
        if not lado:
            if v["high"] > v["open"] * (1 + tick_pct) or v["low"] < v["open"] * (1 - tick_pct):
                lado = 1 if v["close"] < v["open"] else -1
                entrada, desde = v["open"], i
                camino = recorrido(v)[1:]
            else:
                continue
        else:
            camino = recorrido(v)
        tp = entrada * (1 + lado * p.tp / 100)
        sl = entrada * (1 - lado * p.sl / 100)
        salida = None
        for x in camino:
            if (x - sl) * lado <= 0:
                salida = (sl, "sl")
                break
            if (x - tp) * lado >= entrada * tick_pct:
                salida = (tp, "tp")
                break
        if not salida and i - desde >= t_vela:
            salida = (v["close"], "tiempo")
        if salida:
            px, motivo = salida
            bruto = (px / entrada - 1) * lado * nocional
            costo = nocional * costo_vuelta(motivo != "sl")
            res["pnl"] += bruto - costo
            res["volumen"] += 2 * nocional
            res["vueltas"] += 1
            res[motivo] += 1
            pico = max(pico, res["pnl"])
            res["peor"] = min(res["peor"], res["pnl"] - pico)
            lado = 0
    return res


def correr_backtest(a, p):
    from backtest import bajar_historia
    print(C.encabezado(f"BACKTEST · BOT DE VOLUMEN · {a.symbol}", [
        ("Datos", f"{a.dias} días de velas de 1m de Bitget"),
        ("Tamaño", f"{a.usdt:,.0f} USDT por orden"),
        ("Salidas", f"TP +{p.tp}% (maker) · SL −{p.sl}% (mercado) · tiempo {p.tiempo}s (maker)"),
        ("Comisión", f"maker {MAKER:.2%} · taker {TAKER:.2%}"),
    ]), flush=True)
    velas = bajar_historia(a.symbol, "1m", a.dias)
    mitad = len(velas) // 2
    for nombre, tramo in (("Todo", velas), ("1a mitad", velas[:mitad]), ("2a mitad", velas[mitad:])):
        r = backtest(p, tramo, a.usdt)
        por_100k = r["pnl"] / r["volumen"] * 100_000 if r["volumen"] else 0
        print(f"  {C.negritas(nombre.ljust(9))} {r['vueltas']:>5} vueltas · TP {r['tp']} · SL {r['sl']} · tiempo {r['tiempo']}"
              f"{C.SEP}volumen {r['volumen']:>12,.0f}{C.SEP}resultado {C.dinero(r['pnl'])}"
              f"{C.SEP}{C.dinero(por_100k)} por cada 100k{C.SEP}peor racha {r['peor']:,.2f}")
    print()
    return backtest(p, velas, a.usdt)


# ─── papel y real ────────────────────────────────────────────────────────────
class Libro:
    def __init__(self, pub, symbol):
        self.pub, self.symbol = pub, symbol

    def mejores(self):
        d = unwrap(ok(self.pub.get_depth(self.symbol, 5)))
        return float(d["b"][0][0]), float(d["a"][0][0])

    def flujo(self, ventana_s=10):
        """(compras − ventas a mercado) / total de los últimos ventana_s segundos, en [-1, 1].
        Es la señal que mejor bajó el costo en herramientas/analizar_libro.py (BTC, fuera de muestra)."""
        t = unwrap(ok(self.pub.get_recent_fills(self.symbol, 100)))
        if not t:
            return 0.0
        ahora = max(time.time() * 1000, max(int(x["ts"]) for x in t))
        neto = tot = 0.0
        for x in t:
            if int(x["ts"]) >= ahora - ventana_s * 1000:
                q = float(x["size"])
                tot += q
                neto += q if x["side"].lower() == "buy" else -q
        return neto / tot if tot else 0.0


class Ejecutor:
    """Interfaz común: papel simula los llenados con el libro real; real manda órdenes a Bitget."""

    def poner(self, lado, precio, qty, reduce=False): ...
    def cancelar_todo(self): ...
    def posicion(self): ...           # (lado, qty, precio_promedio) o (0, 0, None)
    def cerrar_mercado(self): ...


class Papel(Ejecutor):
    def __init__(self, libro):
        self.libro = libro
        self.ordenes = []             # [lado, precio, qty, reduce]
        self.pos = (0, 0.0, None)

    def poner(self, lado, precio, qty, reduce=False):
        self.ordenes.append([lado, precio, float(qty), reduce])

    def cancelar_todo(self):
        self.ordenes = []

    def simular(self, bid, ask):
        """Una compra limit se llena solo si alguien vende por debajo: el ask baja hasta nuestro precio."""
        for o in list(self.ordenes):
            lado, precio, qty, reduce = o
            if (lado > 0 and ask <= precio) or (lado < 0 and bid >= precio):
                self.ordenes.remove(o)
                l, q, e = self.pos
                if reduce or (l and l != lado):
                    self.pos = (0, 0.0, None)
                    self.ordenes = []
                else:
                    self.pos = (lado, qty, precio)

    def posicion(self):
        return self.pos

    def cerrar_mercado(self):
        self.pos = (0, 0.0, None)
        self.ordenes = []


class Real(Ejecutor):
    def __init__(self, cli, symbol):
        self.cli, self.symbol = cli, symbol

    def poner(self, lado, precio, qty, reduce=False):
        r = self.cli.place_order(self.symbol, "BUY" if lado > 0 else "SELL", "LIMIT", qty,
                                 price=str(precio), reduce_only=reduce, time_in_force="POST_ONLY")
        if r.get("code") != "00000":
            log.info(C.gris(f"   orden no aceptada ({r.get('msg')}); se reintenta en el siguiente ciclo"))

    def cancelar_todo(self):
        self.cli.cancel_all_orders(self.symbol)

    def posicion(self):
        for p in unwrap(ok(self.cli.get_positions(self.symbol))):
            q = float(p.get("total") or 0)
            if q > 0:
                return (1 if p.get("posSide") == "long" else -1), q, float(p.get("avgPrice") or 0)
        return 0, 0.0, None

    def cerrar_mercado(self):
        self.cli.cancel_all_orders(self.symbol)
        ok(self.cli.close_positions(self.symbol))


def redondear(precio, tick):
    return round(round(precio / tick) * tick, 10)


class BotVolumen:
    def __init__(self, a, p: Params, ej: Ejecutor, libro: Libro, spec, tick):
        self.a, self.p, self.ej, self.libro, self.spec, self.tick = a, p, ej, libro, spec, tick
        self.citas = None             # (bid, ask) de las entradas puestas
        self.lados = None             # lados cotizados: (1, -1), (1,), (-1,) o ()
        self.entrada = None           # (lado, qty, precio, t)
        self.salida_px = None
        self.volumen = 0.0
        self.pnl = 0.0
        self.vueltas = dict(tp=0, sl=0, tiempo=0)
        self.t_linea = 0.0            # última línea de estado impresa (se imprime cada --cada-linea s o si cambia algo)
        self.ultimo_que = None
        self.t_resumen = 0.0           # 0: el primer resumen sale al arrancar
        self.eq0 = None               # balance de la cuenta al arrancar (solo en vivo)
        self.hist = []                # balance de la cuenta en cada resumen, para la mini gráfica

    def linea(self, que, texto):
        """Imprime el estado si cambió o si ya pasaron --cada-linea segundos (sin repetir la misma línea cada 2 s)."""
        ahora = time.time()
        if que != self.ultimo_que or ahora - self.t_linea >= self.a.cada_linea:
            log.info(texto)
            self.t_linea, self.ultimo_que = ahora, que

    def resumen(self, cli=None, forzar=False):
        """📊 cada 5 min: balance de la cuenta, avance a la meta, gasto y salidas."""
        if not forzar and time.time() - self.t_resumen < 300:
            return
        self.t_resumen = time.time()
        cuenta = ""
        if cli is not None:
            try:
                eq = float((cli.get_account().get("data") or {}).get("accountEquity") or 0)
                if eq:
                    self.eq0 = self.eq0 or eq
                    self.hist.append(eq)
                    cuenta = (f"cuenta {C.negritas(f'{eq:,.2f}')} USDT ({C.dinero(eq - self.eq0)} desde el arranque) "
                              f"{C.chispas(self.hist)}{C.SEP}")
            except Exception:
                pass
        v = self.vueltas
        log.info(C.fondo_cian(" 📊 VOLUMEN ") + " " + cuenta
                 + f"volumen {self.volumen:,.0f} {C.barra(self.volumen / self.a.meta_volumen, 10)} "
                 + C.gris(f"{self.volumen / self.a.meta_volumen:.1%} de la meta") + C.SEP
                 + f"sesión {C.dinero(self.pnl)} · gasto {C.barra(-min(self.pnl, 0) / self.a.perdida_max, 8, C.rojo)} "
                 + C.gris(f"{max(-self.pnl, 0.0) + 0.0:.1f}/{self.a.perdida_max:g}") + C.SEP
                 + C.verde(f"TP {v['tp']}") + " · " + C.rojo(f"SL {v['sl']}") + " · " + C.amarillo(f"tiempo {v['tiempo']}"))

    def registrar_cierre(self, px, motivo):
        lado, qty, entrada, _ = self.entrada
        nocional = qty * entrada
        bruto = (px / entrada - 1) * lado * nocional
        costo = nocional * costo_vuelta(motivo != "sl")
        self.pnl += bruto - costo
        self.volumen += 2 * nocional
        self.vueltas[motivo] += 1
        txt = {"tp": "TP", "sl": "SL", "tiempo": "SALIDA POR TIEMPO"}[motivo]
        estilo = C.fondo_verde if motivo == "tp" else C.fondo_rojo if motivo == "sl" else C.fondo_amarillo
        log.info(C.evento(f"✖ {txt}", f"{'largo' if lado > 0 else 'corto'} cerrado a {C.px(px)}", estilo)
                 + f"  {C.dinero(bruto - costo)}{C.SEP}volumen {self.volumen:,.0f}{C.SEP}sesión {C.dinero(self.pnl)}")
        self.entrada, self.salida_px, self.citas, self.lados = None, None, None, None

    def ciclo(self):
        bid, ask = self.libro.mejores()
        if isinstance(self.ej, Papel):
            self.ej.simular(bid, ask)
        lado, qty, prom = self.ej.posicion()

        # ¿se cerró la posición que teníamos? (llenó el TP o la salida por tiempo)
        if self.entrada and not lado:
            # TP solo si la salida quedó a favor (antes usaba abs(): una salida por tiempo con pérdida salía como "TP")
            l0 = self.entrada[0]
            # con TP de 1 tick el redondeo deja la salida un poco abajo de --tp: basta con medio tick a favor
            minimo = min(self.p.tp * 0.99, self.tick / self.entrada[2] * 50)
            motivo = "tp" if self.salida_px and (self.salida_px / self.entrada[2] - 1) * l0 * 100 >= minimo else "tiempo"
            self.registrar_cierre(self.salida_px or (bid + ask) / 2, motivo)

        if not lado:
            medio = (bid + ask) / 2
            lados = (1, -1)
            f = None
            if self.p.flujo:
                f = self.libro.flujo()
                lados = (1,) if f >= self.p.flujo else (-1,) if f <= -self.p.flujo else ()
            lejos = self.citas and abs(self.citas[0] / bid - 1) * 100 > self.p.recotizar
            if not self.citas or lejos or lados != self.lados:
                self.ej.cancelar_todo()
                q = qty_for(self.a.usdt, medio, self.spec, at_least_min=True)
                for l in lados:
                    self.ej.poner(l, bid if l > 0 else ask, q)
                self.citas, self.lados = (bid, ask), lados
            que = {(1, -1): f"compra {C.px(self.citas[0])} · venta {C.px(self.citas[1])}",
                   (1,): f"solo compra {C.px(self.citas[0])}", (-1,): f"solo venta {C.px(self.citas[1])}",
                   (): "sin órdenes: el flujo no da señal"}[lados]
            fl = ""
            if f is not None:
                fl = (C.verde if f >= self.p.flujo else C.rojo if f <= -self.p.flujo else C.gris)(f"flujo {f:+.2f}") + C.SEP
            icono = C.amarillo("◌ esperando señal") if not lados else C.cian("◎ orden puesta")
            self.linea(("espera", lados), f"{C.negritas(self.a.symbol)} {C.cian(C.px(bid))} / {C.cian(C.px(ask))}{C.SEP}"
                       + fl + f"{icono}: {que}{C.SEP}volumen {self.volumen:,.0f}{C.SEP}sesión {C.dinero(self.pnl)}")
            return

        # hay posición
        if not self.entrada or self.entrada[0] != lado:
            self.ej.cancelar_todo()
            self.entrada = (lado, qty, prom, time.time())
            self.salida_px = redondear(prom * (1 + lado * self.p.tp / 100), self.tick)
            self.ej.poner(-lado, self.salida_px, format(qty, "f").rstrip("0").rstrip("."), reduce=True)
            log.info(C.evento(f"✔ ENTRÉ {'LARGO' if lado > 0 else 'CORTO'}", f"{qty:g} {self.a.symbol} a {C.px(prom)}",
                              C.fondo_verde if lado > 0 else C.fondo_rojo)
                     + C.gris(f"  TP {C.px(self.salida_px)} · SL {C.px(prom * (1 - lado * self.p.sl / 100))}"))
        _, _, entrada, t0 = self.entrada
        precio = bid if lado > 0 else ask
        movimiento = (precio / entrada - 1) * lado * 100
        if movimiento <= -self.p.sl:
            self.ej.cerrar_mercado()
            self.registrar_cierre(precio, "sl")
            return
        if time.time() - t0 >= self.p.tiempo:
            nuevo = ask if lado > 0 else bid          # salir como maker al mejor precio del libro
            if nuevo != self.salida_px:
                self.ej.cancelar_todo()
                self.salida_px = nuevo
                self.ej.poner(-lado, nuevo, format(qty, "f").rstrip("0").rstrip("."), reduce=True)
        abierto = movimiento / 100 * qty * entrada
        en_salida = time.time() - t0 >= self.p.tiempo
        self.linea(("pos", en_salida), f"{C.negritas(self.a.symbol)} {C.cian(C.px(precio))}{C.SEP}"
                   f"{C.senal(lado)} desde {C.px(entrada)}{C.SEP}"
                   f"{C.recorrido_sl_tp(movimiento, self.p.sl, self.p.tp)}{C.SEP}"
                   f"{(C.verde if movimiento > 0 else C.rojo if movimiento < 0 else C.gris)(f'{movimiento:+.3f}%')} "
                   f"{C.dinero(abierto)}{C.SEP}"
                   + (C.amarillo(f"saliendo en {C.px(self.salida_px)}") if en_salida else C.reloj(time.time() - t0, self.p.tiempo)))


def correr_vivo(a, p):
    if a.live:
        falta = missing_credentials()
        if falta:
            error_config(f"Faltan llaves en .env: {', '.join(falta)}")
        if not is_demo() and not a.real:
            error_config("BITGET_DEMO=0 es tu cuenta REAL. Agrega --real si de verdad quieres operar.")
    pub = client_from_env(public_only=True) if a.live else BitgetClient()
    specs = load_specs(pub)
    spec = specs[a.symbol]
    inst = unwrap(ok(pub.get_instruments(a.symbol)))[0]
    tick = 10 ** -int(inst.get("pricePrecision") or 2) if not inst.get("priceMultiplier") else float(inst["priceMultiplier"])
    libro = Libro(pub, a.symbol)
    if a.live:
        cli = client_from_env()
        st = ok(cli.get_settings()).get("data") or {}
        if st.get("holdMode") == "hedge_mode":
            error_config("Tu cuenta está en modo cobertura. Cambia a 'una dirección' en Bitget (Futuros → ajustes).")
        r = cli.set_leverage(a.symbol, a.apalancamiento)
        if r.get("code") != "00000":
            log.warning(f"No pude fijar apalancamiento ({r.get('msg')}).")
        ej = Real(cli, a.symbol)
        if ej.posicion()[0]:
            if not a.cerrar_previa:
                error_config(f"Ya tienes una posición abierta en {a.symbol}. Ciérrala o usa otro --symbol.")
            ej.cancelar_todo()
            ej.cerrar_mercado()
            log.warning("Cerré a mercado la posición que dejó la vuelta anterior del bot.")
        ej.cancelar_todo()
    else:
        ej = Papel(libro)
    modo = (C.amarillo("DEMO") if is_demo() else C.fondo_rojo(" ⚠  REAL · DINERO DE VERDAD ")) if a.live \
        else C.verde("PAPEL · libro real, órdenes simuladas")
    print(C.encabezado(f"BOT DE VOLUMEN · {a.symbol} · Torneo Bitget × CriptoUNAM", [
        ("Modo", modo),
        ("Tamaño", f"{a.usdt:,.0f} USDT por orden · apalancamiento {a.apalancamiento}x · revisa cada {a.cada}s"),
        ("Entrada", "compra en el mejor bid y venta en el mejor ask, post-only (maker)" if not p.flujo else
                    f"solo del lado del flujo a mercado de los últimos 10 s, si |flujo| ≥ {p.flujo} · post-only (maker)"),
        ("TP", f"+{p.tp}% sobre la entrada, limit post-only (maker)"),
        ("SL", f"−{p.sl}% en contra, a mercado (taker)"),
        ("Tiempo", f"a los {p.tiempo}s sin TP, la salida persigue el mejor precio (maker)"),
        ("Frenos", f"pérdida máx. {a.perdida_max:g} USDT · meta {a.meta_volumen:,.0f} USDT de volumen"
                   + (f" · máx. {a.gasto_dia:g} USDT por día" if a.gasto_dia else "")
                   + (f" · piso de la cuenta {a.piso:g} USDT" if a.piso else "")),
    ]), flush=True)
    bot = BotVolumen(a, p, ej, libro, spec, tick)
    # --sesion: el gasto y el volumen se acumulan entre reinicios, para que un bot que se cayó
    # y volvió a arrancar no reciba otra vez todo el presupuesto de --perdida-max.
    dia = {"fecha": time.strftime("%Y-%m-%d"), "pnl0": 0.0}     # gasto del día (--gasto-dia)
    if a.sesion and os.path.exists(a.sesion):
        prev = json.load(open(a.sesion))
        bot.pnl, bot.volumen = prev["pnl"], prev["volumen"]
        bot.vueltas.update(prev.get("vueltas", {}))
        dia["fecha"], dia["pnl0"] = prev.get("dia", dia["fecha"]), prev.get("pnl_dia0", bot.pnl)
        log.info(f"Sigo la sesión anterior: volumen {bot.volumen:,.0f}{C.SEP}resultado {C.dinero(bot.pnl)}")

    def guardar_sesion():
        if a.sesion:
            tmp = a.sesion + ".tmp"
            json.dump({"pnl": bot.pnl, "volumen": bot.volumen, "vueltas": bot.vueltas,
                       "dia": dia["fecha"], "pnl_dia0": dia["pnl0"]}, open(tmp, "w"))
            os.replace(tmp, a.sesion)
    frenado = False
    t_piso = 0.0

    def equidad():
        try:
            return float((ok(ej.cli.get_account()).get("data") or {}).get("accountEquity") or 0)
        except Exception:
            return 0.0

    def esperar_manana():
        """Presupuesto del día agotado: cierra todo y espera a la medianoche (hora de la Mac) sin operar."""
        ej.cancelar_todo()
        lado = ej.posicion()[0]
        if lado:
            bid, ask = libro.mejores()
            ej.cerrar_mercado()
            if bot.entrada:
                bot.registrar_cierre(bid if lado > 0 else ask, "sl")
        bot.entrada, bot.salida_px, bot.citas, bot.lados = None, None, None, None
        guardar_sesion()
        log.warning(C.evento("⏸ PAUSA", f"gasto del día {dia['pnl0'] - bot.pnl:.2f} ≥ {a.gasto_dia:g} USDT: vuelvo mañana a las 00:00",
                             C.fondo_amarillo))
        while time.strftime("%Y-%m-%d") == dia["fecha"]:
            time.sleep(30)
        dia["fecha"], dia["pnl0"] = time.strftime("%Y-%m-%d"), bot.pnl
        log.info(C.evento("▶ NUEVO DÍA", f"presupuesto {a.gasto_dia:g} USDT", C.fondo_verde))
    try:
        while True:
            try:
                bot.ciclo()
            except BitgetError as e:
                log.error(f"Bitget respondió {e}")
            except (OSError, ValueError, KeyError, IndexError) as e:
                log.error(f"Ciclo falló: {type(e).__name__}: {e}")
            except Exception as e:  # cualquier otra cosa: se registra y el bot sigue
                log.exception(f"Error inesperado: {type(e).__name__}: {e}")
            guardar_sesion()
            bot.resumen(getattr(ej, "cli", None))
            if time.strftime("%Y-%m-%d") != dia["fecha"]:
                dia["fecha"], dia["pnl0"] = time.strftime("%Y-%m-%d"), bot.pnl
            if a.piso and a.live and time.time() - t_piso >= 60:
                t_piso = time.time()
                eq = equidad()
                if 0 < eq < a.piso:
                    log.warning(C.evento("🛑 PISO", f"la cuenta tiene {eq:.2f} USDT, menos que el piso de {a.piso:g}", C.fondo_rojo))
                    frenado = True
                    break
            if a.gasto_dia and dia["pnl0"] - bot.pnl >= a.gasto_dia and bot.pnl > -a.perdida_max:
                esperar_manana()
                continue
            if bot.pnl <= -a.perdida_max:
                log.warning(C.evento("🛑 ALTO", f"pérdida de la sesión {bot.pnl:.2f} USDT", C.fondo_rojo))
                frenado = True
                break
            if bot.volumen >= a.meta_volumen:
                log.info(C.evento("🏁 META", f"{bot.volumen:,.0f} USDT de volumen", C.fondo_verde))
                break
            if a.once:
                break
            time.sleep(a.cada)
    except KeyboardInterrupt:
        log.info("Detenido con Ctrl+C.")
    finally:
        ej.cancelar_todo()
        if ej.posicion()[0]:
            if a.live and not a.dejar_abierta:
                ej.cerrar_mercado()
                log.info("Cerré la posición abierta a mercado.")
            elif a.live:
                log.info("La posición sigue abierta en Bitget.")
    v = bot.vueltas
    log.info(f"{C.negritas('Sesión')}{C.SEP}{sum(v.values())} vueltas (TP {v['tp']} · SL {v['sl']} · tiempo {v['tiempo']})"
             f"{C.SEP}volumen {bot.volumen:,.0f}{C.SEP}resultado {C.dinero(bot.pnl)} (aprox., con comisiones)")
    guardar_sesion()
    if frenado:
        raise SystemExit(3)


def _parar(*_):
    raise KeyboardInterrupt


def main():
    # Ctrl+C (o TERM, que manda torneo/ambos.sh) siempre termina en el cierre ordenado,
    # aunque el proceso haya heredado SIGINT ignorado por correr en segundo plano.
    signal.signal(signal.SIGINT, _parar)
    signal.signal(signal.SIGTERM, _parar)
    load_dotenv(os.path.join(RAIZ, ".env"))
    ap = argparse.ArgumentParser(description="Bot de volumen maker para el torneo de Bitget.")
    ap.add_argument("--symbol", default="ETHUSDT")
    ap.add_argument("--usdt", type=float, default=100, help="tamaño de cada orden en USDT (nocional)")
    ap.add_argument("--apalancamiento", type=int, default=10)
    ap.add_argument("--tp", type=float, default=Params.tp, help="take profit en %% (0.06 = 0.06%%)")
    ap.add_argument("--sl", type=float, default=Params.sl, help="stop loss en %% (0.30 = 0.30%%)")
    ap.add_argument("--tiempo", type=int, default=Params.tiempo, help="segundos antes de salir persiguiendo el precio")
    ap.add_argument("--recotizar", type=float, default=Params.recotizar, help="%% que se aleja el precio antes de mover entradas")
    ap.add_argument("--perdida-max", type=float, default=10, help="USDT de pérdida que detienen la sesión")
    ap.add_argument("--meta-volumen", type=float, default=100_000, help="USDT de volumen para detenerse")
    ap.add_argument("--cada", type=float, default=2, help="segundos entre ciclos")
    ap.add_argument("--cada-linea", type=float, default=10, help="segundos entre líneas de estado si nada cambia")
    ap.add_argument("--live", action="store_true", help="manda órdenes a Bitget")
    ap.add_argument("--real", action="store_true", help="confirma que es tu cuenta real")
    ap.add_argument("--dejar-abierta", action="store_true", help="no cerrar la posición al salir")
    ap.add_argument("--flujo", type=float, default=Params.flujo,
                    help="umbral del filtro de flujo (0 = apagado; 0.92 fue el mejor en BTC)")
    ap.add_argument("--gasto-dia", type=float, default=0,
                    help="USDT que puede perder por día; al llegar cierra y espera a mañana (0 = sin tope diario)")
    ap.add_argument("--piso", type=float, default=0,
                    help="si el saldo de la cuenta baja de estos USDT, cierra todo y se detiene (0 = sin piso)")
    ap.add_argument("--sesion", default="", help="archivo donde se acumulan gasto y volumen entre reinicios")
    ap.add_argument("--cerrar-previa", action="store_true",
                    help="si ya hay posición en el par (de una vuelta anterior del bot), cerrarla en vez de negarse")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--backtest", action="store_true")
    ap.add_argument("--dias", type=float, default=7)
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format=C.gris("%(asctime)s") + C.SEP + "%(message)s", datefmt="%H:%M:%S")
    p = Params(tp=a.tp, sl=a.sl, tiempo=a.tiempo, recotizar=a.recotizar, flujo=a.flujo)
    if a.backtest:
        correr_backtest(a, p)
    else:
        correr_vivo(a, p)


if __name__ == "__main__":
    main()
