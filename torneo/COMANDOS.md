# Comandos de los bots · Torneo Bitget × CriptoUNAM

Actualizado el 19 dic 2026. Todos los comandos se corren desde la carpeta del repo:

```bash
cd ~/Documents/Bitget-Algoritmo-API && git pull
```

Cada bot tiene tres modos:

| Modo | Qué hace | Cómo se pide |
|---|---|---|
| **Papel** | precios reales, órdenes simuladas en tu compu; no toca Bitget | sin opción |
| **Demo** | órdenes en el entorno demo de Bitget (dinero de prueba; necesita una API key creada en "Trading demo") | `--demo` en `ambos.sh`, o `BITGET_DEMO=1 … --live` |
| **Real** | dinero de verdad | `--real` en `ambos.sh`, o `BITGET_DEMO=0 … --live --real` |

Para que la Mac no se duerma, pon `caffeinate -i` antes de un bot que corras solo (`ambos.sh` ya lo hace).

---

## 1. Torneo · volumen (recomendado)

### Volumen full con el capital protegido

Es el market maker puro en BTC, que ya viene por defecto en `ambos.sh`:
- Pone una compra en el mejor bid y una venta en el mejor ask, post-only, con órdenes de 500.
- Sale con 1 tick de ganancia, o a los 15 s persiguiendo el mejor precio.
- Su SL es −0.25 %.

```bash
FASE=volumen GASTO_DIA=35 GASTO=300 META=2500000 PISO=150 EXTRAS=1 bash torneo/ambos.sh           # papel
FASE=volumen GASTO_DIA=35 GASTO=300 META=2500000 PISO=150 EXTRAS=1 bash torneo/ambos.sh --demo    # demo
FASE=volumen GASTO_DIA=35 GASTO=300 META=2500000 PISO=150 EXTRAS=1 bash torneo/ambos.sh --real    # real
```

| Variable | Qué hace | Por defecto |
|---|---|---|
| `GASTO` | pérdida máxima de toda la corrida; al llegar se apaga | 90 |
| `GASTO_DIA` | pérdida máxima por día; al llegar cierra, cancela y vuelve a las 00:00 | 0 (sin tope) |
| `PISO` | si el saldo de la cuenta (con el ROI) baja de esto, se apaga | 0 (sin piso) |
| `META` | volumen al que se detiene | 300,000 |
| `EXTRAS` | `1` = corre también `caja.py` y `pump.py` en PAPEL | 0 |
| `PAR` · `USDT` | par y tamaño de cada orden | BTCUSDT · 500 |
| `TP` · `TIEMPO` · `SL` | salida a 1 tick · 15 s · −0.25 % | 0.0003 · 15 · 0.25 |
| `CADA_VOL` · `RECOTIZAR` | cada cuántos segundos revisa · cuánto se mueve el precio antes de mover órdenes | 0.5 · 0.003 |
| `FLUJO` | `0.92` = solo entra del lado del flujo a mercado (más lento) | 0 |
| `GRABAR` | graba el libro de órdenes del par | 1 |

- **Costo real** (18 dic, 21 min): ~150k de volumen por hora y **~35 USDT por cada 100k**. El piso son 20 por cada 100k, que es la comisión maker.
- **Por qué pierde:** las salidas por TP cuestan casi solo la comisión. Lo que más pesa son las salidas por tiempo (−0.65 en promedio), no los SL.
- **Lo que se probó con el libro grabado y no baja el costo:** más tiempo, recotizar lento, velas de 5 min, adivinar la dirección y pausar cuando el precio se mueve rápido.
- **Modo de la cuenta:** necesita modo **una dirección**.

| `GASTO_DIA` | Volumen por día | En 25 días | Gasto en 25 días |
|---|---|---|---|
| 5 | ~14k | ~350k | ~125 |
| 10 | ~28k | ~700k | ~250 |
| 30 | ~86k | ~2.1M | ~750 |
| 35 | ~100k | ~2.5M | ~875 |

### Volumen con filtro de flujo (anterior, más lento)

```bash
FASE=volumen FLUJO=0.92 TP=0.04 TIEMPO=600 SL=0.5 CADA_VOL=2 RECOTIZAR=0.02 USDT=1500 GASTO=140 bash torneo/ambos.sh --real
```

Hace ~37k por hora. En real tuvo SL de 5 a 9 USDT; costó ~33 por cada 100k.

### `volumen.py` solo (sin el script padre)

```bash
.venv/bin/python torneo/volumen.py --symbol BTCUSDT --usdt 500 --flujo 0 --tp 0.0003 --tiempo 15 --sl 0.25 --cada 0.5 --recotizar 0.003 --perdida-max 90 --meta-volumen 300000 --gasto-dia 35 --piso 150
BITGET_DEMO=1 .venv/bin/python torneo/volumen.py … --live
BITGET_DEMO=0 .venv/bin/python torneo/volumen.py … --live --real
.venv/bin/python torneo/volumen.py --backtest --dias 7
```

