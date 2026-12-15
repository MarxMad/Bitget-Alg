# 3 · Datos y backtest

Tiempo: unos 20 minutos. **No necesitas API key**: todo usa datos públicos de Bitget.

Un **backtest** simula una estrategia sobre precios pasados para estimar cómo le habría ido. El objetivo no es encontrar una estrategia ganadora: es aprender a **no engañarte** con un backtest.

## 1. Anatomía de un bot

```
 datos  →  señal  →  riesgo  →  ejecución  →  monitoreo
 velas     ¿compro?   ¿cuánto?   orden en      ¿sigue vivo?
           ¿vendo?    ¿stop?     el exchange   ¿cuánto pierde?
```

En este repo, la **señal** es la función `senal()` de cada archivo de `estrategias/`. Todo lo demás lo hace `bot.py`.

## 2. Tu primer backtest

```bash
source .venv/bin/activate
python backtest.py --estrategia cruce_ema
```

`backtest.py` baja las velas de Bitget, corre la estrategia y cobra comisión (0.06 % por lado). Ejemplo real:

```
BTCUSDT · 999 velas de 1H (~42 días) · comisión 0.06% por lado
  comprar y mantener   -41.1%

  todo             +30.6%   máx. caída  -20.1%     35 operaciones     37% ganadoras
  entrenamiento     -4.8%   máx. caída  -18.5%     26 operaciones     31% ganadoras
  prueba           +37.9%   máx. caída   -9.0%     10 operaciones     60% ganadoras
```

**Lee esto con calma.** La misma regla perdió en el periodo de entrenamiento y ganó en el de prueba. Si solo hubieras visto uno, sacarías la conclusión equivocada.

## 3. Cambia lo que pruebas

```bash
python backtest.py --todas                                     # compara todas las estrategias
python backtest.py --estrategia rsi --symbol ETHUSDT --tf 4H   # otro activo y temporalidad
python backtest.py --estrategia cruce_ema --rapida 12 --lenta 50   # otros parámetros
python backtest.py --estrategia tendencia --tf 4H --dias 900   # más historia (2.5 años)
```

## 4. ¿Mi resultado es suerte?

```bash
python backtest.py --estrategia tendencia --tf 4H --dias 900 --azar 20
```

`--azar 20` repite la prueba sobre 20 series de precios **barajadas** (sin ninguna señal real). Si muchas series al azar ganan igual que tu estrategia, no tienes ventaja: tuviste suerte.

## 5. Las tres trampas del backtest

| Trampa | Qué pasa | Cómo la evitas |
|---|---|---|
| **Comisiones** | Una estrategia que opera mucho le regala su ganancia al exchange | El backtest cobra comisión siempre |
| **Sobreajuste** | Si pruebas 100 parámetros, alguno gana por suerte | Elige con *entrenamiento*, mide con *prueba* |
| **Cambio de régimen** | Lo que funcionó 2 meses deja de funcionar | Prueba periodos largos (`--dias 900`) y `--azar` |

## Reto

Encuentra una configuración que sea positiva **en entrenamiento y en prueba** y que le gane a la mayoría de las series al azar. Anota cuántas probaste antes de encontrarla: ese número importa tanto como el resultado.

← [2 · Tu API key](02-api-key-demo.md) · Siguiente: [4 · Catálogo de estrategias →](04-estrategias.md)
