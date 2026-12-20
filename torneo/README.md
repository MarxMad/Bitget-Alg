# Torneo Copa LATAM de Bitget · los bots del equipo CriptoUNAM

Bots con trabajos distintos. Cada miembro del equipo los corre en **su propia cuenta**, **al mismo tiempo**: uno hace volumen y otro busca ROI.

| | Bot 1 · Volumen (`volumen.py`) | Bot 3 · Portafolio (`portafolio.py`) ⭐ | Bot 2 · ROI de 1 moneda (`roi.py`) |
|---|---|---|---|
| Para qué | Hacer volumen de futuros barato | ROI: tendencia + momentum en 30–75 activos (cripto, oro, acciones, forex) | ROI en una sola moneda |
| Cuántas operaciones | Cientos al día | Un rebalanceo al día | 2 a 4 al mes |
| Gana dinero | **No.** Cuesta ~25-55 USDT por cada 100,000 de volumen | 2026: +51 % con 500 USDT (caída máx −12 %), 70 % de los periodos de 27 días en positivo | En 27 días es casi una moneda al aire |
| Órdenes | Limit post-only (maker) | A mercado | A mercado |

**Lo recomendado: Bot 1 + Bot 3 juntos**, con `--excluir <par del bot 1>` en el Bot 3 para que nunca toquen la misma posición.

> Nada de esto es asesoría financiera. Un backtest no garantiza el futuro. Arriesga solo lo que puedas perder.

## Lo que dicen las reglas del torneo (y por qué cambian el plan)

Leído de la página del torneo el 16 dic 2026:

- **Cuenta todo el volumen de futuros perpetuos USDT-M** (BTC, ETH, SOL…). No cuentan pares USDC/USDT ni monedas sin comisión.
- **Premio de equipo:** el equipo necesita **≥ 5,000,000 USDT** de volumen **y ROI > 0**.
- **Premio individual dentro del equipo:** cada persona necesita **≥ 100,000 USDT** de volumen **y ROI positivo**.
- **Tarjetas de reinicio de ROI:** te regresan el ROI y el PnL a **0**. Se ganan al registrarte y al llegar a 10k, 100k, 500k, 1M y 5M de volumen (hasta 3 por persona). **No se pueden usar en las últimas 24 horas** del torneo.
- Las cuentas de market maker institucional no participan. Operar con tu cuenta personal en el libro público está permitido. **Nunca operes contra otra cuenta tuya o del equipo**: eso es wash trading y descalifica.

Con las tarjetas, el volumen y el ROI dejan de pelearse si se hacen **en ese orden**.

## Dos terminales: el mayor ROI y el mayor volumen (sin tarjeta de reinicio)

![Dos terminales](img/dos-terminales.png)

**Terminal 1 · ROI** (arráncala primero):

```bash
cd ~/Documents/Bitget-Algoritmo-API && git pull
# 20 criptos, tendencia EMA 20/100 de 4H, posiciones por 10 × capital, SL −4 % y TP +15 % por posición, rebalancea cada hora
FASE=roi CAPITAL_ROI=50 bash torneo/ambos.sh --real
# Variante pedida el 18 dic: 5 criptos, ~400 USDT por posición a 20x (20 de margen), TP +15 % y SL −50 % del margen
# (TP 0.75 % y SL 2.5 % de precio). OJO: en el backtest de 1 año pierde (ver "ROI de 20 USDT a 20x" abajo). Prueba en papel o demo:
# FASE=roi CAPITAL_ROI=100 N_ROI=5 EXPO_ROI=20 APAL_ROI=20 TP_ROI=0.75 SL_ROI=2.5 FRENO_ROI=30 bash torneo/ambos.sh --demo
```

**Terminal 2 · volumen** (Cmd + N):

```bash
cd ~/Documents/Bitget-Algoritmo-API && git pull
# TP +0.04 %, espera hasta 10 min, SL −0.5 % (en real el 17 dic: ~33 USDT por cada 100k, pérdidas de hasta −9 USDT por vuelta)
FASE=volumen GASTO=140 META=100000000 bash torneo/ambos.sh --real
# Market maker puro: sale con 1 tick de ganancia o a los 15 s; ~5-15 veces más volumen por hora y pérdidas chicas por vuelta.
# Cuesta casi lo mismo por cada 100k (simulado ~28). Pruébalo primero con poco:
# FASE=volumen USDT=500 FLUJO=0 TP=0.0003 TIEMPO=15 SL=0.25 GASTO=10 META=30000 bash torneo/ambos.sh --real
# Market maker RÁPIDO: revisa cada 0.5 s y mueve las órdenes en cuanto el libro se mueve ~0.003 %.
# En papel (18 dic, 7 min, órdenes de 500): ~280k de volumen por hora contra ~215k del normal, ~26 USDT por cada 100k en los dos.
# FASE=volumen USDT=500 FLUJO=0 TP=0.0003 TIEMPO=15 SL=0.25 CADA_VOL=0.5 RECOTIZAR=0.003 GASTO=30 META=100000 bash torneo/ambos.sh --real
```

**El volumen no sale gratis.** Bitget cobra 0.02 % maker en los 923 contratos USDT-M, o sea 20 USDT por cada 100k de volumen aunque el precio no se mueva. En 9.2 h de libro grabado (16–17 dic) se probaron 180 ajustes y la estrategia invertida: ninguno quedó en positivo en los tres tercios. El simulador del libro resultó optimista para la espera de 10 min: el 17 dic predijo ~10 USDT por cada 100k y en real costó ~33. Con 20 h de libro, todos los ajustes cuestan entre 27 y 35 por cada 100k: 20 de comisión más lo que se pierde porque el precio a veces sigue en contra después de llenar. El bot de volumen se apaga al gastar `GASTO`: súbelo para más volumen. Si las dos terminales usan la misma cuenta, ese gasto se resta del ROI del torneo. Prueba todo primero con `--demo`.

## La estrategia ganadora (diseño del 16 dic 2026)

El premio no pide el ROI más alto: pide **volumen y ROI > 0**. Por eso la estrategia es gastar lo menos posible en volumen, borrar ese gasto del ROI con la tarjeta de reinicio y luego cerrar en positivo.

