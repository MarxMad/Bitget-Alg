#!/usr/bin/env python3
"""
Ensayo general del taller: corre todo lo que se va a mostrar y dice qué falla.

    python herramientas/ensayo.py

1. Pruebas automáticas (sin internet).
2. Conexión pública a Bitget: hora, precio, velas, contrato.
3. Backtest de la estrategia «tendencia» con velas reales de 4H.
4. El bot en PAPEL: un ciclo con «cruce_ema» en 1m y otro con «tendencia» en 4H.
5. Tu cuenta (solo si hay llaves en .env): saldo, posiciones y modo. Solo lee.

Nunca manda órdenes. La prueba con dinero real la corre una persona, a mano.
"""
import os
import subprocess
import sys
import time

AQUI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, AQUI)

from dotenv import load_dotenv

load_dotenv(os.path.join(AQUI, ".env"))

from shared.bitget_client import BitgetClient, unwrap
from shared.config import client_from_env, is_demo, missing_credentials

PY = sys.executable
resultados = []


def paso(nombre, fn):
    t0 = time.time()
    try:
        detalle = fn() or ""
        resultados.append((True, nombre, detalle))
        print(f"  ✅ {nombre:<34} {detalle}  ({time.time() - t0:.1f}s)")
    except Exception as e:
        resultados.append((False, nombre, str(e)))
        print(f"  ❌ {nombre:<34} {type(e).__name__}: {str(e)[:150]}")


def correr(args, debe_contener=None, timeout=180):
    r = subprocess.run([PY] + args, cwd=AQUI, capture_output=True, text=True, timeout=timeout)
    salida = r.stdout + r.stderr
    if r.returncode != 0:
        raise RuntimeError(salida.strip().splitlines()[-1] if salida.strip() else f"salió con {r.returncode}")
    if debe_contener and debe_contener not in salida:
        raise RuntimeError(f"no apareció «{debe_contener}» en la salida")
    return salida


def respuesta(r):
    if str(r.get("code")) != "00000":
        raise RuntimeError(f"Bitget code={r.get('code')} {r.get('msg')}")
    return unwrap(r)


def pruebas():
    s = correr(["-m", "unittest"], timeout=120)
    linea = [l for l in s.splitlines() if l.startswith("Ran ")]
    return linea[0] if linea else "ok"


def publico():
    pub = BitgetClient()
    t0 = time.time()
    px = respuesta(pub.get_tickers("BTCUSDT"))[0]["lastPrice"]
    ms = (time.time() - t0) * 1000
    velas = respuesta(pub.get_kline("BTCUSDT", "4H", 400))
    c = [d for d in respuesta(pub.get_instruments("BTCUSDT"))][0]
    if len(velas) < 300:
        raise RuntimeError(f"solo {len(velas)} velas de 4H; tendencia necesita 300")
    return f"BTC {float(px):,.1f} · {ms:.0f} ms · {len(velas)} velas 4H · mín {c.get('minOrderAmount')} USDT"


def backtest_tendencia():
    s = correr(["backtest.py", "--estrategia", "tendencia", "--tf", "4H", "--dias", "900"], "todo", timeout=300)
    fila = [l.strip() for l in s.splitlines() if l.strip().startswith("todo")][0]
    return " ".join(fila.split()[1:5])


def bot_papel(estrategia, tf):
    def f():
        s = correr(["bot.py", "--estrategia", estrategia, "--tf", tf, "--usdt", "10", "--once"], "señal", timeout=120)
        if "Ciclo falló" in s or "Bitget respondió" in s:
            raise RuntimeError([l for l in s.splitlines() if "falló" in l or "respondió" in l][0])
        linea = [l for l in s.splitlines() if "señal" in l][0]
        return linea.split("  ", 1)[-1][:110]
    return f


def cuenta():
    cli = client_from_env()
    st = respuesta(cli.get_settings()) or {}
    eq = float((respuesta(cli.get_account()) or {}).get("accountEquity") or 0)
    pos = [p for p in respuesta(cli.get_positions("BTCUSDT")) or [] if float(p.get("total") or 0) > 0]
    aviso = "" if eq >= 10 else " · ⚠️ fondea al menos 10 USDT"
    return (f"{'DEMO' if is_demo() else 'REAL'} · equity {eq:,.2f} USDT · {len(pos)} posiciones BTC · "
            f"modo {st.get('holdMode', '?')}{aviso}")


def main():
    print(f"\nEnsayo del taller · Python {sys.version.split()[0]}\n")
    paso("1. Pruebas automáticas", pruebas)
    paso("2. Conexión pública a Bitget", publico)
    paso("3. Backtest «tendencia» 4H", backtest_tendencia)
    paso("4a. Bot en papel · cruce_ema 1m", bot_papel("cruce_ema", "1m"))
    paso("4b. Bot en papel · tendencia 4H", bot_papel("tendencia", "4H"))
    faltan = missing_credentials()
    if faltan:
        print(f"  ⏭  5. Tu cuenta                        sin llaves en .env (falta {', '.join(faltan)})")
    else:
        paso("5. Tu cuenta (solo lectura)", cuenta)

    malos = [n for okk, n, _ in resultados if not okk]
    print()
    if malos:
        print(f"  ❌ Falló: {', '.join(malos)}. Arregla eso antes del taller.\n")
        return 1
    print("  🎉 Todo listo. Lo único que falta es la prueba con dinero real, a mano:")
    print("     python bot.py --live --real --usdt 10 --cerrar-al-salir\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