- Al detenerlo cancela sus órdenes y cierra su posición.
- El SL lo vigila el bot, no es una orden en Bitget: si el bot se cae, la posición queda sin stop.

---

## 2. Torneo · ROI

### Volumen + ROI de portafolio en la misma cuenta

```bash
GASTO_DIA=35 GASTO=300 META=2500000 PISO=150 bash torneo/ambos.sh --real
FASE=roi CAPITAL_ROI=50 bash torneo/ambos.sh --real        # solo el ROI
```

- **Qué hace el ROI:** largo o corto en 20 criptos según la EMA 20/100 de 4H, con rebalanceo cada hora. La exposición es 10 × el capital, cada posición tiene SL −4 % y TP +15 %, y hay un freno de −40 %.
- **No toca el par del volumen.**
- **Variables:** `CAPITAL_ROI`, `EXPO_ROI`, `SL_ROI`, `TP_ROI`, `N_ROI`, `APAL_ROI`, `CADA_ROI`, `FRENO_ROI`.
- **Backtest con ventanas de 28 días:**

| Ajuste | Mediana en 28 días | Ventanas que ganan | Tocan el freno |
|---|---|---|---|
| 3x | +4.3 % | 53 % | 0 % |
| 10x, SL 4 % · TP 15 % (el actual) | −2.3 % | 46 % | 7 % |
| 10x, SL 8 % | +11 % | 53 % | 30 % |

Solo:

```bash
.venv/bin/python torneo/portafolio.py --capital 50 --excluir BTCUSDT --solo-cripto --perfil manual --tend-n 20 --apal 10 --peso-mom 0 --redondeo 0.75 --perdida-max 40 --cada-horas 1 --ahora            # papel
BITGET_DEMO=0 .venv/bin/python torneo/portafolio.py … --live --real
```

### ROI de 20 USDT a 20x (NO recomendado)

```bash
FASE=roi CAPITAL_ROI=100 N_ROI=5 EXPO_ROI=20 APAL_ROI=20 TP_ROI=0.75 SL_ROI=2.5 FRENO_ROI=30 bash torneo/ambos.sh --demo
```

En el backtest de un año, ninguna de 60 combinaciones de TP de 10–20 % ganó.

### Grid martingala en BTC (`martingala.py`)

```bash
caffeinate -i .venv/bin/python torneo/martingala.py                                   # papel
caffeinate -i env BITGET_DEMO=1 .venv/bin/python torneo/martingala.py --live          # demo (llave de Trading demo)
caffeinate -i env BITGET_DEMO=0 .venv/bin/python torneo/martingala.py --live --real   # real
# opciones: --base 9 --paso 0.8 --niveles 16 --freno 150 --apal 20 --cerrar-al-salir --nueva
```

- **Necesita MODO COBERTURA**, así que va en **otra cuenta**, no en la del volumen.
- **Backtest del año completo:** gana el 90 % de los meses, con mediana +17.
- **Fuera de muestra** (ajuste elegido con la 1a mitad del año): promedio −3 USDT por 25 días y gana el 85 % de los meses. Gana seguido y poco, y a veces pierde ~150.

### Corto tras pump (`pump.py`, solo papel)

```bash
caffeinate -i .venv/bin/python torneo/pump.py
.venv/bin/python torneo/pump.py --resumen
.venv/bin/python torneo/pump.py --ahora --umbral 15     # prueba con el precio actual, no guarda nada
```

- **Qué hace:** en cada cierre de 4H busca monedas con +35 % en 24 h y z > 2, y abre un corto de papel con TP −2 % y SL +4 %.
- **Cierres en hora de CDMX:** 18, 22, 02, 06, 10 y 14 h.
- **Solo ganó entrando en el mismo segundo del cierre.** Un minuto tarde da ~0.

### ROI de caja en BTC y ETH (`caja.py`, solo papel)

```bash
caffeinate -i .venv/bin/python torneo/caja.py
.venv/bin/python torneo/caja.py --resumen
# opciones: --lado adentro --margen 10 --caja-min 1 --er 0.2 --tp 0.14 --sl 0.66
```

- **Qué hace:** con las últimas 200 velas de 1m pone órdenes simuladas 10 % afuera de la caja. Usa 25 USDT a 50x, TP +5 % neto y SL 33 %.
- **Backtest:** las 64 variantes pierden. La mejor llega al TP el 84 % de las veces y necesita 88 %.

### ROI anterior de un solo par (`roi.py`, reemplazado)

```bash
.venv/bin/python torneo/roi.py
BITGET_DEMO=0 .venv/bin/python torneo/roi.py --live --real --capital 200
```

---

## 3. Herramientas