| Fase | Comando | Termina cuando |
|---|---|---|
| **1. Volumen** | `FASE=volumen META=100000 bash torneo/ambos.sh --real` | llegas a 100k (o a tu parte de la meta del equipo) |
| **2. Reinicio** | nada: en la página del torneo usa una tarjeta | tu ROI queda en 0 |
| **3. ROI** | `FASE=roi bash torneo/ambos.sh --real` | el torneo acaba con ROI > 0. Si va negativo y faltan más de 24 h, otra tarjeta y otra vez |

**Volumen: BTC con filtro de flujo.** El bot solo pone su orden maker del lado hacia donde empujan las compras o ventas a mercado de los últimos 10 s, cuando ese empuje pasa de ±0.92 (`--flujo 0.92`, TP 0.04 %). Medido con 4.5 h de libro y trades reales grabados, eligiendo con la primera mitad y confirmando con la segunda:

| | Costo por 100k (1a mitad / 2a mitad) | Vueltas por hora |
|---|---|---|
| Cotizar siempre (bot anterior), BTC | −29 / −32 | ~100 |
| **Filtro de flujo, BTC** | **−20 / −22** | ~20–30 |
| Filtro de flujo, ETH | −24 / −33 | ~40 |
| SOL (ninguna señal sirvió) | — | — |

Ninguna variante deja ganancia: antes de comisiones queda en ~0, así que **el costo ya está en el piso de la comisión maker (20 por 100k)**. Bajar de ahí solo se puede con comisión más baja (nivel VIP o descuento del torneo). Como el filtro hace menos vueltas, las órdenes son de 1,500 USDT para mantener la velocidad. 4.5 horas es poco: hay que confirmarlo con más días de grabación.

Con −21 por 100k: 100k por persona cuestan ~21 USDT, y los 5M del equipo ~1,050 USDT en total.

**ROI: se queda el portafolio de tendencia (20 criptos, 10x).** Medido en ventanas de 28 días (la duración de un torneo) desde abril 2024, empezando cada vez con 50 USDT y freno de −40 %:

| Variante | Mediana | Peor 10 % | Mejor 10 % | Termina positivo | Toca el freno |
|---|---|---|---|---|---|
| EMA 20/100, 20 criptos, x10 (**la actual**) | +3.7 % | −17 % | +45 % | 57 % | 0 % |
| EMA 20/100, 10 criptos, x10 | −0.4 % | −23 % | +52 % | 49 % | 1 % |
| EMA 20/100, 10 criptos, x3 | +0.3 % | −4 % | +8 % | 54 % | 0 % |
| EMA 10/50, 10 criptos, x10 | 0.0 % | −29 % | +47 % | 37 % | 6 % |

En un mes cualquiera la tendencia es casi una moneda al aire (57 % de terminar positivo). El +124 % de 2026 vino de un año con tendencias fuertes, no es lo esperado en un mes. Por eso importan las tarjetas: si el ROI va negativo con más de 24 h por delante, se reinicia y se intenta otra vez.

## El plan: volumen y ROI al mismo tiempo

**Los dos en una sola terminal** (`torneo/ambos.sh`). Cada línea sale marcada `[VOLUMEN]` o `[ROI]`, y Ctrl+C detiene los dos:

```bash
bash torneo/ambos.sh            # PAPEL: precios reales, órdenes simuladas en tu compu
bash torneo/ambos.sh --demo     # DEMO: órdenes en el entorno demo de Bitget (dinero de prueba)
bash torneo/ambos.sh --real     # REAL
PAR=BTCUSDT USDT=300 GASTO=100 CAPITAL_ROI=50 bash torneo/ambos.sh --real   # cambiar valores
```

| Variable | Por defecto | Qué es |
|---|---|---|
| `FASE` | ambos | `volumen` o `roi` para correr solo uno (el plan por fases) |
| `PAR` | BTCUSDT | Par del bot de volumen. El de ROI no lo toca |
| `FLUJO` | 0.92 | Filtro de flujo del bot de volumen (0 = cotiza siempre los dos lados) |
| `TP` | 0.04 | % donde pone la salida maker |
| `TIEMPO` | 600 | Segundos esperando el TP antes de salir al mejor precio |
| `SL` | 0.5 | % en contra para salir a mercado |
| `CADA_ROI` | 1 | Horas entre rebalanceos del ROI: 1, 2, 4, 8, 12 o 24 |
| `EXPO_ROI` | 10 | Exposición total: las posiciones suman `EXPO_ROI` × `CAPITAL_ROI` (500 USDT con 50) |
| `SL_ROI` | 4 | % en contra desde la entrada que cierra cada posición (0 = sin SL) |
| `TP_ROI` | 15 | % a favor desde la entrada que cierra cada posición (0 = sin TP) |
| `USDT` | 1500 | Tamaño de cada orden del bot de volumen |
| `GASTO` | 140 | USDT que el bot de volumen puede perder en toda la corrida (se suma entre reinicios) |
| `META` | 400,000 | Volumen al que se apaga el de volumen |
| `CAPITAL_ROI` | 50 | USDT del bot de ROI (modo agresivo: 20 criptos, `--apal 10`, solo cripto) |
| `FRENO_ROI` | 40 | % de `CAPITAL_ROI` que, si se pierde, cierra todo y apaga el de ROI |
| `GRABAR` | 1 | Graba el libro de órdenes de `PAR` mientras corren (`[LIBRO]`), para medir después con `analizar_libro.py`. `GRABAR=0` lo apaga |

Si uno de los dos se apaga (meta de volumen, freno), el otro sigue corriendo.

Lo que el script cuida solo:

- **Antes de arrancar** revisa librerías, conexión con Bitget y que exista `.env` (demo/real). En real pide escribir `REAL`.
- **Si un bot se cae** (error inesperado, se fue el internet) lo vuelve a arrancar a los 30 s, hasta `MAX_REINICIOS` (10) veces. El de volumen cierra la posición que haya dejado la vuelta anterior y sigue contando el mismo gasto.
- **No reinicia** un bot que terminó a propósito: meta alcanzada, freno de pérdida o error de configuración (modo cobertura, llaves, posiciones ajenas). Los bots salen con código 0, 3 y 2 en esos casos.
- **El freno del ROI se queda puesto**: queda marcado en `portafolio_<modo>.json` y el bot se niega a reabrir posiciones aunque lo vuelvas a correr. Para empezar de cero hay que borrar ese archivo.
- **La Mac no se duerme** (`caffeinate`) y todo queda en `logs/ambos_<modo>_<fecha>.log`.

