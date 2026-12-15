# 4 · Catálogo de estrategias

Cada archivo de `estrategias/` es una estrategia. `bot.py` y `backtest.py` la usan por su nombre con `--estrategia`.

| Estrategia | Idea | Cómo correrla |
|---|---|---|
| `cruce_ema` *(por defecto)* | Tendencia: EMA rápida contra lenta | `python bot.py --estrategia cruce_ema --rapida 9 --lenta 21` |
| `tendencia` | Cruce EMA 12/100 en velas de 4H: la que mejor aguantó 2.5 años | `python bot.py --estrategia tendencia --tf 4H` |
| `rsi` | Reversión: largo en sobreventa, corto en sobrecompra | `python bot.py --estrategia rsi --periodo 14 --sobreventa 30 --sobrecompra 70` |
| `bollinger` | Reversión a la media con bandas | `python bot.py --estrategia bollinger --periodo 20 --desv 2.0` |
| `ruptura` | Entra cuando el precio rompe su rango (Donchian) | `python bot.py --estrategia ruptura --canal 20 --salida 10` |
| `tendencia_rsi` | Filtro de tendencia + entrada en retroceso | `python bot.py --estrategia tendencia_rsi` |
| `plantilla` | Momentum simple, comentado: **cópiala para la tuya** | `python bot.py --estrategia plantilla` |

`indicadores.py` no es una estrategia: tiene `ema`, `sma`, `rsi`, `atr`, `maximo`, `minimo` para usarlos en la tuya.

## Lo mismo, en tres modos

```bash
source .venv/bin/activate
python backtest.py --estrategia rsi --azar 20        # 1. mídela con datos pasados
python bot.py --estrategia rsi                       # 2. papel: precios reales, órdenes simuladas
python bot.py --estrategia rsi --live --real --usdt 10   # 3. real, con poco dinero
```

Opciones que sirven con cualquier estrategia: `--symbol ETHUSDT`, `--tf 4H`, `--usdt 10`, `--stop 0.02`, `--cada 20`. La lista completa: `python bot.py --help`.

## Qué dicen los datos

Con 2.5 años de BTCUSDT y comisiones incluidas, `cruce_ema`, `rsi`, `bollinger` y `ruptura` pierden con sus parámetros por defecto en 1H y 4H. `tendencia` (EMA 12/100 en 4H) fue la única que ganó en las dos mitades del periodo y le ganó a 19 de 20 series al azar. Ninguna da 10 % cada mes. Reprodúcelo:

```bash
python backtest.py --todas --tf 4H --dias 900
```

## Crea la tuya

```bash
cp estrategias/plantilla.py estrategias/mi_estrategia.py
```

Cambia `PARAMS` y la función `senal(velas, p, pos)`: recibe las velas cerradas y devuelve `1` (largo), `-1` (corto) o `0` (fuera). No hagas llamadas a la API ahí; el bot se encarga de las órdenes, el tamaño y los frenos.

← [3 · Datos y backtest](03-datos-y-backtest.md) · Siguiente: [5 · Dejarlo corriendo →](05-despliegue.md)
