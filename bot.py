#!/usr/bin/env python3
"""
El bot del taller: corre cualquier estrategia de estrategias/ en Bitget.

    python bot.py                              # PAPEL: precios reales, órdenes simuladas, sin llaves
    python bot.py --live --real --usdt 10      # REAL: órdenes en tu cuenta de Bitget, con poco dinero (BITGET_DEMO=0)
    python bot.py --live                       # DEMO: órdenes en el entorno demo de Bitget (BITGET_DEMO=1)
    python bot.py --estrategia rsi             # otra estrategia (ver estrategias/)
    python bot.py --rapida 3 --lenta 8         # cambia un parámetro de la estrategia
    python bot.py --once                       # un solo ciclo y termina
    python bot.py --horario 09:00-16:00 --dias lun-vie   # solo opera en ese horario (hora CDMX)

Para varios bots a la vez: una terminal por bot (un mercado distinto cada uno),
o todos juntos con  python flota.py flota.toml

La estrategia decide (+1 largo, -1 corto, 0 fuera) y el bot ejecuta. Solo decide
con velas cerradas, así que nunca cambia de opinión a media vela.

Frenos: tamaño fijo por operación, stop por operación y pérdida máxima de la
sesión. Ctrl+C lo detiene; con --live y --cerrar-al-salir también cierra la posición.
"""
import argparse
import logging
import os
import signal
import sys
import tempfile
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dotenv import load_dotenv

import estrategias
from backtest import parametros
from shared.bitget_client import unwrap
from shared.config import client_from_env, is_demo, missing_credentials
from shared.orders import BitgetError, load_specs, ok, qty_for
from shared import consola as C
from shared.horario import Horario

log = logging.getLogger("bot")
SEG = {"1m": 60, "3m": 180, "5m": 300, "15m": 900, "30m": 1800, "1H": 3600, "4H": 14400}
LADO = {1: "LARGO", -1: "CORTO", 0: "FUERA"}
SALIDA_ALTO, SALIDA_MERCADO_OCUPADO = 3, 4   # códigos de salida: flota.py no reinicia estos bots


CODIGOS_SIN_MARGEN = {"40762", "43012", "40754", "45110", "40808"}
PALABRAS_SIN_MARGEN = ("insufficient", "balance", "not enough", "exceeds the balance", "margin")
ESPERA_SIN_MARGEN = 300   # segundos antes de volver a intentar abrir


def sin_margen(e):
    """¿Bitget rechazó la orden porque no alcanza el saldo o el margen?"""
    return e.code in CODIGOS_SIN_MARGEN or any(p in str(e.msg).lower() for p in PALABRAS_SIN_MARGEN)


class Alto(Exception):
    """El freno de pérdida de la sesión se activó: el bot se detiene y no debe reiniciarse."""