Lo que no puede cuidar: que la estrategia gane. El bot de volumen pierde ~0.04 % por vuelta por diseño (es el costo del volumen) y el de ROI puede perder hasta `FRENO_ROI`.

O en dos terminales, a mano:

```bash
# terminal 1 · volumen en ETH
python torneo/volumen.py --symbol ETHUSDT --usdt 100 --live --real
# terminal 2 · ROI en todo lo demás
python torneo/portafolio.py --capital 500 --excluir ETHUSDT --live --real
```

El bot de volumen pierde un poco siempre (el costo del boleto); el portafolio busca ganar más que eso. Los dos comparten la cuenta, así que el ROI del torneo es la suma de ambos.

### Alternativa: en 3 fases con la tarjeta de reinicio

| Fase | Fechas | Qué corre | Meta |
|---|---|---|---|
| **1. Volumen** | ahora → ~4 ene | `volumen.py` | 100,000 USDT de volumen por persona (gana 2 tarjetas más) |
| **2. Reinicio** | en cuanto llegues a 100k | nada | Si tu ROI está negativo, usa **una tarjeta de reinicio** en la página del torneo: ROI = 0 |
| **3. ROI** | después del reinicio → 11 ene | `roi.py` | Terminar con ROI > 0. Si va negativo y aún faltan más de 24 h, puedes reiniciar otra vez |

Por qué en ese orden: el bot de volumen siempre pierde un poco (es el costo del boleto). La tarjeta borra esa pérdida **del ROI del torneo**. El dinero de las comisiones sí se gasta de verdad.

**Cuánto volumen hace falta:** el 3er lugar lleva ~2.4 M y el mínimo para premio de equipo es 5 M. Con 50 personas a 100k cada una, son 5 M.

## Bot 1 · Volumen

### Cómo funciona

```
SIN POSICIÓN ──► pone COMPRA en el mejor bid + VENTA en el mejor ask (post-only = maker)
     │             si el precio se aleja más de --recotizar, las mueve
     ▼
SE LLENA UNA ──► cancela la otra y pone la salida:
     │             TP: limit post-only a entrada ± --tp %          (maker 0.02 %)
     │             SL: si va --sl % en contra, cierra a mercado     (taker 0.06 %)
     │             TIEMPO: a los --tiempo s sin TP, la salida persigue el mejor precio (maker)
     ▼
CERRADA ──► suma volumen (entrada + salida) y vuelve a empezar
```

### Parámetros

| Parámetro | Por defecto | Qué significa | Ejemplo con 1,000 USDT por orden |
|---|---|---|---|
| `--usdt` | 100 | Tamaño de cada orden (nocional) | 1,000 |
| `--apalancamiento` | 10 | Margen que aparta: tamaño ÷ apalancamiento | 1,000 ÷ 10 = 100 USDT de margen |
| `--tp` | **0.04 %** | Ganancia en precio para salir como maker | +0.40 USDT brutos, **±0 netos** tras 0.04 % de comisión |
| `--sl` | **0.5 %** | Pérdida en precio que cierra a mercado | −5 USDT − 0.80 de comisión = **−5.80** |
| `--tiempo` | **600 s** | Si no tocó el TP, sale al mejor precio del libro | ~90 % de las vueltas tocan el TP antes |
| `--recotizar` | 0.02 % | Cuánto se aleja el precio antes de mover las entradas | |
| `--perdida-max` | 10 USDT | Pérdida de la sesión que apaga el bot | |
| `--meta-volumen` | 100,000 | Volumen al que se apaga solo | |

Por qué el SL está tan lejos: cada SL paga taker (0.06 %). Con un SL lejano y salida por tiempo a los 60 s, casi todas las vueltas cierran por TP o por tiempo, como maker. Estos valores salieron de probar 64 combinaciones de TP, SL y tiempo en BTC, ETH y SOL (elegidos en la 1a mitad de 7 días y confirmados en la 2a): bajan el costo pesimista de ~49 a ~42 USDT por 100k y duplican el volumen por hora frente a los anteriores (TP 0.05 %, SL 0.3 %, 120 s).

### Cuánto cuesta (backtest, 14 días de velas de 1m, BTC y ETH)

| Supuesto | Costo por cada 100,000 USDT de volumen |
|---|---|
| Solo comisiones maker (piso) | 20 USDT |
| Neutral (llenados al azar, valores anteriores) | **25-36 USDT** |
| Pesimista (siempre se llena el lado que pierde) | **40-46 USDT** (antes 47-55) |

Con 100 USDT por orden hace ~170,000 de volumen al día; con 1,000 USDT por orden, 100,000 en ~1.5 horas. Para 100k, planea **gastar 25-45 USDT**. El costo por 100k no cambia con el tamaño de la orden: una orden más grande solo hace el volumen más rápido.

```bash
python torneo/volumen.py --backtest --dias 7 --usdt 1000      # medir
python torneo/volumen.py --usdt 1000                          # PAPEL (libro real, órdenes simuladas)
python torneo/volumen.py --live --real --usdt 1000            # REAL
python torneo/volumen.py --live --real --usdt 1000 --symbol BTCUSDT   # otro par
```

Requisitos en real: cuenta de futuros en **modo una dirección** y un solo bot por par.

## Bot 2 · ROI

### Cómo funciona

```
Cada 30 s mira las velas CERRADAS de 4H:
  EMA 20 cruza arriba de EMA 50  → abre LARGO     EMA 20 cruza abajo → abre CORTO
Con posición abierta:
  SL        entrada ∓ 3 ATR                   fijo al entrar
  TRAILING  el SL se mueve detrás del mejor cierre a 5 ATR (solo a favor, nunca regresa)
  CRUCE     si las EMAs se cruzan al revés → cierra
  TP        ninguno (por defecto)
```

**ATR** = cuánto se mueve el precio en una vela de 4H, en promedio. Hoy en BTC ~1,160 USDT, así que el SL queda ~3,500 USDT (~8 %) lejos.

### Parámetros

