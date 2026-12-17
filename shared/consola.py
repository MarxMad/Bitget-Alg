"""
Salida bonita para la terminal: colores, encabezado y eventos que se leen de lejos.

Los colores se apagan solos si la salida no es una terminal (por ejemplo, un
archivo de log) o si defines la variable NO_COLOR.
"""
import os
import sys

_COLOR = (sys.stdout.isatty() or bool(os.getenv("FORCE_COLOR"))) and not os.getenv("NO_COLOR")
if _COLOR and os.name == "nt":
    os.system("")          # activa los colores ANSI en la terminal de Windows


def _c(code):
    return (lambda s: f"\033[{code}m{s}\033[0m") if _COLOR else (lambda s: str(s))


negritas = _c("1")
tenue = _c("2")
verde = _c("1;32")
rojo = _c("1;31")
amarillo = _c("1;33")
cian = _c("1;36")
gris = _c("90")
fondo_verde = _c("1;30;42")
fondo_rojo = _c("1;37;41")
fondo_cian = _c("1;30;46")
fondo_amarillo = _c("1;30;43")

ANCHO = 64
SEP = tenue(" │ ")


def senal(lado):
    """+1 → ▲ LARGO en verde, -1 → ▼ CORTO en rojo, 0 → ■ FUERA en gris."""
    return {1: verde("▲ LARGO"), -1: rojo("▼ CORTO"), 0: gris("■ FUERA")}[lado]


def px(x):
    """Precio con los decimales justos para ver cada cambio: 44,851.100 · 55.210 · 0.74270."""
    x = float(x)
    d = 3 if abs(x) >= 10 else 4 if abs(x) >= 1 else 5 if abs(x) >= 0.01 else 8
    return f"{x:,.{d}f}"


def dinero(x, sufijo=" USDT"):
    s = f"{x:+,.3f}{sufijo}"
    return verde(s) if x > 0 else rojo(s) if x < 0 else gris(s)


def encabezado(titulo, filas):
    """Bloque de presentación: título y filas (etiqueta, valor)."""
    linea = cian("━" * ANCHO)
    out = ["", linea, "  " + negritas(titulo), linea]
    out += [f"  {gris(k.ljust(12))} {v}" for k, v in filas]
    out += [linea, ""]
    return "\n".join(out)


def evento(etiqueta, texto, estilo):
    """Una línea que resalta: ✔ ABRO, ✖ CIERRO, 🛑 STOP…"""
    return f"{estilo(f' {etiqueta} ')} {negritas(texto)}"


magenta = _c("1;35")
azul = _c("1;34")
_CHISPAS = "▁▂▃▄▅▆▇█"


def chispas(valores, n=24):
    """Mini gráfica de una serie (el balance): verde si va arriba del inicio, roja si abajo."""
    v = [float(x) for x in list(valores)[-n:]]
    if len(v) < 2:
        return ""
    lo, hi = min(v), max(v)
    if hi - lo < 1e-9:
        return gris(_CHISPAS[3] * len(v))
    s = "".join(_CHISPAS[min(7, int((x - lo) / (hi - lo) * 8))] for x in v)
    return verde(s) if v[-1] >= v[0] else rojo(s)


def barra(frac, ancho=12, color=None):
    """Barra de avance ▕████░░░░▏ para fracciones de 0 a 1."""
    frac = max(0.0, min(1.0, float(frac)))
    llenos = int(round(frac * ancho))
    return gris("▕") + (color or cian)("█" * llenos) + gris("░" * (ancho - llenos) + "▏")


def recorrido_sl_tp(mov, sl, tp, ancho=21):
    """Dónde va el precio entre el stop y la meta: SL ────┊──●──── TP.
    mov, sl y tp en %; mov positivo = a favor. ┊ marca la entrada."""
    total = sl + tp
    i = int(round(max(0.0, min(1.0, (mov + sl) / total)) * (ancho - 1)))
    cero = int(round(sl / total * (ancho - 1)))
    punto = verde("●") if mov > 0 else rojo("●") if mov < 0 else amarillo("●")
    celdas = [punto if k == i else gris("┊") if k == cero else gris("─") for k in range(ancho)]
    return rojo("SL ") + "".join(celdas) + verde(" TP")


def reloj(seg, limite):
    """⏱ 4:37/10:00, amarillo en el último 20 %."""
    t = f"⏱ {int(seg) // 60}:{int(seg) % 60:02d}/{int(limite) // 60}:{int(limite) % 60:02d}"
    return amarillo(t) if seg >= 0.8 * limite else gris(t)
