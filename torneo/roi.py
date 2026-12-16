#!/usr/bin/env python3
"""
BOT 2 · ROI — para el torneo Copa LATAM de Bitget (equipo CriptoUNAM).

Objetivo: que el ROI del torneo termine en positivo. Opera poco y solo a favor
de la tendencia, con un stop y una toma de ganancia definidos ANTES de entrar.

Regla de entrada (velas de --tf, por defecto 4H, solo velas cerradas):
    EMA --rapida (20) cruza arriba de EMA --lenta (50)  → LARGO
    EMA rapida cruza abajo de la EMA lenta             → CORTO
Es la familia de `tendencia` del repo (seguir la tendencia lenta), con stops en ATR.

Salidas, todas medidas en ATR(14) de la vela de entrada (el ATR es el rango
promedio de una vela: se adapta a lo que se mueve cada moneda):
    SL        entrada ∓ --sl ATR                 (fijo, se pone en Bitget al entrar)
    TP        entrada ± --tp ATR                 (0 = sin TP, deja correr la tendencia)
    TRAILING  el stop sube detrás del mejor cierre a --trailing ATR (0 = apagado)
    CRUCE     si las EMAs se cruzan al revés, cierra y voltea

Tamaño: arriesga --riesgo % del capital por operación.
    tamaño = capital × riesgo ÷ distancia al SL
    Si el SL está a 3 % y arriesgas 2 %, la posición es 0.67 × capital (sin apalancamiento real alto).

Por qué estos valores (backtest 900 días de 4H, comisión 0.06 % por lado, riesgo 2 %):
    Se probaron 144 combinaciones (EMA 12/100 y 20/50, SL 1.5-4 ATR, TP 0/4/8 ATR,
    trailing 0/3/5 ATR, 4H y 1H). EMA 20/50 + SL 3 + sin TP + trailing 5 fue de las pocas
    que ganó en la primera Y la segunda mitad en BTC (+9 % / +12 %), ETH (+27 % / +4 %) y
    SOL (+38 % / +25 %). Caída máxima 15-20 %. Gana 1 de cada 3 operaciones, pero la
    ganadora promedio es 2-3 veces la perdedora. Un TP fijo empeoró en todas las pruebas:
    corta las tendencias que pagan las pérdidas.
    OJO: en ventanas de 27 días (lo que dura el torneo) terminó en positivo ~52 % de las veces.
    Haber elegido entre 144 combinaciones también infla el resultado. No hay garantía.

Uso:
    python torneo/roi.py --backtest                       # BTC, ETH y SOL con los CSV de data/
    python torneo/roi.py                                  # PAPEL
    python torneo/roi.py --live --real --capital 200      # REAL
"""
import argparse
import logging
import os
import sys
import time
from dataclasses import dataclass, asdict

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

from dotenv import load_dotenv

import estrategias
from estrategias.indicadores import ema, atr
from shared import consola as C
from shared.bitget_client import BitgetClient, unwrap
from shared.config import client_from_env, is_demo, missing_credentials
from shared.orders import BitgetError, load_specs, ok, qty_for

log = logging.getLogger("roi")
TAKER = 0.0006
SEG = {"15m": 900, "30m": 1800, "1H": 3600, "4H": 14400}


@dataclass
class Params:
    rapida: int = 20
    lenta: int = 50
    sl: float = 3.0         # ATR
    tp: float = 0.0         # ATR; 0 = sin TP
    trailing: float = 5.0   # ATR; 0 = sin trailing
    riesgo: float = 2.0     # % del capital que se pierde si toca el SL


def indicadores(velas, p):
    c = [v["close"] for v in velas]
    return ema(c, p.rapida), ema(c, p.lenta), atr(velas, 14)


def niveles(lado, entrada, a, p):
    sl = entrada - lado * p.sl * a
    tp = entrada + lado * p.tp * a if p.tp else None
    return sl, tp


