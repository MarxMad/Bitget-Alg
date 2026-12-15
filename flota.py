#!/usr/bin/env python3
"""
Corre varios bots a la vez, cada uno con su estrategia y su mercado.

    python flota.py                         # PAPEL: los bots de flota.txt (o flota.ejemplo.txt)
    python flota.py mis_bots.txt            # otro archivo
    python flota.py --capital               # cuánto capital pide la flota, y no corre nada
    python flota.py --emas                  # la flota de puras EMAs (flota.emas.txt): abre en segundos
    python flota.py --modo demo             # órdenes en el entorno demo (BITGET_DEMO=1)
    python flota.py --modo real             # DINERO REAL en todos los bots (BITGET_DEMO=0)

El archivo tiene un bot por línea: un nombre y lo mismo que escribirías después
de "python bot.py". Por ejemplo:

    ema-btc   --estrategia cruce_ema --symbol BTCUSDT --tf 1m --usdt 10
    rsi-eth   --estrategia rsi --symbol ETHUSDT --tf 5m --horario 09:00-16:00 --dias lun-vie

Cada bot es un proceso aparte (python bot.py ...). Sus líneas salen aquí con su
nombre y color, y se guardan en logs/<nombre>.log. Si un bot se cae por un error,
se reinicia solo; si lo detuvo su freno de pérdida, se queda detenido.
Ctrl+C detiene todos.

En un servidor (Railway, Docker) el archivo puede venir en la variable FLOTA_BOTS
y el modo en FLOTA_MODO.
"""
import argparse
import os
import re
import shlex
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)

from dotenv import load_dotenv

from shared import consola as C

COLORES = ["\033[38;5;45m", "\033[38;5;213m", "\033[38;5;220m", "\033[38;5;120m", "\033[38;5;209m",
           "\033[38;5;147m", "\033[38;5;87m", "\033[38;5;229m"]
ANSI = re.compile(r"\x1b\[[0-9;]*m")
NO_REINICIAR = {0, 2, 3, 4}   # terminó bien · error de opciones · freno de pérdida · mercado ocupado
MAX_REINICIOS = 5


# ─── el archivo de la flota ─────────────────────────────────────────────────
def leer_flota(texto):
    """[(nombre, [args de bot.py]), ...] desde el texto del archivo."""
    bots = []
    for n, linea in enumerate(texto.splitlines(), 1):
        linea = linea.split("#", 1)[0].strip()
        if not linea:
            continue
        partes = shlex.split(linea)
        nombre, args = partes[0], partes[1:]
        if nombre.startswith("-"):
            raise SystemExit(f"Línea {n}: empieza con el nombre del bot, p. ej.  ema-btc --estrategia cruce_ema ...")
        if any(a in ("--live", "--real") for a in args):
            raise SystemExit(f"Línea {n} ({nombre}): no pongas --live/--real en el archivo; "
                             "usa  python flota.py --modo real  para todos a la vez.")
        bots.append((nombre, args))
    nombres = [b[0] for b in bots]
    repetidos = {x for x in nombres if nombres.count(x) > 1}
    if repetidos:
        raise SystemExit(f"Nombres repetidos en la flota: {', '.join(sorted(repetidos))}")
    if not bots:
        raise SystemExit("La flota está vacía: agrega un bot por línea.")
    return bots


def opcion(args, nombre, defecto=None):
    """Valor de --nombre en la lista de args de bot.py."""
    for i, a in enumerate(args):
        if a == nombre and i + 1 < len(args):
            return args[i + 1]
        if a.startswith(nombre + "="):
            return a.split("=", 1)[1]
    return defecto


def mercados_repetidos(bots):
    simbolos = [opcion(a, "--symbol", "BTCUSDT").upper() for _, a in bots]
    return sorted({s for s in simbolos if simbolos.count(s) > 1})