| Parámetro | Por defecto | Qué significa |
|---|---|---|
| `--tf` | 4H | Velas de la señal |
| `--rapida` / `--lenta` | 20 / 50 | EMAs del cruce |
| `--sl` | **3 ATR** | Distancia del stop loss inicial |
| `--tp` | **0** (apagado) | Toma de ganancia fija en ATR. Probado con 4 y 8 ATR: empeoró en todas las monedas |
| `--trailing` | **5 ATR** | El stop persigue la ganancia. Es la toma de ganancia real del bot |
| `--riesgo` | **2 %** | Lo que pierdes si toca el SL. Tamaño = capital × 2 % ÷ distancia al SL |
| `--apalancamiento` | 5 | Tope de tamaño: el bot nunca abre más de capital × apalancamiento × 0.9 |
| `--entrar-ya` | apagado | Al arrancar, entra a favor de la tendencia actual sin esperar un cruce nuevo |

Ejemplo: 200 USDT de capital, SL a 8 % → posición de 200 × 2 % ÷ 8 % = 50 USDT. Si toca el SL, pierdes 4 USDT (2 %).

### Backtest (900 días de 4H, comisión 0.06 % por lado, riesgo 2 %)

| Moneda | 1a mitad | 2a mitad | Caída máx. | Ventanas de 27 días en positivo |
|---|---|---|---|---|
| BTC | +9 % | +12 % | 16 % | 42 % |
| ETH | +27 % | +4 % | 20 % | 47 % |
| SOL | +38 % | +25 % | 11 % | 56 % |

Gana 1 de cada 3 operaciones; la ganadora promedio es 2-3 veces la perdedora. **Para el torneo:** en 27 días terminó en positivo la mitad de las veces. Por eso existe la fase 2: si se va negativo, la tarjeta de reinicio lo regresa a 0.

Estos valores se eligieron entre 144 combinaciones, y eso infla el backtest. Mídelo tú: `python torneo/roi.py --backtest`.

```bash
python torneo/roi.py --backtest                              # BTC, ETH, SOL
python torneo/roi.py --entrar-ya                             # PAPEL
python torneo/roi.py --live --real --symbol BTCUSDT          # REAL
python torneo/roi.py --live --real --symbol SOLUSDT --riesgo 1   # otra moneda, menos riesgo
```

**Importante:** el SL lo vigila el bot. Si apagas la compu, nadie cuida la posición. Ponlo también en la app (Futuros → Posiciones → TP/SL) con el precio que imprime el bot, o corre el bot en un servidor 24/7 (`guias/08-varios-bots-y-servidor.md`).

## Bot 3 · Portafolio de ROI (`portafolio.py`)

### Cómo funciona

Una vez al día, a las **16:05 UTC (10:05 CDMX)**, cuando cierra la vela diaria de Bitget:

1. **Tendencia (mitad del riesgo).** Toma los activos más líquidos de `torneo/universo_tendencia.txt`: 40 cripto y 35 RWA (oro, plata, petróleo, cobre, acciones, índices y forex). Cada uno va **LARGO si la EMA 20 está arriba de la EMA 100 en 4H**, y CORTO si está abajo. El tamaño es por **volatilidad inversa**: el oro, que se mueve poco, lleva más nocional que una altcoin, así todos aportan el mismo riesgo.
2. **Momentum (la otra mitad).** De las 100 monedas cripto con más volumen en los últimos 30 días, va **LARGO en las 20 que más subieron en 30 días y CORTO en las 20 que más cayeron**. Se recalcula cada 3 días.
3. Calcula el nocional objetivo de cada activo y manda órdenes de mercado **solo por la diferencia**. Si la diferencia es menor al 30 % de la posición o al mínimo del contrato, no opera, para ahorrar comisiones.

**No hay TP ni SL por operación.** Las salidas son las mismas señales: la tendencia se voltea o la moneda sale del top. Sí hay un **freno general**: si el portafolio pierde `--perdida-max` (15 %) del capital, cierra todo lo suyo y se detiene.

### El capital importa: perfil automático

Bitget pide un mínimo por orden: 5 USDT, y 0.01 XAU ≈ 40 USDT en oro. Con poco capital, muchas posiciones quedan bajo el mínimo. Con `--perfil auto` (el default):

| Capital | Perfil | Qué corre |
|---|---|---|
| ≥ 500 USDT | `completo` | Tendencia en 75 activos + momentum 20 largos / 20 cortos |
| < 500 USDT | `chico` | Solo tendencia en 30 activos. El momentum con pocas monedas por lado llegó a caídas de −60 % a −130 % en el backtest (liquidación) |

### Backtest (2026, con mínimos reales de cada contrato, comisión taker, `--apal 2`)

| Capital | Perfil | 2026 | Caída máx | Ventanas de 27 días en positivo | Peor ventana de 27 días |
|---|---|---|---|---|---|
| 200 | chico | +9.8 % | −4.7 % | 59 % | −2.6 % |
| 200 | chico, `--apal 3` | +23.2 % | −13.2 % | 57 % | −6.9 % |
| 500 | completo | **+51.0 %** | **−11.9 %** | **70 %** | −6.4 % |
| 1000 | completo | +43.8 % | −11.0 % | 71 % | −7.8 % |

Con 500 USDT, los meses de 2026 fueron: ene −4.1 %, feb +12.5 %, mar +4.9 %, abr +3.3 %, may +11.3 %, jun +9.3 %, jul −5.3 %, ago −2.4 %, sep +3.9 %, oct −5.7 %, nov +21.2 % y dic +2.7 %.

**Límites:** los RWA solo tienen ~1 año de historia. El backtest no incluye el funding (los cortos de momentum pueden pagarlo) ni las monedas deslistadas. Genera poco volumen (~2–6k al mes): el volumen es trabajo del Bot 1.

### Parámetros

| Parámetro | Default | Qué hace |
|---|---|---|
| `--capital` | 200 | USDT que administra este bot. Lo demás de la cuenta queda para el bot de volumen |
| `--excluir` | — | Pares que **no** toca. Pon aquí el par del bot de volumen |
| `--solo-cripto` | — | No opera oro, plata, petróleo, acciones ni forex (excluye toda la lista RWA) |
| `--apal` | 2 | Exposición: 2 = el portafolio "normal" ×2. Con 3, el resultado y la caída suben ~50 % |
| `--perfil` | auto | `auto`, `chico`, `completo` o `manual` (respeta los parámetros de abajo tal cual) |
| `--tend-n`, `--mom-n` | 75, 20 | Activos de tendencia y monedas por lado en momentum (perfil `manual`) |
| `--perdida-max` | 15 | % del capital para cerrar todo y parar |
| `--apal-simbolo` | 10 | Apalancamiento que se fija en cada par (solo define el margen; la exposición la decide `--apal`) |
| `--ahora` | — | Rebalancea al arrancar sin esperar a las 16:05 UTC |
| `--adoptar` | — | Administrar posiciones que ya estaban abiertas. Sin esto, el bot se niega a arrancar si encuentra posiciones ajenas |