# ─── backtest ────────────────────────────────────────────────────────────────
def simular(velas, p: Params, desde=None, hasta=None):
    """
    Vela por vela. Entra en la apertura de la vela siguiente al cruce.
    Si en una vela se tocan el SL y el TP, cuenta el SL (pesimista).
    Devuelve la curva de capital (empieza en 1.0) y la lista de operaciones.
    """
    f, s, a = indicadores(velas, p)
    i0 = max(p.lenta * 3, desde or 0)
    i1 = hasta or len(velas)
    cap, curva, ops = 1.0, [], []
    pos = None   # dict(lado, entrada, sl, tp, mejor, tam, i)
    for i in range(i0, i1):
        v = velas[i]
        # 1. administrar la posición con el rango de esta vela
        if pos:
            lado = pos["lado"]
            salida = None
            if (v["low"] if lado > 0 else v["high"]) * lado <= pos["sl"] * lado:
                salida = (min(v["open"], pos["sl"]) if lado > 0 else max(v["open"], pos["sl"]), "sl")
            elif pos["tp"] and (v["high"] if lado > 0 else v["low"]) * lado >= pos["tp"] * lado:
                salida = (pos["tp"], "tp")
            if salida:
                px, motivo = salida
                r = (px / pos["entrada"] - 1) * lado
                cap *= 1 + pos["tam"] * (r - 2 * TAKER)
                ops.append(dict(motivo=motivo, r=r, i=i, lado=lado))
                pos = None
            elif p.trailing:
                pos["mejor"] = max(pos["mejor"], v["close"]) if lado > 0 else min(pos["mejor"], v["close"])
                nuevo = pos["mejor"] - lado * p.trailing * a[i]
                if (nuevo - pos["sl"]) * lado > 0:
                    pos["sl"] = nuevo
        # 2. señal al cierre de esta vela
        lado_ema = 1 if f[i] > s[i] else -1
        cruce = (f[i - 1] > s[i - 1]) != (f[i] > s[i])
        if pos and lado_ema != pos["lado"]:
            px = v["close"]
            r = (px / pos["entrada"] - 1) * pos["lado"]
            cap *= 1 + pos["tam"] * (r - 2 * TAKER)
            ops.append(dict(motivo="cruce", r=r, i=i, lado=pos["lado"]))
            pos = None
        if not pos and cruce and i + 1 < i1:
            entrada = velas[i + 1]["open"]
            sl, tp = niveles(lado_ema, entrada, a[i], p)
            dist = abs(entrada - sl) / entrada
            tam = min(p.riesgo / 100 / dist, 5.0)      # nunca más de 5x el capital
            pos = dict(lado=lado_ema, entrada=entrada, sl=sl, tp=tp, mejor=entrada, tam=tam, i=i)
        curva.append(cap)
    return curva, ops


def resumen(curva, ops):
    if not curva:
        return dict(ret=0, dd=0, n=0, gan=0)
    pico, dd = curva[0], 0
    for x in curva:
        pico = max(pico, x)
        dd = max(dd, 1 - x / pico)
    return dict(ret=curva[-1] / 1.0 - 1, dd=dd, n=len(ops), gan=sum(o["r"] > 2 * TAKER for o in ops) / max(1, len(ops)))


