"""
Horario de operación del bot: en qué horas y días puede abrir posiciones.

    Horario("09:00-16:00", "lun-vie")          # horario de oficina, CDMX
    Horario("22:00-02:00", "todos")            # cruza la medianoche
    Horario(None)                              # siempre abierto (por defecto)

Fuera del horario el bot no abre nada y cierra lo que tenga abierto.
"""
from datetime import datetime, time as hora
from zoneinfo import ZoneInfo

DIAS = ["lun", "mar", "mie", "jue", "vie", "sab", "dom"]
_ALIAS = {"mié": "mie", "sáb": "sab", "todos": "lun-dom", "diario": "lun-dom",
          "habiles": "lun-vie", "hábiles": "lun-vie", "finde": "sab-dom"}


def _hora(txt):
    h, m = txt.strip().split(":")
    return hora(int(h), int(m))


def _dias(txt):
    """'lun-vie' → {0..4};  'lun,mie,vie' → {0,2,4};  'todos' → {0..6}."""
    txt = (txt or "todos").strip().lower()
    txt = _ALIAS.get(txt, txt)
    elegidos = set()
    for parte in txt.split(","):
        parte = _ALIAS.get(parte.strip(), parte.strip())
        if "-" in parte:
            a, b = (DIAS.index(_ALIAS.get(x, x)) for x in parte.split("-"))
            i = a
            while True:
                elegidos.add(i)
                if i == b:
                    break
                i = (i + 1) % 7
        else:
            elegidos.add(DIAS.index(_ALIAS.get(parte, parte)))
    return elegidos


class Horario:
    def __init__(self, rango=None, dias="todos", zona="America/Mexico_City"):
        try:
            self.zona = ZoneInfo(zona)
        except Exception as e:
            raise ValueError(f"no conozco la zona {zona!r}; si estás en Windows corre: pip install tzdata") from e
        self.nombre_zona = zona
        self.dias = _dias(dias)
        self.texto_dias = dias or "todos"
        self.inicio = self.fin = None
        if rango:
            ini, fin = rango.split("-")
            self.inicio, self.fin = _hora(ini), _hora(fin)

    @property
    def siempre(self):
        return self.inicio is None and len(self.dias) == 7

    def abierto(self, ahora=None):
        ahora = (ahora or datetime.now(self.zona)).astimezone(self.zona)
        if self.inicio is None:
            return ahora.weekday() in self.dias
        t = ahora.time()
        if self.inicio <= self.fin:                       # 09:00-16:00
            return ahora.weekday() in self.dias and self.inicio <= t < self.fin
        if t >= self.inicio:                               # 22:00-02:00, antes de medianoche
            return ahora.weekday() in self.dias
        if t < self.fin:                                   # después de medianoche: cuenta el día anterior
            return (ahora.weekday() - 1) % 7 in self.dias
        return False

    def __str__(self):
        if self.siempre:
            return "24/7"
        horas = f"{self.inicio:%H:%M}–{self.fin:%H:%M}" if self.inicio else "todo el día"
        return f"{horas} · {self.texto_dias} · hora de {self.nombre_zona}"