```bash
python torneo/portafolio.py --backtest --capital 500             # backtest con tu capital
python torneo/portafolio.py --backtest --comparar --capital 200  # chico vs completo, apal 2 vs 3
python torneo/portafolio.py --capital 500 --excluir ETHUSDT --ahora   # PAPEL: precios reales, órdenes simuladas
python torneo/portafolio.py --capital 500 --excluir ETHUSDT --live --real
```

El estado (qué posiciones son suyas) se guarda en `data/torneo/portafolio_{papel,demo,real}.json` (uno por modo, para que demo y real no se mezclen). Si apagas el bot, las posiciones siguen en Bitget, y al volver a correrlo las retoma. El backtest necesita los datos de `herramientas/descargar_datos.py` (4H de los activos de `universo_tendencia.txt` y 1D de todos).

### Modo agresivo: cuenta de 50 USDT, solo cripto, 10x

Para buscar un **% de ROI alto en una cuenta chica separada**, a cambio de mucho más riesgo. Solo tendencia (sin momentum), en las 20 criptos más líquidas, con `--apal 10` y apalancamiento 10x en cada par.

```bash
python torneo/portafolio.py --capital 50 --solo-cripto --perfil manual --tend-n 20 --apal 10 \
  --peso-mom 0 --redondeo 0.75 --perdida-max 40 --ahora              # PAPEL
python torneo/portafolio.py --capital 50 --solo-cripto --perfil manual --tend-n 20 --apal 10 \
  --peso-mom 0 --redondeo 0.75 --perdida-max 40 --live --real        # REAL
```

Backtest con 50 USDT, solo cripto (40 monedas con 4H), mínimos reales, comisión taker, sin funding:

| Variante | Todo (abr 2024 → hoy) | Caída máx. | 2026 | Caída 2026 | Peor ventana de 27 días | Exposición real |
|---|---|---|---|---|---|---|
| 20 monedas, apal 5 | +30 % | −9 % | +29 % | −9 % | −7 % | 0.5x |
| 10 monedas, apal 5 | +67 % | −31 % | +41 % | −31 % | −23 % | 1.1x |
| **20 monedas, apal 10** | **+189 %** | **−58 %** | **+124 %** | **−58 %** | **−33 %** | **2.2x** |
| 10 monedas, apal 10 | +184 % | −73 % | +137 % | −73 % | −41 % | 2.7x |
| 5 monedas, apal 10 | +259 % | −139 % (liquida) | +242 % | −91 % | −68 % | 3.5x |

- `--apal 10` no significa 10x de exposición real: con 50 USDT, 12 de las 20 posiciones quedaban bajo el mínimo de Bitget y el bot abría ~8 posiciones por ~45 USDT (~0.9x). `--bruto 10` (`EXPO_ROI`) reparte exactamente 10 × capital entre las 20.
- **SL/TP por posición** (`--sl-pos`, `--tp-pos`): se revisan cada 2 min contra el precio de entrada; al tocarse se cierra a mercado y esa moneda no se reabre en el mismo lado hasta que su tendencia cambie.
- Backtest 18 ene – 17 dic 2026, velas de 1H, 20 criptos, 50 USDT, rebalanceo cada hora, ventanas de 28 días:

  | Exposición | SL / TP | Mediana 28 d | Peor 28 d | Ventanas positivas | Ventanas que tocan el freno −40 % |
  |---|---|---|---|---|---|
  | 3x | sin | +4.3 % | −35 % | 53 % | 0 % |
  | 5x | SL 8 % | +9.4 % | −46 % | 52 % | 4 % |
  | 10x | sin | +7.4 % | −58 % | 54 % | 20 % |
  | **10x** | **SL 4 % · TP 15 %** | −2.3 % | −46 % | 46 % | **7 %** |
  | 10x | SL 8 % | +11.0 % | −60 % | 53 % | 30 % |
  | 10x | TP 6 % (cualquier SL) | −10 a −45 % | −90 % | 44-52 % | 39-56 % |

  Un TP corto destruye la estrategia: la tendencia gana con pocas monedas que se mueven mucho, y el TP las corta. Ningún SL/TP subió el porcentaje de meses ganadores por encima de ~54 %; a 10x, SL 4 % / TP 15 % es el que menos veces activa el freno. Rebalancear cada 1 h o cada 4 h dio casi lo mismo (la señal es de 4H). Backtest ≠ futuro.
- En 27 días terminó positivo solo la **mitad** de las veces. Es una apuesta de alta varianza: puede terminar en +50 % o en −30 %.
- `--perdida-max 40` cierra todo y detiene el bot si pierde 40 % (el backtest no lo modela).
- La tendencia en cripto va casi toda en la misma dirección (hoy: 7 cortos), así que no está diversificada.
- Los parámetros se eligieron viendo el backtest completo: los resultados reales serán peores.

## Checklist para cada miembro

1. Unirse al equipo CriptoUNAM (código **8N38YYRS**) con ≥ 100 USDT en futuros.
2. API key con permiso de **trading de futuros**, sin retiros (`guias/02-api-key-demo.md`).
3. Futuros en **modo una dirección**.
4. Correr cada bot en **papel** 10 minutos antes de usar `--live --real`.
5. Correr `volumen.py` en un par y `portafolio.py --excluir <ese par>` al mismo tiempo.
6. Nunca dos bots en el mismo par: comparten la posición de Bitget.

## ¿Y estrategias de 1m, 5m o 15m para el ROI?

Probadas el 16 dic 2026 con `herramientas/corto_plazo.py` y `herramientas/corto_tendencia.py`. Monedas: BTC, ETH, SOL y XRP. Datos: 90 días de velas de 1m y 365 días de velas de 15m.