class Bot:
    def __init__(self, a, est, p):
        self.a, self.est, self.p = a, est, p
        self.n_velas = min(est.velas_necesarias(p) + 2, 1000)
        self.pub = client_from_env(public_only=True)
        self.cli = client_from_env() if a.live else None
        self.specs = load_specs(self.cli or self.pub)
        if a.symbol not in self.specs:
            print(f"{a.symbol} no existe en este entorno. Prueba BTCUSDT o ETHUSDT.", file=sys.stderr)
            sys.exit(2)
        self.hedge = False
        self.pos = 0          # +1 largo, -1 corto, 0 sin posición
        self.entrada = None
        self.pnl = 0.0        # P&L realizado de la sesión (papel)
        self.qty = None
        self.operaciones = 0  # posiciones abiertas en la sesión
        self.nocional = a.usdt  # tamaño real de la posición abierta (puede subir al mínimo del contrato)
        self.horario = Horario(a.horario, a.dias, a.zona)
        self.en_horario = None
        self.candado = None

    # ─── un bot por mercado (solo --live) ───────────────────────────────────
    def apartar_mercado(self):
        """Dos bots en vivo sobre el mismo par se pisan: comparten la posición en Bitget."""
        ruta = os.path.join(tempfile.gettempdir(), f"bitget-bot-{self.a.symbol}.lock")
        try:
            otro = int(open(ruta).read().split()[0])
            if otro != os.getpid():
                os.kill(otro, 0)
                log.error(f"Ya hay otro bot en vivo en {self.a.symbol} (proceso {otro}). "
                          "Usa otro --symbol: en Bitget la posición de un par es una sola.")
                sys.exit(SALIDA_MERCADO_OCUPADO)
        except (FileNotFoundError, ValueError, IndexError, ProcessLookupError):
            pass
        except PermissionError:
            log.error(f"Ya hay otro bot en vivo en {self.a.symbol}.")
            sys.exit(SALIDA_MERCADO_OCUPADO)
        with open(ruta, "w") as f:
            f.write(f"{os.getpid()} {self.a.estrategia}")
        self.candado = ruta

    def soltar_mercado(self):
        if self.candado and os.path.exists(self.candado):
            os.remove(self.candado)

    # ─── datos ──────────────────────────────────────────────────────────────
    def velas(self):
        velas = estrategias.velas_de_bitget(
            unwrap(ok(self.pub.get_kline(self.a.symbol, self.a.tf, limit=self.n_velas))))
        if velas[-1]["ts"] + SEG[self.a.tf] * 1000 > time.time() * 1000:
            velas = velas[:-1]     # la última vela sigue abierta: no se usa
        return velas

    def precio(self):
        return float(unwrap(ok(self.pub.get_tickers(self.a.symbol)))[0]["lastPrice"])

    # ─── cuenta (solo --live) ───────────────────────────────────────────────
    def preparar_cuenta(self):
        # Leer ajustes y saldo pide el permiso de lectura de cuenta; sin él, el bot igual opera.
        self.hedge = None          # None = no se sabe; se descubre en la primera orden
        try:
            st = ok(self.cli.get_settings()).get("data") or {}
            self.hedge = st.get("holdMode") == "hedge_mode"
        except BitgetError as e:
            log.warning(f"No pude leer los ajustes de la cuenta ({e}). Sigo; activa 'Lectura' en tu key para verlos.")
        r = self.cli.set_leverage(self.a.symbol, self.a.apalancamiento)
        if r.get("code") != "00000":
            log.warning(f"No pude fijar apalancamiento ({r.get('msg')}); sigo con el actual.")
        try:
            eq = float((ok(self.cli.get_account()).get("data") or {}).get("accountEquity") or 0)
            saldo = C.cian(f"{eq:,.2f} USDT")
        except BitgetError:
            saldo = C.gris("no visible (la key no tiene permiso de lectura de cuenta)")
        modo = "?" if self.hedge is None else "cobertura" if self.hedge else "una dirección"
        log.info(f"{C.negritas('Cuenta ' + ('DEMO' if is_demo() else 'REAL'))}{C.SEP}"
                 f"saldo {saldo}{C.SEP}modo {modo}{C.SEP}apalancamiento {self.a.apalancamiento}x")
        p = self.posicion_real()
        if p:
            self.pos, self.entrada = p
            log.info(f"Ya tenías una posición {'larga' if self.pos > 0 else 'corta'}; el bot la administra.")

    def mandar_orden(self, lado, qty):
        """Orden a mercado. Si no se pudo leer el modo de la cuenta, prueba una dirección y luego cobertura."""
        lado_txt, pos_side = ("BUY", "long") if lado > 0 else ("SELL", "short")
        if self.hedge:
            return ok(self.cli.place_order(self.a.symbol, lado_txt, "MARKET", qty, pos_side=pos_side))
        try:
            r = ok(self.cli.place_order(self.a.symbol, lado_txt, "MARKET", qty))
            self.hedge = False
            return r
        except BitgetError as e:
            if self.hedge is False or sin_margen(e):
                raise
            r = ok(self.cli.place_order(self.a.symbol, lado_txt, "MARKET", qty, pos_side=pos_side))
            self.hedge = True
            log.info(C.gris("   la cuenta está en modo cobertura: uso posSide"))
            return r

    def posicion_real(self):
        for p in unwrap(ok(self.cli.get_positions(self.a.symbol))):
            if float(p.get("total") or 0) > 0:
                return (1 if p.get("posSide") == "long" else -1), float(p.get("avgPrice") or 0)
        return None

    # ─── órdenes ────────────────────────────────────────────────────────────
    def cerrar(self, px, motivo):
        if not self.pos:
            return
        ganancia = (px / self.entrada - 1) * self.pos * self.nocional
        costo = self.nocional * 0.0006 * 2
        self.pnl += ganancia - costo
        if self.a.live:
            ok(self.cli.close_positions(self.a.symbol))
            log.info(C.evento("✖ CIERRO", f"{'LARGO' if self.pos > 0 else 'CORTO'} {self.a.symbol} a {C.px(px)} · {motivo}",
                              C.fondo_amarillo) + f"  ~{C.dinero(ganancia - costo)}")
        else:
            log.info(C.evento("✖ CIERRO", f"{'LARGO' if self.pos > 0 else 'CORTO'} {self.a.symbol} a {C.px(px)} · {motivo}",
                              C.fondo_amarillo) + f"  {C.dinero(ganancia - costo)} {C.gris('con comisiones · papel')}")
        self.pos, self.entrada = 0, None

    def abrir(self, lado, px):
        qty = qty_for(self.a.usdt, px, self.specs[self.a.symbol], at_least_min=True)
        self.nocional = float(qty) * px
        nombre = "LARGO" if lado > 0 else "CORTO"
        if self.a.live:
            try:
                r = self.mandar_orden(lado, qty)
            except BitgetError as e:
                if not sin_margen(e):
                    raise
                self.espera_margen = time.time() + ESPERA_SIN_MARGEN
                log.warning(C.evento("✖ SIN MARGEN", f"Bitget rechazó {qty} {self.a.symbol} (~{self.nocional:,.2f} USDT): "
                                     f"no te alcanza el margen libre ({e.code})", C.fondo_rojo))
                log.warning(C.gris(f"   ↳ libera margen (cierra otra posición), baja --usdt o sube --apalancamiento. "
                                   f"Reintento en {ESPERA_SIN_MARGEN // 60} min."))
                return
            log.info(C.evento(f"✔ ABRO {nombre}", f"{qty} {self.a.symbol} a mercado · orden {r['data'].get('orderId')}",
                              C.fondo_verde if lado > 0 else C.fondo_rojo))
            log.info(C.gris("   ↳ compruébalo en Bitget: Futuros → USDT-M → pestaña Posiciones"))
            time.sleep(1)
            real = self.posicion_real()
            self.entrada = real[1] if real else px
        else:
            log.info(C.evento(f"✔ ABRO {nombre}", f"{qty} {self.a.symbol} a {C.px(px)}",
                              C.fondo_verde if lado > 0 else C.fondo_rojo) + "  " + C.gris("papel: orden simulada"))
            self.entrada = px
        self.pos = lado
        self.operaciones += 1

    # ─── ciclo ──────────────────────────────────────────────────────────────
    def revisar_horario(self, px=None):
        """True si puede operar ahora. Al salir del horario cierra la posición."""
        abierto = self.horario.abierto()
        if abierto != self.en_horario and not self.horario.siempre:
            if abierto:
                log.info(C.evento("▶ HORARIO", f"dentro de horario ({self.horario}): opero", C.fondo_cian))
            else:
                log.info(C.evento("⏸ HORARIO", f"fuera de horario ({self.horario}): no abro nada", C.fondo_amarillo))
        self.en_horario = abierto
        if not abierto and self.pos:
            self.cerrar(px or self.precio(), "fin del horario")
        return abierto

    def ciclo(self):
        if not self.revisar_horario():
            return
        velas = self.velas()
        lado = int(self.est.senal(velas, self.p, self.pos))
        if lado not in (1, -1, 0):
            raise ValueError(f"senal() devolvió {lado}; debe ser 1, -1 o 0")
        px = self.precio()
        flotante = (px / self.entrada - 1) * self.pos * self.nocional if self.pos else 0.0
        estado = {1: "en largo", -1: "en corto", 0: "sin posición"}[self.pos]
        extra = f"{C.SEP}{self.est.info(velas, self.p)}" if hasattr(self.est, "info") else ""
        log.info(f"{C.negritas(self.a.symbol)} {C.cian(C.px(px))}{extra}{C.SEP}"
                 f"señal {C.senal(lado)}{C.SEP}{estado} {C.dinero(flotante)}")

        if self.pos and flotante < -self.nocional * self.a.stop:
            self.cerrar(px, f"stop {self.a.stop:.0%}")
            self.bloqueado = lado      # no reabrir hasta que la señal cambie
        if self.pnl < -self.a.usdt * self.a.perdida_max:
            raise Alto(C.evento("🛑 ALTO", f"pérdida de la sesión {self.pnl:.3f} USDT: me detengo.", C.fondo_rojo))
        if getattr(self, "bloqueado", None) == lado:
            return
        self.bloqueado = None
        if lado != self.pos:
            self.cerrar(px, "cambio de señal")
            if lado and time.time() >= getattr(self, "espera_margen", 0):
                self.abrir(lado, px)

    def correr(self):
        modo = C.amarillo("DEMO · órdenes en el entorno de prueba") if self.a.live and is_demo() else \
               C.fondo_rojo(" ⚠  REAL · DINERO DE VERDAD ") if self.a.live else \
               C.verde("PAPEL · precios reales, órdenes simuladas")
        params = ", ".join(f"{k}={v}" for k, v in self.p.items())
        if os.getenv("FLOTA"):      # dentro de flota.py: una sola línea por bot
            print(f"{C.negritas(self.a.estrategia)} ({params}){C.SEP}{self.a.symbol} {self.a.tf}{C.SEP}"
                  f"{self.a.usdt:g} USDT {self.a.apalancamiento}x{C.SEP}horario {self.horario}{C.SEP}{modo}", flush=True)
        else:
            titulo = "BOT DE TRADING · CriptoUNAM × Bitget" + (f" · {self.a.nombre}" if self.a.nombre else "")
            print(C.encabezado(titulo, [
                ("Estrategia", f"{C.negritas(self.a.estrategia)} ({params})"),
                ("Mercado", f"{self.a.symbol} · velas de {self.a.tf} · revisa cada {self.a.cada} s"),
                ("Modo", modo),
                ("Tamaño", f"{self.a.usdt:g} USDT por operación · apalancamiento {self.a.apalancamiento}x"),
                ("Frenos", f"stop {self.a.stop:.0%} por operación · pérdida máx. {self.a.perdida_max:.0%} de la sesión"),
                ("Horario", str(self.horario)),
                ("Leyenda", f"{C.senal(1)}  {C.senal(-1)}  {C.senal(0)}   ·   Ctrl+C lo detiene"),
            ]), flush=True)
        if self.a.live:
            self.apartar_mercado()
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
    ap = argparse.ArgumentParser(
        description="Bot del taller para Bitget. Los parámetros de la estrategia van al final, p. ej. --rapida 3",
        epilog="Estrategias: " + ", ".join(estrategias.disponibles()))
    ap.add_argument("--estrategia", default="cruce_ema", help="archivo de estrategias/ sin .py")
    ap.add_argument("--live", action="store_true", help="mandar órdenes (en demo si BITGET_DEMO=1)")
    ap.add_argument("--symbol", default="BTCUSDT")
    ap.add_argument("--tf", default="1m", choices=list(SEG), help="temporalidad de las velas")
    ap.add_argument("--usdt", type=float, default=50, help="tamaño de cada operación en USDT")
    ap.add_argument("--apalancamiento", type=int, default=2)
    ap.add_argument("--stop", type=float, default=0.02, help="pérdida por operación que la cierra (0.02 = 2%%)")
    ap.add_argument("--perdida-max", type=float, default=0.10, help="pérdida de la sesión que detiene el bot")
    ap.add_argument("--cada", type=int, default=20, help="segundos entre revisiones")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--nombre", default="", help="etiqueta del bot, útil con varios a la vez")
    ap.add_argument("--horario", default=None, metavar="HH:MM-HH:MM",
                    help="solo opera en esas horas, p. ej. 09:00-16:00 (cruza medianoche: 22:00-02:00)")
    ap.add_argument("--dias", default="todos", help="lun-vie, sab-dom, lun,mie,vie o todos")
    ap.add_argument("--zona", default=os.getenv("BOT_ZONA", "America/Mexico_City"),
                    help="zona horaria del horario")
    ap.add_argument("--cerrar-al-salir", action="store_true", help="con --live, cierra la posición al salir")
    ap.add_argument("--real", "--yo-se-que-es-real", dest="real", action="store_true",
                    help="confirma que con BITGET_DEMO=0 y --live operas dinero real")
    a, extra = ap.parse_known_args()
    est = estrategias.cargar(a.estrategia)
    p = parametros(est, extra, ap)

    # Dentro de flota.py cada línea ya lleva el nombre del bot.
    etiqueta = C.negritas(f"[{a.nombre}]") + " " if a.nombre and not os.getenv("FLOTA") else ""
    logging.basicConfig(level=logging.INFO, format=C.gris("%(asctime)s") + C.SEP + etiqueta + "%(message)s",
                        datefmt="%H:%M:%S")
    try:
        zona = Horario(a.horario, a.dias, a.zona).zona
        # La hora de los logs en la zona del horario, aunque el servidor esté en UTC.
        logging.Formatter.converter = staticmethod(lambda t: datetime.fromtimestamp(t, zona).timetuple())
    except (ValueError, KeyError) as e:
        ap.error(f"--horario/--dias/--zona no válidos ({e}). Ejemplo: --horario 09:00-16:00 --dias lun-vie")
    load_dotenv()
    if "rapida" in p and p["lenta"] <= p["rapida"]:
        ap.error("--lenta debe ser mayor que --rapida")
    if a.live:
        faltan = missing_credentials()
        if faltan:
            ap.error(f"--live necesita tus llaves en .env (falta {', '.join(faltan)}). "
                     "Sin --live corre en papel.")
        if not is_demo() and not a.real:
            ap.error("BITGET_DEMO=0: esto opera DINERO REAL. Si es lo que quieres, agrega --real "
                     "y usa un monto pequeño, por ejemplo: python bot.py --live --real --usdt 10")

    # En un servidor (Docker, Railway, systemd) "detener" manda SIGTERM: lo tratamos igual que Ctrl+C.
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt))
    bot = Bot(a, est, p)
    codigo = 0
    try:
        bot.correr()
    except Alto as e:
        log.error(str(e))
        codigo = SALIDA_ALTO
    except KeyboardInterrupt:
        for sig in (signal.SIGINT, signal.SIGTERM):   # que un segundo Ctrl+C no corte el cierre
            signal.signal(sig, signal.SIG_IGN)
        log.info("Detenido.")
        if a.live and a.cerrar_al_salir and bot.pos:
            bot.cerrar(bot.precio(), "salida")
        elif a.live and bot.pos:
            log.info("La posición sigue abierta en Bitget. Ciérrala en la app o corre con --cerrar-al-salir.")
    finally:
        bot.soltar_mercado()
        log.info(f"{C.negritas('Resultado de la sesión' + ('' if a.live else ' en papel'))}{C.SEP}"
                 f"{bot.operaciones} {'operación' if bot.operaciones == 1 else 'operaciones'}{C.SEP}"
                 f"{C.dinero(bot.pnl)} realizados{' (aprox.)' if a.live else ''}")
    sys.exit(codigo)

if __name__ == "__main__":
    main()