# ─── capital ────────────────────────────────────────────────────────────────
def capital(bots, imprimir=True):
    """Tabla de lo que pide cada bot: margen de la posición + lo que puede perder antes de su freno."""
    from shared.bitget_client import unwrap
    from shared.config import client_from_env
    from shared.orders import load_specs, ok, qty_for

    cli = client_from_env(public_only=True)
    specs = load_specs(cli)
    filas, tot_margen, tot_riesgo = [], 0.0, 0.0
    for nombre, args in bots:
        sym = opcion(args, "--symbol", "BTCUSDT").upper()
        usdt = float(opcion(args, "--usdt", 50))
        lev = int(opcion(args, "--apalancamiento", 2))
        stop = float(opcion(args, "--stop", 0.02))
        pmax = float(opcion(args, "--perdida-max", 0.10))
        if sym not in specs:
            raise SystemExit(f"{nombre}: {sym} no existe en Bitget.")
        px = float(unwrap(ok(cli.get_tickers(sym)))[0]["lastPrice"])
        nocional = float(qty_for(usdt, px, specs[sym], at_least_min=True)) * px
        margen = nocional / lev
        # El freno corta cuando la sesión pierde usdt·pérdida-máx; la última operación puede pasarse un stop.
        riesgo = usdt * pmax + nocional * stop + nocional * 0.0012
        tot_margen += margen
        tot_riesgo += riesgo
        aviso = C.amarillo(" ← sube al mínimo del contrato") if nocional > usdt * 1.06 else ""
        filas.append((nombre, sym, f"{usdt:g}", f"{nocional:,.2f}{aviso}", f"{lev}x", f"{margen:,.2f}", f"{riesgo:,.2f}"))

    minimo = tot_margen + tot_riesgo
    if not imprimir:
        return minimo, tot_margen
    enc = ("Bot", "Mercado", "--usdt", "Posición real", "Apal.", "Margen", "Pérdida máx.")
    anchos = [max(len(ANSI.sub("", str(f[i]))) for f in filas + [enc]) for i in range(len(enc))]
    linea = lambda f: "  ".join(str(c) + " " * (anchos[i] - len(ANSI.sub("", str(c)))) for i, c in enumerate(f))
    print(C.negritas(linea(enc)))
    for f in filas:
        print(linea(f))
    print()
    print(f"  Margen de todas las posiciones abiertas a la vez   {C.cian(f'{tot_margen:,.2f} USDT')}")
    print(f"  Lo que pueden perder antes de que paren sus frenos {C.cian(f'{tot_riesgo:,.2f} USDT')}")
    print(f"  {C.negritas('Mínimo para que ningún bot se quede sin margen')}    {C.negritas(C.verde(f'{minimo:,.2f} USDT'))}")
    print(f"  Con colchón ×2 (deslizamiento, huecos de precio)   {C.negritas(f'{minimo * 2:,.2f} USDT')}")
    print(C.gris("  Las cuentas usan precios de ahora y los mínimos de cada contrato en Bitget. "
                 "Es aritmética, no una recomendación."))
    rep = mercados_repetidos(bots)
    if rep:
        print(C.amarillo(f"  ⚠ {', '.join(rep)} aparece en más de un bot: en vivo no se puede (comparten posición)."))
    return minimo, tot_margen


def margen_libre():
    """Margen disponible en la cuenta para nuevas posiciones, o None si la key no puede leerlo."""
    from shared.config import client_from_env
    from shared.orders import BitgetError, ok
    try:
        d = ok(client_from_env().get_account()).get("data") or {}
        return float(d.get("effEquity") or d.get("accountEquity") or 0) - float(d.get("imr") or 0)
    except (BitgetError, RuntimeError, OSError, ValueError):
        return None


def revisar_margen(bots, forzar):
    """Antes de operar en vivo: ¿alcanza el margen libre para que todos los bots abran a la vez?"""
    minimo, margen = capital(bots, imprimir=False)
    libre = margen_libre()
    if libre is None:
        print(C.amarillo("⚠ No pude leer tu saldo (¿la key no tiene permiso de lectura?). No reviso el margen."))
        return
    print(f"Margen libre en tu cuenta {C.cian(f'{libre:,.2f} USDT')} · la flota pide {C.cian(f'{minimo:,.2f} USDT')} "
          f"({margen:,.2f} de margen + lo que pueden perder antes de sus frenos)")
    if libre >= minimo:
        return
    if libre >= margen:
        print(C.amarillo("⚠ Alcanza para abrir todas las posiciones, pero sin colchón para pérdidas. Sigo."))
        return
    msg = (f"No alcanza: con {libre:,.2f} USDT libres, algunos bots no podrán abrir. Bitget rechazará sus órdenes "
           "y esos bots esperarán 5 min para reintentar mientras los demás operan.\n"
           "  Opciones: baja --usdt, sube --apalancamiento, quita bots de la lista o agrega saldo.")
    if not forzar:
        raise SystemExit(C.rojo("✖ " + msg) + "\n  Para arrancar de todos modos: --forzar")
    print(C.amarillo("⚠ " + msg))


