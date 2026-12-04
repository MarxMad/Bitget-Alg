"""
Estrategias base del taller. Cada archivo de esta carpeta es una estrategia que
bot.py y backtest.py pueden usar por su nombre:

    python backtest.py --estrategia rsi
    python bot.py --estrategia rsi            # papel
    python bot.py --estrategia rsi --live     # demo

Una estrategia es un archivo .py con cuatro cosas:

    DESCRIPCION = "una línea"
    PARAMS = {"periodo": 14}                  # valores por defecto; se cambian con --periodo 20
    def velas_necesarias(p): return ...       # cuántas velas cerradas necesita
    def senal(velas, p, pos): return ...      # +1 largo, -1 corto, 0 sin posición

`velas` es una lista de diccionarios (ts, open, high, low, close, volumen) de la
más vieja a la más nueva, solo velas cerradas. `pos` es la posición actual
(+1, -1 o 0) por si la regla de salida depende de ella.

Para crear la tuya: copia plantilla.py con otro nombre y cambia `senal`.
"""
import importlib
import pkgutil
import os

_AQUI = os.path.dirname(__file__)
_NO_SON_ESTRATEGIAS = {"indicadores"}


def disponibles():
    return sorted(m.name for m in pkgutil.iter_modules([_AQUI])
                  if not m.name.startswith("_") and m.name not in _NO_SON_ESTRATEGIAS)


def cargar(nombre):
    nombre = nombre.removesuffix(".py")
    if nombre not in disponibles():
        raise SystemExit(f"No existe la estrategia '{nombre}'. Disponibles: {', '.join(disponibles())}")
    mod = importlib.import_module(f"estrategias.{nombre}")
    for attr in ("PARAMS", "senal", "velas_necesarias"):
        if not hasattr(mod, attr):
            raise SystemExit(f"estrategias/{nombre}.py no define {attr}. Usa plantilla.py como guía.")
    return mod


def velas_de_bitget(rows):
    """Convierte las filas de Bitget [ts, o, h, l, c, vol, ...] en diccionarios."""
    return [{"ts": int(r[0]), "open": float(r[1]), "high": float(r[2]), "low": float(r[3]),
             "close": float(r[4]), "volumen": float(r[5])} for r in sorted(rows, key=lambda r: int(r[0]))]