| Qué se probó | Resultado |
|---|---|
| 8 familias en 1m, 5m y 15m (cruce EMA, Donchian, RSI(2), Bollinger, VWAP, apertura de NY, momentum, vela gigante) | Varias tienen ventaja **antes** de comisiones (la reversión con Bollinger en 1m, sobre todo). Ninguna aguanta comisión taker en las 4 monedas y las 2 mitades. Con maker, la mejor fue la ruptura de la apertura de NY en 15m, y aun así perdió en BTC |
| Entradas de 5m y 15m solo a favor de la tendencia de 4H, con TP y SL en ATR (252 combinaciones) | En los últimos 90 días, "tocar la EMA 20 de 15m" con TP 5 ATR y SL 3 ATR ganó en las 4 monedas |
| **La misma regla en los 9 meses anteriores**, que no se usaron para elegirla | **BTC −46 %, ETH −75 %, XRP −55 %**, SOL +34 %. Era la racha de tendencia de los últimos 90 días, no una ventaja |
| Selección estricta: elegir con los 9 meses viejos (166 combinaciones de 15m) y probar en los 3 recientes | **Ninguna** ganó en las 4 monedas durante la selección. Solo 5 ganaron en 3 de 4, y en la prueba se partieron a la mitad |

**Conclusión:** en 1m, 5m y 15m la ventaja por operación es más chica que la comisión (0.04 % ida y vuelta con maker). Lo que parece ganador en un periodo se cae en el siguiente. En temporalidades cortas solo sirve el bot de volumen, que sabe que paga y paga lo mínimo. Para el ROI sigue siendo mejor el bot de 4H.

Para reproducirlo:

```bash
python herramientas/descargar_datos.py --symbols BTCUSDT,ETHUSDT,SOLUSDT,XRPUSDT --interval 1m --days 90
python herramientas/corto_plazo.py            # 8 familias × 1m/5m/15m, bruto / maker / taker
python herramientas/corto_tendencia.py        # entradas cortas a favor de la tendencia de 4H
```

## ROI de 20 USDT a 20x con TP de +10 a +20 % (probado el 18 dic 2026)

Posiciones de 20 USDT de margen a 20x (400 de posición), máximo 5 abiertas (100 USDT). TP y SL en % del margen. 10 monedas, velas de 5m, un año. Entrada a mercado.

| Entrada | Mejor ajuste | Año | Monte Carlo 25 días (100 USDT) |
|---|---|---|---|
| Ruptura de la apertura de NY (30 min) | TP +20 % · SL −50 % | −733 USDT (gana el 71 % de las operaciones) | gana en 32 % de los caminos, pierde ≥ 50 en 69 % |
| Tendencia 4H + barrida de liquidez | TP +20 % · SL −50 % | −948 | gana 35 %, pierde ≥ 50 en 79 % |
| Tendencia 4H (la del bot ROI) + cruce EMA 20 | TP +20 % · SL −50 % | −1,184 | gana 30 %, pierde ≥ 50 en 82 % |
| Al azar (referencia) | TP +20 % · SL −50 % | −3,142 | gana 13 % |

Con TP +20 % y SL −50 % hay que acertar ~72 % solo para empatar, y las comisiones (0.32 USDT por vuelta con 400) se comen el resto. Ninguna de las 60 combinaciones ganó en el año. Las entradas sí le ganan al azar, pero no a la comisión.

## Grid y martingala (probado el 18 dic 2026)

Cuenta de 300 USDT, las 335 ventanas de 25 días del último año en BTC y ETH (5m). Es un Monte Carlo histórico: cada ventana es un "mes" posible.

| Qué | Promedio por 25 días | Meses que ganan | Meses que queman la cuenta | Volumen por 25 días |
|---|---|---|---|---|
| Grid con martingala (escalera del XCS_Grid), ETH, base 5, paso 1 % | +18 | 99 % | 0 % (peor mes −31) | ~6k |
| Igual, ETH, base 5, paso 0.6 % | +24 | 99 % | 1.2 % | ~22k |
| Igual, BTC, base 5, paso 0.6 % | +15 | 98 % | 0.3 % | ~10k |
| Grid con martingala, base 10–20 | de −154 a +31 | 34–93 % | 6–66 % | 7k–145k |
| Grid plano (niveles iguales) | de −16 a −1 | 39–58 % | 0 % | 1k–20k |
| Martingala clásica (duplica al perder) | de −141 a −13 | 0–60 % | hasta 99 % | 19k–254k |

El grid con martingala de base chica es lo único que dio ganancia en el año, pero su riesgo está en la cola: casi todos los meses gana poco y un mes malo se lleva toda la cuenta (el propio README del repo Forex vio quemarse el XCS_Grid en 2-3 de 6 trimestres de oro). Además casi no hace volumen.

### `torneo/martingala.py`: el grid con martingala en BTC (Bitget)

En BTC la orden mínima es 0.0002 BTC (~9 USDT a 44k), así que la base de 5 no se puede. Se volvió a probar con base 9 y 13,
paso 0.6–1.5 %, 12/16/24 escalones y un **freno** que cierra todo a mercado al perder 30, 50 o 100 % de los 300 USDT
(`data/resultados/grid_btc.py`, mismas 335 ventanas de 25 días):

| Base · paso · escalones · freno | Promedio | Mediana | Meses que ganan | Tocan el freno | Peor mes | Últimos 25 días | Volumen |
|---|---|---|---|---|---|---|---|
| **9 · 0.8 % · 16 · −150 USDT (default)** | **+10** | **+17** | **90 %** | **9 %** | **−165** | **+92** | ~9.5k |
| 9 · 0.6 % · 16 · −150 | +7 | +18 | 87 % | 12 % | −170 | +102 | ~16k |
| 9 · 0.6 % · 24 · sin freno | +11 | +20 | 93 % | 6 % (cuenta entera) | −300 | +102 | ~18k |
| 13 · 0.6 % · 24 · sin freno | +21 | +29 | 92 % | 6 % (cuenta entera) | −300 | +147 | ~25k |
| 9 · 1 % · 16 · −150 | −13 | +13 | 82 % | 17 % | −191 | −175 | ~6k |
| 9 · 1.5 % · cualquiera | de −40 a −12 | +5 a +8 | 67–87 % | 7–29 % | −300 | — | ~2k |

16 escalones de base 9 suman ~4,500 USDT por lado: es lo que cabe con 300 USDT a 20x. Con 24 escalones la escalera llega a
~15,000 y no habría margen. En BTC el paso de 1 % o más pierde (en ETH no), así que el default es 0.8 %.