# ─── correr ─────────────────────────────────────────────────────────────────
class Flota:
    def __init__(self, bots, extra, carpeta_logs):
        self.bots, self.extra, self.logs = bots, extra, carpeta_logs
        self.procesos, self.reinicios, self.ultima = {}, {n: 0 for n, _ in bots}, {}
        self.color = {n: COLORES[i % len(COLORES)] for i, (n, _) in enumerate(bots)}
        self.ancho = max(len(n) for n, _ in bots)
        self.cerrando = False
        self.candado = threading.Lock()
        os.makedirs(carpeta_logs, exist_ok=True)

    def etiqueta(self, nombre):
        txt = nombre.ljust(self.ancho)
        return f"{self.color[nombre]}{txt}\033[0m" if C._COLOR else txt

    def decir(self, nombre, texto):
        with self.candado:
            print(f"{self.etiqueta(nombre)} ┃ {texto}", flush=True)

    def lanzar(self, nombre, args):
        env = dict(os.environ, FLOTA="1", PYTHONUNBUFFERED="1")
        if C._COLOR:
            env["FORCE_COLOR"] = "1"
        cmd = [sys.executable, os.path.join(AQUI, "bot.py"), "--nombre", nombre, *args, *self.extra]
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
                             env=env, cwd=AQUI, start_new_session=True)   # Ctrl+C llega solo a la flota
        self.procesos[nombre] = p
        threading.Thread(target=self.leer, args=(nombre, p), daemon=True).start()

    def leer(self, nombre, p):
        with open(os.path.join(self.logs, f"{nombre}.log"), "a") as log:
            log.write(f"\n=== {datetime.now():%Y-%m-%d %H:%M:%S} · inicia {nombre} ===\n")
            for linea in p.stdout:
                linea = linea.rstrip("\n")
                self.decir(nombre, linea)
                limpio = ANSI.sub("", linea)
                log.write(limpio + "\n")
                log.flush()
                if " │ " in limpio and limpio.strip():
                    self.ultima[nombre] = limpio.split(" │ ", 1)[1]

    def vigilar(self):
        """Reinicia los bots que se cayeron por error; deja quietos los que pararon a propósito."""
        while not self.cerrando:
            vivos = 0
            for nombre, args in self.bots:
                p = self.procesos.get(nombre)
                if p is None:
                    continue
                rc = p.poll()
                if rc is None:
                    vivos += 1
                    continue
                if self.cerrando:
                    break
                if rc in NO_REINICIAR or self.reinicios[nombre] >= MAX_REINICIOS:
                    motivo = {0: "terminó", 2: "opciones no válidas", 3: "su freno de pérdida lo detuvo",
                              4: "su mercado ya lo usa otro bot"}.get(rc, f"se cayó {MAX_REINICIOS} veces")
                    self.decir(nombre, C.amarillo(f"■ detenido: {motivo}. Los demás siguen."))
                    self.procesos[nombre] = None
                    continue
                self.reinicios[nombre] += 1
                espera = 5 * 2 ** (self.reinicios[nombre] - 1)
                self.decir(nombre, C.rojo(f"↻ se cayó (código {rc}); lo reinicio en {espera} s "
                                          f"({self.reinicios[nombre]}/{MAX_REINICIOS})"))
                time.sleep(espera)
                if not self.cerrando:
                    self.lanzar(nombre, args)
                    vivos += 1
            if not vivos and not any(self.procesos.values()):
                return
            time.sleep(1)

    def resumen(self):
        with self.candado:
            print(C.negritas(f"\n── Flota · {datetime.now():%H:%M:%S} ─────────────────────────────"))
            for nombre, _ in self.bots:
                p = self.procesos.get(nombre)
                estado = C.verde("● corriendo") if p and p.poll() is None else C.gris("○ detenido")
                print(f"  {self.etiqueta(nombre)}  {estado}  {C.gris(self.ultima.get(nombre, '')[:110])}")
            print(flush=True)

    def detener(self, *_):
        if self.cerrando:
            return
        self.cerrando = True
        print(C.amarillo("\nDeteniendo todos los bots…"), flush=True)
        for p in self.procesos.values():
            if p and p.poll() is None:
                p.send_signal(signal.SIGTERM)     # bot.py lo trata como Ctrl+C
        limite = time.time() + 20
        for p in self.procesos.values():
            if p:
                try:
                    p.wait(max(0.1, limite - time.time()))
                except subprocess.TimeoutExpired:
                    p.kill()

    def correr(self, cada_resumen):
        for nombre, args in self.bots:
            self.lanzar(nombre, args)
            time.sleep(0.3)
        vigia = threading.Thread(target=self.vigilar, daemon=True)
        vigia.start()
        ultimo = time.time()
        while vigia.is_alive():
            vigia.join(1)
            if cada_resumen and time.time() - ultimo >= cada_resumen:
                self.resumen()
                ultimo = time.time()
        time.sleep(0.5)