```bash
.venv/bin/python herramientas/grafico.py BTCUSDT --tf 4H                      # gráfico con análisis técnico en el navegador
.venv/bin/python herramientas/grafico.py BTCUSDT --tf 1m --velas 60 --log logs/<log del bot> --sin-patrones   # operaciones del bot encima
.venv/bin/python herramientas/grafico.py --scan                               # monedas con ±35 % en 24 h ahora
caffeinate -i .venv/bin/python herramientas/grabar_libro.py --symbols BTCUSDT  # graba el libro (datos públicos)
.venv/bin/python herramientas/analizar_libro.py --symbol BTCUSDT              # ¿el libro predice el precio?
.venv/bin/python herramientas/descargar_datos.py --top 30 --interval 1h --days 360
.venv/bin/python herramientas/descargar_funding.py simbolos.txt
.venv/bin/python herramientas/check_conexion.py                               # revisa tus llaves (BITGET_DEMO=1 para demo)
.venv/bin/python herramientas/ensayo.py                                       # ensayo general, nunca manda órdenes
.venv/bin/python herramientas/estrategias_futuros.py tendencia               # banco de pruebas de portafolios
.venv/bin/python herramientas/corto_plazo.py --tf 5m --top 20
.venv/bin/python herramientas/corto_tendencia.py
```

Solo en la Mac (no están en GitHub): `scan_edges.py`, `significance_check.py` y `walkforward.py`.

## 4. Bots y estrategias del taller

```bash
.venv/bin/python flota.py --emas                 # flota de EMAs (--modo demo / --modo real; --capital)
.venv/bin/python flota.py                        # varios bots desde flota.txt
.venv/bin/python bot.py --estrategia cruce_ema   # o tendencia --tf 4H, rsi, bollinger, ruptura, tendencia_rsi, plantilla
BITGET_DEMO=0 .venv/bin/python bot.py --estrategia tendencia --tf 4H --live --real --usdt 10
.venv/bin/python backtest.py --todas             # backtest de todas las estrategias (--estrategia rsi --tf 15m, --azar 20)
```

## 5. Instalación

```bash
bash scripts/setup.sh                            # la primera vez
.venv/bin/python -m unittest -v                  # pruebas sin internet ni llaves
sudo bash despliegue/instalar-vps.sh             # en un servidor Ubuntu, para correr 24/7
```

---

## ¿Qué estrategia repone los ~30 USDT diarios del volumen?

Respuesta corta: **ninguna de las que tenemos lo hace de forma confiable con el capital de una cuenta de 200–300 USDT.**

Para cada candidata calculé cuánto capital hace falta para ganar +30 USDT al día con la ganancia típica de su backtest. Son backtests, no asesoría financiera.

| Estrategia | Ganancia típica (backtest) | Capital o posición para +30 USDT/día | Riesgo con ese tamaño | ¿Qué tan confiable es? |
|---|---|---|---|---|
| **Corto tras pump**, entrando en el segundo del cierre | +0.21 % por operación, 1.7 por día | **~8,600 USDT de posición** por operación (~860 de margen a 10x). Para aguantar las caídas, **~2,500–3,000 de capital** | cada SL −357; peor caída −2,343; peor 25 días −1,579; 75 % de las ventanas de 25 días ganan | **Baja:** entrando 1 minuto tarde la ganancia baja a +0.008 % y harían falta ~224k de posición. No se ha probado en vivo (por eso `pump.py` corre en papel) |
| **Portafolio de tendencia**, 3x | +4.3 % mediana en 28 días | **~19,500 USDT** | peor 28 días −35 %; 53 % de los meses ganan | media; es una moneda al aire en un mes cualquiera |
| **Portafolio de tendencia**, 10x con SL 8 % | +11 % mediana en 28 días | **~7,600 USDT** | 30 % de los meses toca el freno de −40 % (≈ −3,000) | baja |
| **Martingala BTC**, año completo | +17 mediana por 25 días con 300 | **~13,000 USDT** (43 cuentas de 300) | ~10 % de los meses pierde la mitad | **muy baja:** fuera de muestra el promedio fue −3 por 25 días |
| **Caja 1m** y entradas de 1–15 min | pierden | — | — | descartadas |

Qué significa:

- **30 USDT al día con 200–300 de capital es ganar 10–15 % diario.** Nada de lo probado se acerca a eso sin arriesgar la cuenta entera.
- **La única con ventaja medible es el corto tras pump,** y necesita ~2,500–3,000 USDT y entrar en el mismo segundo del cierre de la vela. Primero hay que confirmar en papel (`pump.py`) que esa ventaja existe en vivo.
- **Mientras tanto, conviene que el gasto del volumen quepa en lo que el equipo puede perder.** Con ~200 USDT, `GASTO_DIA=5` a `8` (~14–23k de volumen al día). Para más volumen hace falta repartirlo entre los miembros del equipo, cada uno con su presupuesto.