```bash
caffeinate -i .venv/bin/python torneo/martingala.py                                   # PAPEL
caffeinate -i env BITGET_DEMO=1 .venv/bin/python torneo/martingala.py --live          # DEMO (pruébalo aquí primero)
caffeinate -i env BITGET_DEMO=0 .venv/bin/python torneo/martingala.py --live --real   # REAL
# opciones: --base 9 --paso 0.8 --niveles 16 --freno 150 --apal 20 --cerrar-al-salir --nueva
```

- **Necesita la cuenta en modo cobertura** (un largo y un corto a la vez). El bot de volumen pide modo una dirección y el modo
  es de toda la cuenta: córrelo en **otra cuenta** (otro miembro del equipo).
- Escalones y TP viven en Bitget como órdenes limit post-only; si apagas el bot se quedan ahí y al volver las retoma
  (estado en `logs/martingala_<par>_<modo>.json`). El freno sí lo vigila el bot: si se cae, no hay freno.
- Las órdenes en modo cobertura no se han probado contra Bitget: córrelo primero en DEMO y revisa que abra los dos lados
  y que el TP cierre el lado correcto.

## Market maker puro en real (18 dic 2026): cuánto cuesta y si conviene esperar más

Primera corrida real (08:57–09:18, órdenes de 500, TP 1 tick, `TIEMPO=15`, `RECOTIZAR=0.003`): 51,474 de volumen,
la cuenta bajó 18.19 USDT → **~35 USDT por cada 100k** (en papel salía 26). 34 salidas por TP costaron −2.25 en total
(casi solo comisión) y 22 salidas por tiempo −14.21: ahí se va el dinero, en las entradas donde el precio sigue en contra.

Con el libro grabado se armó un simulador igual al bot (`data/resultados/mm_sim.py`, fila de órdenes y persecución de la
salida). Sobre esa misma corrida da 34 por cada 100k, casi lo real. Con las 20.6 h del 17 dic, 96 combinaciones:

| TP | TIEMPO | RECOTIZAR | Costo por 100k | Volumen por hora (simulado) |
|---|---|---|---|---|
| 1 tick | 15 s | 0.003 % (el actual) | **30.8** | 130k |
| 1 tick | 30 / 60 / 120 s | 0.003 % | 31.3 / 31.2 / 32.1 | 95k / 70k / 51k |
| 1 tick | 300 / 600 s | 0.003 % | 32.2 / 32.7 | 39k / 34k |
| 1 tick | 15 s | 0.01 / 0.02 / 0.05 % | 30.9 / 31.1 / 31.1 | ~128k |
| 0.005–0.02 % | 30–600 s | cualquiera | 30.3 – 35 | 29k – 113k |

Darle más tiempo o recotizar más lento **no** baja el costo: las salidas por tiempo pierden más y aparecen SL, y el volumen
cae a la mitad o menos. El ajuste actual está entre los más baratos y es el que más volumen hace. El costo es estructural:
20 de comisión + ~10–15 porque el precio sigue en contra después de llenar. Cuentas reales: 300k ≈ 105 USDT, 1M ≈ 350.

## Gráfico con análisis técnico (`herramientas/grafico.py`)

```bash
.venv/bin/python herramientas/grafico.py BTCUSDT                       # 4H, 300 velas, se abre en el navegador
.venv/bin/python herramientas/grafico.py PIPPINUSDT --tf 1H --velas 500
.venv/bin/python herramientas/grafico.py BTCUSDT --tf 1m --velas 60 --log logs/ambos_real_20261218_085749.log --sin-patrones
.venv/bin/python herramientas/grafico.py --scan                        # monedas con ±35 % en 24 h ahora, con su z de 4H
```

Velas con EMA 20/50/200, RSI, soportes y resistencias (pivotes que se repiten, con cuántos toques), Fibonacci del tramo
entre el máximo y el mínimo recientes, máximo/mínimo de la ventana, canal de regresión ±2σ con su z, y patrones
(envolventes, martillo, estrella fugaz, doble techo/piso, ruptura del rango de 50 velas, RSI extremo). Con `--log`
dibuja encima cada entrada (B/S) y salida del bot con su resultado. Solo datos públicos; escribe `logs/grafico_<par>_<tf>.html`.
Los patrones son descriptivos: en los backtests ninguno ganó solo después de comisiones.

## Desplegar: volumen full con el capital protegido (19 dic 2026)

`ambos.sh` ya trae por defecto el market maker puro (órdenes de 500, TP 1 tick, 15 s, recotiza 0.003 %, revisa cada 0.5 s).
Tres protecciones nuevas para que el volumen no se coma la cuenta:

| Variable | Qué hace |
|---|---|
| `GASTO` | tope de pérdida de toda la corrida; al llegar, el bot se apaga (default 90) |
| `GASTO_DIA` | tope por día: al llegar cierra su posición, cancela y vuelve solo a las 00:00. Reparte el gasto en los días que quedan |
| `PISO` | si el saldo de la cuenta (con todo y el ROI) baja de ese número, el de volumen cierra y se apaga |
| `EXTRAS=1` | corre también `caja.py` (BTC/ETH) y `pump.py` en PAPEL, para ir midiéndolos sin dinero |

```bash
# volumen full: ~100k por día por ~35 USDT, nunca más de 35 por día, la cuenta nunca abajo de 180
FASE=volumen GASTO_DIA=35 GASTO=300 META=2500000 PISO=180 EXTRAS=1 bash torneo/ambos.sh --real
# volumen + ROI de portafolio en la misma cuenta (el ROI no toca el par del volumen)
GASTO_DIA=35 GASTO=300 META=2500000 PISO=180 EXTRAS=1 bash torneo/ambos.sh --real
```

Se probó pausar el market maker cuando el precio se mueve rápido (data/resultados/mm_pausa.py): baja el costo de 30.8 a
~29.8 por cada 100k pero hace la mitad del volumen por hora. No se usa.

## Lo que de verdad aguanta (18 dic 2026, tarde)

- **Rangos de 15m, perfil de volumen y mapa de liquidaciones estimado**, todos con órdenes limit en los extremos: ninguna
  variante con suficientes operaciones gana después de comisiones (pestaña "Rangos, perfil de volumen y liquidaciones").
- **Martingala, prueba fuera de muestra**: eligiendo el ajuste con la 1a mitad del año y midiéndolo en la 2a, el promedio
  por moneda fue −2.9 USDT por 25 días (BTC −3.0, mediana +14, gana el 85 % de los meses). O sea: gana seguido y poco y
  a veces pierde mucho; su esperanza es cercana a cero, no una ganancia segura. LINK fue la única que aguantó (+28.7).