def main():
    load_dotenv(os.path.join(AQUI, ".env"))     # antes de leer FLOTA_MODO
    ap = argparse.ArgumentParser(description="Corre varios bots a la vez. Un bot por línea en el archivo.")
    ap.add_argument("archivo", nargs="?", help="por defecto flota.txt, o flota.ejemplo.txt si no existe")
    ap.add_argument("--modo", choices=["papel", "demo", "real"], default=os.getenv("FLOTA_MODO", "papel"),
                    help="papel (por defecto), demo (BITGET_DEMO=1) o real (BITGET_DEMO=0)")
    ap.add_argument("--capital", action="store_true", help="solo calcula el capital que pide la flota")
    ap.add_argument("--emas", action="store_true", help="usa flota.emas.txt: 5 bots de cruce_ema en 1m")
    ap.add_argument("--forzar", action="store_true", help="arranca en vivo aunque el margen libre no alcance")
    ap.add_argument("--resumen", type=int, default=int(os.getenv("FLOTA_RESUMEN", "300")),
                    help="segundos entre resúmenes del estado de todos (0 = nunca)")
    ap.add_argument("--logs", default="logs", help="carpeta para los logs de cada bot")
    ap.add_argument("--once", action="store_true", help="un ciclo por bot y termina (para probar)")
    a = ap.parse_args()

    if a.emas:
        a.archivo = os.path.join(AQUI, "flota.emas.txt")
    if os.getenv("FLOTA_BOTS") and not a.archivo:
        origen, texto = "variable FLOTA_BOTS", os.environ["FLOTA_BOTS"]
    else:
        ruta = a.archivo or next((f for f in ("flota.txt", "flota.ejemplo.txt") if os.path.exists(os.path.join(AQUI, f))), None)
        if not ruta:
            ap.error("No encuentro flota.txt. Copia flota.ejemplo.txt a flota.txt y edítalo.")
        origen, texto = ruta, open(ruta if os.path.isabs(ruta) or os.path.exists(ruta) else os.path.join(AQUI, ruta)).read()
    bots = leer_flota(texto)

    if a.capital:
        print(C.negritas(f"Capital para la flota de {origen} ({len(bots)} bots)\n"))
        capital(bots)
        return

    from shared.config import is_demo
    extra = ["--once"] if a.once else []
    if a.modo != "papel":
        rep = mercados_repetidos(bots)
        if rep:
            ap.error(f"{', '.join(rep)} está en más de un bot. En vivo cada bot necesita su propio mercado: "
                     "en Bitget la posición de un par es una sola.")
        if a.modo == "demo" and not is_demo():
            ap.error("--modo demo pide BITGET_DEMO=1 en .env (y una key demo).")
        if a.modo == "real" and is_demo():
            ap.error("--modo real pide BITGET_DEMO=0 en .env (y tu key real).")
        extra += ["--live"] + (["--real"] if a.modo == "real" else [])
        revisar_margen(bots, a.forzar)

    modo = {"papel": C.verde("PAPEL · órdenes simuladas"), "demo": C.amarillo("DEMO · entorno de prueba"),
            "real": C.fondo_rojo(" ⚠  REAL · DINERO DE VERDAD ")}[a.modo]
    print(C.encabezado("FLOTA DE BOTS · CriptoUNAM × Bitget", [
        ("Archivo", origen),
        ("Modo", modo),
        ("Bots", ", ".join(n for n, _ in bots)),
        ("Logs", f"{a.logs}/<nombre>.log"),
        ("Detener", "Ctrl+C detiene todos"),
    ]), flush=True)

    flota = Flota(bots, extra, a.logs)
    signal.signal(signal.SIGTERM, flota.detener)
    try:
        flota.correr(0 if a.once else a.resumen)
    except KeyboardInterrupt:
        flota.detener()
    flota.resumen()


if __name__ == "__main__":
    main()