def ventanas(curva, n_velas):
    """De todas las ventanas de n velas (p. ej. 27 días), ¿qué % terminó en positivo?"""
    if len(curva) <= n_velas:
        return None, None
    rets = [curva[i + n_velas] / curva[i] - 1 for i in range(0, len(curva) - n_velas, max(1, n_velas // 9))]
    return sum(r > 0 for r in rets) / len(rets), sorted(rets)[len(rets) // 2]


def correr_backtest(a, p):
    from backtest import leer_csv
    print(C.encabezado(f"BACKTEST · BOT DE ROI · velas de {a.tf}", [
        ("Entrada", f"cruce EMA {p.rapida}/{p.lenta}"),
        ("SL", f"{p.sl} ATR · TP {p.tp or 'sin TP'}{' ATR' if p.tp else ''} · trailing {p.trailing or 'apagado'}{' ATR' if p.trailing else ''}"),
        ("Riesgo", f"{p.riesgo}% del capital por operación · comisión {TAKER:.2%} por lado"),
        ("Ventana", f"{a.ventana} días = lo que dura el torneo"),
    ]), flush=True)
    por_dia = 86400 // SEG[a.tf]
    for sym in a.symbols.split(","):
        ruta = os.path.join(RAIZ, "data", "bitget", f"{sym}_{a.tf}.csv")
        if not os.path.exists(ruta):
            print(f"  {sym}: falta {ruta}. Bájalo con herramientas/descargar_datos.py")
            continue
        velas = leer_csv(ruta)
        corte = int(len(velas) * 2 / 3)
        ent = resumen(*simular(velas, p, hasta=corte))
        pru = resumen(*simular(velas, p, desde=corte))
        curva, ops = simular(velas, p)
        pos, med = ventanas(curva, a.ventana * por_dia)
        motivos = {m: sum(o["motivo"] == m for o in ops) for m in ("sl", "tp", "cruce")}
        print(f"  {C.negritas(sym.ljust(8))} entren. {C.dinero(ent['ret'] * 100, '%')} (caída {ent['dd']:.0%})"
              f"{C.SEP}prueba {C.dinero(pru['ret'] * 100, '%')} (caída {pru['dd']:.0%})"
              f"{C.SEP}{len(ops)} ops · stop/trailing {motivos['sl']} · TP {motivos['tp']} · cruce {motivos['cruce']}"
              f"{C.SEP}ventanas de {a.ventana}d en positivo: {pos:.0%} (mediana {med:+.1%})" if pos is not None else "")
    print()


# ─── papel y real ────────────────────────────────────────────────────────────
class BotROI:
    def __init__(self, a, p):
        self.a, self.p = a, p
        self.pub = client_from_env(public_only=True) if a.live else BitgetClient()
        self.cli = client_from_env() if a.live else None
        self.spec = load_specs(self.pub)[a.symbol]
        self.pos = None       # dict(lado, entrada, sl, tp, mejor, qty)
        self.pnl = 0.0
        self.ultima_vela = None

    def velas(self):
        n = min(self.p.lenta * 3 + 5, 1000)
        v = estrategias.velas_de_bitget(unwrap(ok(self.pub.get_kline(self.a.symbol, self.a.tf, limit=n))))
        if v[-1]["ts"] + SEG[self.a.tf] * 1000 > time.time() * 1000:
            v = v[:-1]
        return v

    def precio(self):
        return float(unwrap(ok(self.pub.get_tickers(self.a.symbol)))[0]["lastPrice"])

    def capital(self):
        if self.a.live:
            try:
                return float((ok(self.cli.get_account()).get("data") or {}).get("accountEquity") or self.a.capital)
            except BitgetError:
                pass
        return self.a.capital + self.pnl

    def abrir(self, lado, px, a_val):
        sl, tp = niveles(lado, px, a_val, self.p)
        dist = abs(px - sl) / px
        nocional = min(self.capital() * self.p.riesgo / 100 / dist, self.capital() * self.a.apalancamiento * 0.9)
        qty = qty_for(nocional, px, self.spec, at_least_min=True)
        if self.a.live:
            r = ok(self.cli.place_order(self.a.symbol, "BUY" if lado > 0 else "SELL", "MARKET", qty))
            log.info(C.gris(f"   orden {r['data'].get('orderId')}"))
        self.pos = dict(lado=lado, entrada=px, sl=sl, tp=tp, mejor=px, qty=float(qty))
        log.info(C.evento(f"✔ ABRO {'LARGO' if lado > 0 else 'CORTO'}", f"{qty} {self.a.symbol} a {C.px(px)} (~{float(qty) * px:,.0f} USDT)",
                          C.fondo_verde if lado > 0 else C.fondo_rojo))
        log.info(C.gris(f"   SL {C.px(sl)} ({-dist:.2%}) · TP {C.px(tp) if tp else 'sin TP'} · "
                        f"si toca el SL pierdes ~{self.capital() * self.p.riesgo / 100:,.2f} USDT ({self.p.riesgo}% del capital)"))

    def cerrar(self, px, motivo):
        p = self.pos
        r = (px / p["entrada"] - 1) * p["lado"]
        nocional = p["qty"] * p["entrada"]
        g = r * nocional - 2 * TAKER * nocional
        self.pnl += g
        if self.a.live:
            ok(self.cli.close_positions(self.a.symbol))
        estilo = C.fondo_verde if g > 0 else C.fondo_rojo
        log.info(C.evento(f"✖ CIERRO · {motivo.upper()}", f"a {C.px(px)} ({r:+.2%})", estilo) + f"  {C.dinero(g)}")
        self.pos = None

    def ciclo(self):
        velas = self.velas()
        f, s, a = indicadores(velas, self.p)
        px = self.precio()
        lado_ema = 1 if f[-1] > s[-1] else -1
        nueva_vela = velas[-1]["ts"] != self.ultima_vela
        cruce = (f[-2] > s[-2]) != (f[-1] > s[-1])

        if self.pos:
            l = self.pos["lado"]
            if (px - self.pos["sl"]) * l <= 0:
                self.cerrar(px, "stop loss")
            elif self.pos["tp"] and (px - self.pos["tp"]) * l >= 0:
                self.cerrar(px, "take profit")
            elif nueva_vela and lado_ema != l:
                self.cerrar(px, "cruce contrario")
            elif nueva_vela and self.p.trailing:
                c = velas[-1]["close"]
                self.pos["mejor"] = max(self.pos["mejor"], c) if l > 0 else min(self.pos["mejor"], c)
                nuevo = self.pos["mejor"] - l * self.p.trailing * a[-1]
                if (nuevo - self.pos["sl"]) * l > 0:
                    log.info(C.gris(f"   trailing: SL sube de {C.px(self.pos['sl'])} a {C.px(nuevo)}"))
                    self.pos["sl"] = nuevo
        entrar_ya = self.a.entrar_ya and self.ultima_vela is None and self.pnl == 0
        if not self.pos and ((nueva_vela and cruce and self.ultima_vela is not None) or entrar_ya):
            self.abrir(lado_ema, px, a[-1])
        self.ultima_vela = velas[-1]["ts"]

        estado = "sin posición"
        if self.pos:
            l = self.pos["lado"]
            flot = (px / self.pos["entrada"] - 1) * l * self.pos["qty"] * self.pos["entrada"]
            estado = (f"{'largo' if l > 0 else 'corto'} desde {C.px(self.pos['entrada'])} {C.dinero(flot)}"
                      f" · SL {C.px(self.pos['sl'])}" + (f" · TP {C.px(self.pos['tp'])}" if self.pos["tp"] else ""))
        log.info(f"{C.negritas(self.a.symbol)} {C.cian(C.px(px))}{C.SEP}EMA{self.p.rapida} {C.px(f[-1])} · "
                 f"EMA{self.p.lenta} {C.px(s[-1])} ({'alcista' if lado_ema > 0 else 'bajista'}){C.SEP}"
                 f"ATR {C.px(a[-1])}{C.SEP}{estado}{C.SEP}sesión {C.dinero(self.pnl)}")


def correr_vivo(a, p):
    if a.live:
        falta = missing_credentials()
        if falta:
            raise SystemExit(f"Faltan llaves en .env: {', '.join(falta)}")
        if not is_demo() and not a.real:
            raise SystemExit("BITGET_DEMO=0 es tu cuenta REAL. Agrega --real si de verdad quieres operar.")
    bot = BotROI(a, p)
    if a.live:
        st = ok(bot.cli.get_settings()).get("data") or {}
        if st.get("holdMode") == "hedge_mode":
            raise SystemExit("Tu cuenta está en modo cobertura. Cambia a 'una dirección' en Bitget.")
        bot.cli.set_leverage(a.symbol, a.apalancamiento)
        for x in unwrap(ok(bot.cli.get_positions(a.symbol))):
            q = float(x.get("total") or 0)
            if q > 0:
                lado = 1 if x.get("posSide") == "long" else -1
                entrada = float(x.get("avgPrice") or 0)
                _, _, at = indicadores(bot.velas(), p)
                sl, tp = niveles(lado, entrada, at[-1], p)
                bot.pos = dict(lado=lado, entrada=entrada, sl=sl, tp=tp, mejor=entrada, qty=q)
                log.info(f"Ya tenías una posición {'larga' if lado > 0 else 'corta'} en {a.symbol}: la administro "
                         f"con SL {C.px(sl)} (calculado con el ATR de hoy).")
    modo = (C.amarillo("DEMO") if is_demo() else C.fondo_rojo(" ⚠  REAL · DINERO DE VERDAD ")) if a.live \
        else C.verde("PAPEL · precios reales, órdenes simuladas")
    print(C.encabezado(f"BOT DE ROI · {a.symbol} {a.tf} · Torneo Bitget × CriptoUNAM", [
        ("Modo", modo),
        ("Entrada", f"cruce EMA {p.rapida}/{p.lenta} en velas cerradas de {a.tf}"),
        ("SL", f"{p.sl} ATR desde la entrada"),
        ("TP", f"{p.tp} ATR desde la entrada" if p.tp else "sin TP: sale por trailing o cruce contrario"),
        ("Trailing", f"{p.trailing} ATR detrás del mejor cierre" if p.trailing else "apagado"),
        ("Riesgo", f"{p.riesgo}% del capital por operación · capital {bot.capital():,.2f} USDT"),
    ]), flush=True)
    try:
        while True:
            try:
                bot.ciclo()
            except BitgetError as e:
                log.error(f"Bitget respondió {e}")
            except (OSError, ValueError, KeyError, IndexError) as e:
                log.error(f"Ciclo falló: {type(e).__name__}: {e}")
            if a.once:
                break
            time.sleep(a.cada)
    except KeyboardInterrupt:
        log.info("Detenido con Ctrl+C.")
        if bot.pos and a.live and a.cerrar_al_salir:
            bot.cerrar(bot.precio(), "salida manual")
        elif bot.pos and a.live:
            log.info("La posición sigue abierta en Bitget. El SL de este bot ya no la cuida: ponlo en la app.")
    log.info(f"{C.negritas('Sesión')}{C.SEP}resultado {C.dinero(bot.pnl)} (aprox., con comisiones)")


def main():
    load_dotenv(os.path.join(RAIZ, ".env"))
    d = Params()
    ap = argparse.ArgumentParser(description="Bot de ROI (tendencia con SL/TP en ATR) para el torneo de Bitget.")
    ap.add_argument("--symbol", default="BTCUSDT")
    ap.add_argument("--symbols", default="BTCUSDT,ETHUSDT,SOLUSDT", help="para --backtest")
    ap.add_argument("--tf", default="4H")
    for k, v in asdict(d).items():
        ap.add_argument(f"--{k}", type=type(v), default=v)
    ap.add_argument("--capital", type=float, default=200, help="capital de referencia en papel")
    ap.add_argument("--apalancamiento", type=int, default=5)
    ap.add_argument("--cada", type=float, default=30)
    ap.add_argument("--ventana", type=int, default=27, help="días del torneo para el backtest")
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--real", action="store_true")
    ap.add_argument("--cerrar-al-salir", action="store_true")
    ap.add_argument("--entrar-ya", action="store_true", help="al arrancar, entra a favor de la tendencia actual sin esperar un cruce")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--backtest", action="store_true")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format=C.gris("%(asctime)s") + C.SEP + "%(message)s", datefmt="%H:%M:%S")
    p = Params(**{k: getattr(a, k) for k in asdict(d)})
    if a.backtest:
        correr_backtest(a, p)
    else:
        correr_vivo(a, p)


if __name__ == "__main__":
    main()