- **Corto tras pump (+35 % y z > 2)**: +21 puntos base por operación entrando en el mismo segundo del cierre de 4H, ~0
  entrando 1 minuto tarde y −32 entrando 5 minutos tarde. En el primer minuto tras el cierre el precio llega en promedio
  a −1.1 %. Para saber si se puede capturar en real está `torneo/pump.py`, que lo mide en PAPEL al segundo del cierre:

```bash
caffeinate -i .venv/bin/python torneo/pump.py            # papel, no manda órdenes; cierres 18, 22, 02, 06, 10 y 14 h CDMX
.venv/bin/python torneo/pump.py --resumen                # cómo va
.venv/bin/python torneo/pump.py --ahora --umbral 15      # prueba con el precio actual (no guarda nada)
```

## ¿Puede el libro de órdenes hacer ganar al bot de volumen?

Cada vuelta maker → maker paga 0.04 %. Para que salga positiva, el precio tiene que moverse más que eso a favor, y con velas de 1m no encontramos cómo predecirlo. La siguiente apuesta es el **libro de órdenes** (cuánto hay esperando para comprar y vender) y el **flujo** de compras y ventas a mercado, que es lo que usan los market makers profesionales. Eso no viene en las velas: hay que grabarlo.

```bash
# 1. grabar (solo datos públicos, no toca tu cuenta). caffeinate evita que la Mac se duerma
caffeinate -i python herramientas/grabar_libro.py --symbols ETHUSDT,BTCUSDT,SOLUSDT
# 2. medir (cuando haya al menos un día; mejor varios)
python herramientas/analizar_libro.py --symbol ETHUSDT
```

El análisis dice (1) cuánto se mueve el precio a 5, 15, 30 y 60 s después de que el libro se carga hacia un lado, y (2) cuánto gana o pierde el bot si solo cotiza del lado que dice la señal, con llenados conservadores (la orden entra al final de la fila de su precio). Se elige con la primera mitad del tiempo y se confirma con la segunda. **Si la segunda mitad no sale positiva, la respuesta es no.**

`analizar_libro.py` también entrena una **IA sencilla** (regresión ridge con numpy) que combina todas las señales y el movimiento de los últimos 10 y 30 s para predecir los próximos 15 s. Se entrena solo con la primera mitad y se califica en la segunda, igual que las demás.

Primera lectura (10 minutos de ETH, demasiado poco para concluir): las señales del libro movían el precio ~0.01 % a favor, la cuarta parte de lo que se necesita.

## Estrategias de portafolio: cripto + oro, acciones y forex

Probadas el 16 dic 2026 con `herramientas/estrategias_futuros.py`. Bitget tiene 923 perpetuos USDT-M. Unos 460 son "RWA" (oro XAU, plata XAG, petróleo CL, acciones como NVDA y QQQ, forex como EURUSD y USDJPY), pagan la misma comisión y **cuentan para el volumen del torneo**. Todas las pruebas cobran comisión taker (0.06 %) en cada cambio de posición.

| Familia | Qué hace | Resultado | ¿Sirve? |
|---|---|---|---|
| **Tendencia multi-activo** | 75 activos (40 cripto + 35 RWA). Largo o corto según EMA 20 vs EMA 100 de 4H, con peso por volatilidad inversa y rebalanceo diario | 2026 (con 10–35 RWA vivos): **+31.6 %, Sharpe 1.63, caída máx −9 %, 10 de 12 meses positivos**. Las 4 combinaciones de EMA ganan; no depende de un parámetro afinado | ✅ |
| **Momentum entre monedas** | Cada 3 días: largo en el 20 % que más subió en 30 días, corto en el 20 % que más cayó. Universo: las 100 con más volumen en los 30 días previos (sin mirar al futuro) | Sharpe 1.38 en la mitad de selección y **1.33 en la de prueba**. Casi todas las variantes de 14 y 30 días ganan en las dos mitades. Caídas de hasta −20 % | ✅ con cuidado |
| Cobro de funding | Corto en los perpetuos con el funding más alto | El cobro es 5–8 % en 90 días, pero esas monedas suben y el precio se come todo. **Negativo fuera de muestra**, caídas de 30–40 % | ❌ |
| Corto a listados nuevos | Corto el día 1 tras el listado, salir a los 14–30 días | +6–9 % medio por operación y gana 2 de cada 3, pero una sola puede duplicar el precio (−100 %), el SL destruye la ventaja, el funding en esos pares cuesta 7–32 % al mes y hay un listado nuevo cada mes o dos | ❌ para el torneo |

**Combinando tendencia + momentum** (correlación 0.06, mismo riesgo cada una), 2026: **+26.6 % con Sharpe 1.89, caída máxima −4.5 %**, 9 de 12 meses positivos y 73 % de las ventanas de 27 días en positivo, con apalancamiento efectivo <1x. Con 3x el resultado y la caída se triplican aproximadamente.

**Límites honestos:**

- Los RWA casi no existían antes de mediados de 2025, así que la tendencia multi-activo solo tiene **un año** de prueba con diversificación real.
- Faltan las monedas deslistadas (no hay datos públicos), y el momentum no descuenta funding.
- **Ninguna estrategia genera volumen gratis.** Cada 100k de volumen cuestan al menos 20 USDT en comisión maker. Tendencia + momentum rotan ~0.15× el capital por día: con 200 USDT a 3x son ~2.7k de volumen al mes. Lo que sí puede hacer es **ganar para pagar** el bot de volumen: con ~6 % al mes esperado a 3x, se necesitan ~500 USDT en la estrategia por cada 100k de volumen al mes para que el balance no baje (en expectativa; un mes malo puede perder).

Para reproducirlo:

```bash
python herramientas/descargar_datos.py --symbols <lista> --interval 4H --days 730
python herramientas/descargar_datos.py --symbols <todos> --interval 1D --days 1000
python herramientas/estrategias_futuros.py tendencia   # cripto, rwa y todo junto
python herramientas/estrategias_futuros.py momentum    # --universo 100
python herramientas/descargar_funding.py simbolos.txt
python herramientas/estrategias_futuros.py funding
python herramientas/estrategias_futuros.py listados
```
