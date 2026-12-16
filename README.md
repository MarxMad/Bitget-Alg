# Bitget-Alg · Trading algorítmico con la API de Bitget

Bots de trading algorítmico para **Bitget** en Python: crear tu API key, conectarla, hacer un backtest honesto y correr bots que operan solos **en tu cuenta real de Bitget con poco dinero** (y en papel para probar antes).

Es el repo del **Taller de Trading Algorítmico CriptoUNAM × Bitget** (15 de diciembre de 2026) y está pensado para que lo uses **como base de tus propios proyectos**.

<p align="center"><img src="guias/img/qr-repo.svg" width="160" alt="QR a este repositorio"><br><sub>github.com/MarxMad/Bitget-Alg</sub></p>

> ⚠️ Material educativo, no asesoría financiera. Operar tiene riesgo de pérdida. La mayoría de las estrategias de este repo **no tienen ventaja** después de comisiones, y el repo lo documenta: ese es justo el aprendizaje.

## Contenido

- [⚡ Comandos importantes](#-comandos-importantes) · [🚀 El ejemplo corto del taller: 5 bots en 5 minutos](#-el-ejemplo-corto-del-taller-5-bots-en-5-minutos)

1. [Qué necesitas](#1-qué-necesitas)
2. [Instalación](#2-instalación)
3. [Tutorial: saca tu API key de Bitget](#3-tutorial-saca-tu-api-key-de-bitget)
4. [Prueba la conexión](#4-prueba-la-conexión)
   - [¿Dónde está el algoritmo?](#dónde-está-el-algoritmo)
5. [Corre el bot en tu cuenta real](#5-corre-el-bot-en-tu-cuenta-real)
   - [¿Qué estrategia correr en real?](#qué-estrategia-correr-en-real)
6. [Varios bots, horario y servidor 24/7](#6-varios-bots-horario-y-servidor-247)
7. [Haz un backtest](#7-haz-un-backtest)
8. [Estrategias base](#estrategias-base-construye-sobre-ellas)
9. [Mejora tus estrategias con Claude Code](#mejora-tus-estrategias-con-claude-code)
10. [Usa este repo como base para tus desarrollos](#usa-este-repo-como-base-para-tus-desarrollos)
11. [Practicar sin dinero: Demo](#practicar-sin-dinero-demo)
12. [Errores comunes](#errores-comunes)
13. [Torneo de trading Bitget](#torneo-de-trading-bitget-equipo-criptounam)

Guías detalladas, paso a paso: [`guias/`](guias/README.md).

## ⚡ Comandos importantes

Cuenta **real** (`BITGET_DEMO=0` en `.env`). Antes de cada sesión: `source .venv/bin/activate` (Windows: `.venv\Scripts\activate`).

| Para qué | Comando |
|---|---|
| Revisar tu API key y ver tu saldo (solo lee) | `python herramientas/check_conexion.py` |
| Probar en papel, sin órdenes | `python bot.py` |
| **Un bot real, 10 USDT** | `python bot.py --live --real --usdt 10` |
| Un bot real que cierra su posición al salir | `python bot.py --live --real --usdt 10 --cerrar-al-salir` |
| Real con otra estrategia y mercado | `python bot.py --estrategia tendencia --tf 4H --symbol ETHUSDT --live --real --usdt 10` |
| Real solo en horario de oficina | `python bot.py --live --real --usdt 10 --horario 09:00-16:00 --dias lun-vie` |
| **Demostración del taller: 5 EMAs que abren en segundos** | `python flota.py --emas --modo real` |
| Cuánto capital pide una flota | `python flota.py --emas --capital` · `python flota.py --capital` |
| Varios bots reales (tu lista en `flota.txt`) | `python flota.py --modo real` |
| ¿Le gana al azar? (sin llaves) | `python backtest.py --estrategia tendencia --tf 4H --dias 900 --azar 20` |
| Comparar todas las estrategias | `python backtest.py --todas` |
| Detener | `Ctrl+C` (con `--cerrar-al-salir` también cierra la posición) |
| Confirmar en Bitget | **Futuros → USDT-M → pestaña Posiciones** |

> Los comandos con `--real` operan **dinero de verdad**. Empieza con 10 USDT por bot y nunca actives el permiso de retiro en tu key.

## 🚀 El ejemplo corto del taller: 5 bots en 5 minutos

Ya instalado el repo y con tu key en `.env` ([pasos 2 a 4](#2-instalación)):

```bash
source .venv/bin/activate
python herramientas/check_conexion.py      # 1. tu key funciona y ves tu saldo
python flota.py --emas --capital           # 2. cuánto pide: ~30 USDT de margen para 5 bots de 10 USDT
python flota.py --emas                     # 3. en papel: mira cómo deciden (Ctrl+C para salir)
python flota.py --emas --modo real         # 4. REAL: 5 posiciones abiertas en segundos
```

Antes de abrir nada, en modo real la flota revisa tu margen libre:

```
Margen libre en tu cuenta 371.48 USDT · la flota pide 30.05 USDT (24.04 de margen + lo que pueden perder antes de sus frenos)
ema-btc  ┃ 10:46:59 │  ✔ ABRO CORTO  0.0002 BTCUSDT a mercado · orden 1234…
ema-eth  ┃ 10:47:00 │  ✔ ABRO CORTO  0.01 ETHUSDT a mercado · orden 1234…
ema-sol  ┃ 10:47:00 │  ✔ ABRO LARGO  0.1 SOLUSDT a mercado · orden 1234…
ema-xrp  ┃ 10:47:00 │  ✔ ABRO LARGO  13 XRPUSDT a mercado · orden 1234…
ema-doge ┃ 10:47:01 │  ✔ ABRO LARGO  223 DOGEUSDT a mercado · orden 1234…
ema-btc  ┃ 10:47:21 │ BTCUSDT 44,910.000 │ EMA9 44,900.888 · EMA21 44,909.895 │ señal ▼ CORTO │ en corto +0.004 USDT
ema-xrp  ┃ 10:47:21 │ XRPUSDT 0.74490 │ EMA9 0.74471 · EMA21 0.74452 │ señal ▲ LARGO │ en largo -0.001 USDT
```

Confírmalo en Bitget: **Futuros → USDT-M → pestaña Posiciones**. `Ctrl+C` detiene los 5 (las posiciones siguen abiertas: ciérralas en la app, o agrega `--cerrar-al-salir` a cada línea de `flota.emas.txt`).

Lo nuevo para el taller:

| Mejora | Qué ves |
|---|---|
| `flota.py --emas` | 5 bots de `cruce_ema` en 1m (BTC, ETH, SOL, XRP, DOGE): abren en su primer ciclo |
| Más decimales | Precios con un decimal más (`44,910.000`, `0.74490`) y ganancias con 3 (`+0.004 USDT`): se ve cada movimiento |
| Revisión de margen | Antes de operar en real, la flota compara tu margen libre con lo que pide |
| Sin margen, sin caídas | Si Bitget rechaza una orden por saldo, ese bot avisa y reintenta en 5 min; los demás siguen |
| Horario | `--horario 09:00-16:00 --dias lun-vie` en cualquier línea |

### ¿Y si mi cuenta no tiene margen para las 5 órdenes?

| Margen libre | Qué pasa |
|---|---|
| Alcanza todo (margen + pérdidas hasta los frenos) | Arranca normal |
| Alcanza para abrir, pero sin colchón | Avisa `⚠` y arranca |
| No alcanza para abrir todas | **No arranca** y te dice qué hacer. Con `--forzar` arranca de todos modos |

Con `--forzar`, o si el margen se acaba mientras corre, Bitget rechaza la orden del bot que ya no cabe. Ese bot muestra
`✖ SIN MARGEN … Reintento en 5 min.`, no abre nada y no se cae; los que sí abrieron siguen operando normal. Para que quepan
todos: baja `--usdt`, sube `--apalancamiento`, quita bots de la lista o agrega saldo. Si tu key no tiene permiso de
lectura, la flota no puede ver tu saldo: avisa y no revisa.

### Estadísticas de la flota de EMAs

Backtest de `cruce_ema` en velas de 1 minuto, últimos 3 días, comisión 0.06 % por lado (`python backtest.py --estrategia cruce_ema --tf 1m --dias 3 --symbol BTCUSDT`):

| Mercado | Operaciones (3 días) | Por hora | Ganadoras | Resultado sobre la posición | Con 10 USDT |
|---|---|---|---|---|---|
| BTCUSDT | 204 | 2.8 | 18 % | −22.8 % | −2.28 USDT |
| ETHUSDT | 200 | 2.8 | 18 % | −23.4 % | −2.34 USDT |
| SOLUSDT | 225 | 3.1 | 17 % | −30.7 % | −3.07 USDT |
| XRPUSDT | 218 | 3.0 | 14 % | −29.0 % | −2.90 USDT |
| DOGEUSDT | 209 | 2.9 | 19 % | −28.0 % | −2.80 USDT |
| **Los 5** | **1,056** | **~15** | | | **−13.39 USDT en 3 días** |

Cómo leerlo:

- **La pérdida es casi exactamente la comisión.** Cada operación paga 0.12 % (entrar y salir): 204 operaciones × 0.12 % = 24.5 %, y BTC perdió 22.8 %. La regla no gana ni pierde por sí sola; lo que se come el resultado es operar tanto.
- **Para una demo de una hora:** ~15 operaciones entre los 5 bots, unos **0.20 USDT** de comisiones. Barato para verlo funcionar; caro para dejarlo días.
- **Solo 1 de cada 5 operaciones gana**, pero las ganadoras son más grandes: es lo normal en seguimiento de tendencia.
- **Para dejar corriendo** usa `tendencia` en 4H: unas 2 operaciones al mes y la única que ganó en entrenamiento y prueba ([tabla completa](#qué-estrategia-correr-en-real)).

---

## 1. Qué necesitas

| | Para qué |
|---|---|
| Cuenta de Bitget **con KYC y 2FA** | Sin verificación Bitget no acepta órdenes ([guía 0](guias/00-antes-del-taller.md)) |
| Cuenta en modo **Cuenta Unificada (UTA)** | Este repo usa la API v3, que es la de UTA |
| Python **3.10 o mayor** (recomendado 3.12) | `python3 --version` |
| Git | `git --version` |
| Un editor: [VS Code](https://code.visualstudio.com) con la extensión *Python* | Abre la carpeta del repo con **File → Open Folder** |
| 10 a 20 USDT *(solo para operar en real)* | Cada orden del taller es de 10 USDT. Si no quieres arriesgar nada, usa [Demo](#practicar-sin-dinero-demo) |

¿Te falta Python o Git? macOS: `brew install python git` · Windows: [python.org](https://www.python.org/downloads/) (marca **Add Python to PATH**) y [git-scm.com](https://git-scm.com) · Linux: `sudo apt install python3 python3-venv git`.

## 2. Instalación

1. Haz **Fork** de este repo en GitHub (botón *Fork*, arriba a la derecha). Así tus cambios quedan en tu cuenta.
2. Clónalo e instala todo en un paso:

```bash
git clone https://github.com/TU-USUARIO/Bitget-Alg.git   # o https://github.com/MarxMad/Bitget-Alg.git
cd Bitget-Alg
bash scripts/setup.sh
# Windows (PowerShell): powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

`setup.sh` crea el entorno virtual `.venv`, instala `requirements.txt` y copia `.env.example` a `.env`.

<details>
<summary>Instalación manual (si el script falla)</summary>

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
```
</details>

> ### ⚠️ Antes de cada comando: activa el entorno
>
> ```bash
> source .venv/bin/activate          # macOS / Linux
> .venv\Scripts\Activate.ps1         # Windows (PowerShell)
> ```
>
> Hazlo **cada vez que abras una terminal nueva**, dentro de la carpeta del repo. Sabrás que está activo porque la línea empieza con `(.venv)`.
>
> Si ves `zsh: command not found: python` o `ModuleNotFoundError`, es que no lo activaste. Alternativa sin activar: `.venv/bin/python bot.py`.
>
> En los ejemplos, el `$` solo indica que es un comando: **no lo copies**.

## 3. Tutorial: saca tu API key de Bitget

Una **API key** deja que tu código opere tu cuenta **sin tu contraseña**. Son tres datos: **API key**, **Secret key** y **Passphrase**. Hazlo desde la web en tu laptop.

### Key de cuenta real

1. Entra a [bitget.com](https://www.bitget.com) → tu **foto de perfil** (arriba a la derecha) → **API keys** ([bitget.com/account/newapi](https://www.bitget.com/account/newapi)).
2. Presiona **Create API key** y elige **generada por el sistema** (*system-generated*, HMAC).
3. Llena el formulario:

| Campo | Qué poner |
|---|---|
| Nombre | `taller-criptounam` |
| Passphrase | Una contraseña nueva **que anotes**. Bitget no la puede recuperar |
| Permisos | ✅ **Trading de la cuenta unificada: lectura y escritura** · ✅ **Gestión de la cuenta: lectura** |
| Retiros | ❌ **Nunca** lo actives |
| Lista de IP | Vacía durante el taller (tu IP cambia de red en red). En un servidor, pon su IP fija |

4. Confirma con tu 2FA, correo o SMS.
5. **Copia el Secret en ese momento**: Bitget solo lo muestra una vez.

### Pon las llaves en `.env`

Abre `.env` con cualquier editor y llénalo (sin comillas ni espacios alrededor del `=`):

```bash
BITGET_DEMO=0            # 0 = cuenta real (el taller) · 1 = solo con key de Demo
BITGET_API_KEY=bg_xxxxxxxxxxxxxxxx
BITGET_SECRET_KEY=xxxxxxxxxxxxxxxxxxxxxxxx
BITGET_PASSPHRASE=la-que-elegiste
```

> 🔒 `.env` está en `.gitignore`. **Nunca** lo subas a GitHub, no lo compartas por chat y no le des captura de pantalla. Si una key se filtra, bórrala en Bitget y crea otra.

¿Cómo se firma cada petición? `shared/bitget_client.py` calcula `base64(HMAC_SHA256(secret, timestamp + método + ruta + body))` y la manda en los encabezados `ACCESS-KEY`, `ACCESS-SIGN`, `ACCESS-TIMESTAMP` y `ACCESS-PASSPHRASE`. Tu secret nunca viaja por internet. Detalle en la [guía 2](guias/02-api-key-demo.md).

## 4. Prueba la conexión

```bash
source .venv/bin/activate
python herramientas/check_conexion.py
```

Solo lee (nunca manda órdenes). Si todo está bien termina con `🎉 Tu API key funciona` y te muestra tu saldo. Si sale un ❌, debajo aparece qué significa el código de error ([tabla](#errores-comunes)).

## ¿Dónde está el algoritmo?

```
Bitget-Alg/
├── bot.py                  ← el motor: pide velas, llama a la estrategia y manda la orden
├── backtest.py             ← prueba la estrategia con datos pasados
├── estrategias/            ← AQUÍ ESTÁ EL ALGORITMO (una estrategia por archivo)
│   ├── cruce_ema.py        ← la que corre por defecto
│   ├── rsi.py · bollinger.py · ruptura.py · tendencia.py · tendencia_rsi.py
│   ├── plantilla.py        ← copia esta para crear la tuya
│   └── indicadores.py      ← ema(), rsi(), sma(), atr()…
├── shared/                 ← conexión con Bitget (firma, órdenes): no necesitas tocarla
├── herramientas/check_conexion.py
└── .env                    ← tus llaves (nunca se sube)
```

La decisión de comprar o vender está en la función `senal()` de cada estrategia. Esta es la de `estrategias/cruce_ema.py`:

```python
def senal(velas, p, pos):
    cierres = [v["close"] for v in velas]          # 1. precio de cierre de cada vela
    rapida = ema(cierres, p["rapida"])[-1]         # 2. EMA de 9 velas
    lenta  = ema(cierres, p["lenta"])[-1]          #    y EMA de 21 velas
    return 1 if rapida > lenta else -1             # 3. 1 = LARGO, -1 = CORTO
```

`bot.py` la llama en cada revisión y convierte esa señal en una orden. Para usar otra: `python bot.py --estrategia rsi`. Para cambiar sus números: `python bot.py --rapida 5 --lenta 20`.

## 5. Corre el bot en tu cuenta real

```bash
source .venv/bin/activate                                 # si aún no ves (.venv)
python bot.py                                             # 1. PAPEL: un minuto para ver que todo corre
python bot.py --live --real --usdt 10                     # 2. REAL: dinero de verdad, 10 USDT
python bot.py --live --real --usdt 10 --cerrar-al-salir   #    y cierra la posición al salir con Ctrl+C
```

`--live` manda órdenes a Bitget; `--real` confirma que sabes que es tu cuenta real. Sin `--real`, el bot se niega a operar con `BITGET_DEMO=0`.

Así se ve en la terminal (con colores: verde = largo, rojo = corto):

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  BOT DE TRADING · CriptoUNAM × Bitget
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  Estrategia   cruce_ema (rapida=9, lenta=21)
  Mercado      BTCUSDT · velas de 1m · revisa cada 20 s
  Modo         PAPEL · precios reales, órdenes simuladas
  Tamaño       10 USDT por operación · apalancamiento 2x
  Frenos       stop 2% por operación · pérdida máx. 10% de la sesión
  Leyenda      ▲ LARGO  ▼ CORTO  ■ FUERA   ·   Ctrl+C lo detiene
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

07:12:25 │ BTCUSDT 45,823.100 │ EMA9 45,840.104 · EMA21 45,840.592 │ señal ▼ CORTO │ sin posición +0.000 USDT
07:12:25 │  ✔ ABRO CORTO  0.0002 BTCUSDT a 45,823.100  papel: orden simulada
```

Cada línea es una revisión: precio, indicadores de la estrategia, la señal y tu posición con su ganancia o pérdida. En modo real, después de `✔ ABRO` confírmalo en Bitget: **Futuros → USDT-M → pestaña Posiciones**. Para desactivar los colores: `NO_COLOR=1 python bot.py`.

`Ctrl+C` detiene el bot. Con `--cerrar-al-salir` también cierra la posición abierta.

| Opción | Por defecto | Qué hace |
|---|---|---|
| `--estrategia` | `cruce_ema` | Archivo de `estrategias/` sin `.py` |
| `--symbol` | `BTCUSDT` | Par de futuros USDT |
| `--tf` | `1m` | Temporalidad de las velas (`1m`, `5m`, `15m`, `1H`, `4H`…) |
| `--usdt` | `50` | Tamaño de cada operación en USDT |
| `--apalancamiento` | `2` | Apalancamiento |
| `--stop` | `0.02` | Pérdida por operación que la cierra (2 %) |
| `--perdida-max` | `0.10` | Pérdida de la sesión que detiene el bot (10 %) |
| `--cada` | `20` | Segundos entre revisiones |
| `--once` | | Una sola revisión y sale |
| `--horario` | todo el día | Solo opera en esas horas, p. ej. `09:00-16:00` (hora CDMX) |
| `--dias` | `todos` | `lun-vie`, `sab-dom`, `lun,mie,vie` |
| `--nombre` | | Etiqueta en cada línea, útil con varios bots |

Cualquier parámetro de la estrategia también se cambia desde la terminal: `python bot.py --estrategia rsi --periodo 10`.

### ¿Qué estrategia correr en real?

Probamos las 6 estrategias del repo con un año de velas de 1H (900 días de 4H para `tendencia`), comisiones incluidas, en BTC, ETH, SOL y oro. "Entrenamiento" son los primeros 2/3 del periodo y "prueba" el último tercio; "azar" es cuántas de 20 series barajadas le ganaron (menos es mejor).

| Estrategia | BTC (entren. → prueba) | ETH | SOL | Oro | Le ganó al azar | Veredicto |
|---|---|---|---|---|---|---|
| `tendencia` (4H) | **+67 % → +84 %** | **+77 % → +25 %** | **+39 % → +13 %** | −23 % → +1 % | sí: 1–3 de 20 en cripto | La única que ganó en las dos mitades |
| `cruce_ema` (1H) | −36 % → +22 % | −25 % → +4 % | +17 % → +17 % | +19 % → −7 % | a veces | Mixta: depende del periodo |
| `ruptura` (1H) | −28 % → +25 % | +14 % → −9 % | −27 % → −2 % | +17 % → −9 % | a veces | Mixta |
| `tendencia_rsi` (1H) | −6 % → −2 % | −9 % → −3 % | −5 % → −4 % | −8 % → −7 % | no | Pierde poco, opera poco |
| `rsi` (1H) | −11 % → −28 % | −20 % → −10 % | −36 % → 0 % | −15 % → −11 % | no | Pierde |
| `bollinger` (1H) | −34 % → −52 % | −38 % → −34 % | −32 % → −50 % | −47 % → −12 % | no | La peor: 300+ operaciones pagando comisión |

Cómo leerlo para operar en real:

- **Para dejar corriendo:** `tendencia` en 4H. Opera unas 2 veces al mes y fue la única que ganó en entrenamiento **y** en prueba. Ojo: ese año el mercado bajó, así que buena parte de la ganancia vino de cortos.
  ```bash
  python bot.py --estrategia tendencia --tf 4H --live --real --usdt 10
  ```
- **Para ver el bot en acción en el taller:** `cruce_ema` en 1m abre posición en segundos y opera unas 3 veces por hora. Es demostración, no inversión: en 2 días de 1m perdió por comisiones.
  ```bash
  python flota.py --emas --modo real          # 5 mercados a la vez, ~30 USDT de margen
  ```
- **No las corras en real sin cambiarlas:** `rsi` y `bollinger`. Son buenos puntos de partida para [mejorarlas con Claude](#mejora-tus-estrategias-con-claude-code) y volver a medir.

Reprodúcelo: `python herramientas/descargar_datos.py --symbols BTCUSDT --interval 1H --days 365` y luego `python backtest.py --estrategia rsi --tf 1H --csv data/bitget/BTCUSDT_1H.csv --azar 20`. Un backtest no garantiza el futuro.

Con Claude Code, la skill [`bitget-bot`](.claude/skills/bitget-bot/SKILL.md) te guía en la instalación, la API key y los errores ([cómo instalarlo](#mejora-tus-estrategias-con-claude-code)). Detalle en la [guía 7](guias/07-tu-bot-en-5-pasos.md).

## 6. Varios bots, horario y servidor 24/7

**Varios bots a la vez.** Una terminal por bot, cada uno en un mercado distinto (en Bitget la posición de un par es una sola; en vivo el bot se niega a arrancar si otro ya usa ese par):

```bash
python bot.py --nombre ema-btc --estrategia cruce_ema --symbol BTCUSDT --usdt 10     # terminal 1
python bot.py --nombre rsi-eth --estrategia rsi --symbol ETHUSDT --tf 5m --usdt 10   # terminal 2
```

O todos desde una sola terminal con `flota.py`: un bot por línea en `flota.txt`.

```bash
cp flota.ejemplo.txt flota.txt      # 5 bots de ejemplo: EMA, RSI, Bollinger, ruptura y oro
python flota.py --capital           # cuánto capital pide la flota
python flota.py                     # todos en PAPEL · --modo real para dinero real
```

Cada bot es un proceso aparte con su color y su log en `logs/<nombre>.log`. Si uno se cae, se reinicia solo; si lo para su freno de pérdida, se queda parado. `Ctrl+C` detiene todos.

**Horario.** `--horario 09:00-16:00 --dias lun-vie` (hora de la Ciudad de México). Fuera de horario el bot no abre nada y cierra lo que tenga abierto.

### ¿Cuánto capital necesito para correr 5 estrategias a la vez?

```bash
python flota.py --capital
```

Calcula con los precios de ahora y el mínimo real de cada contrato en Bitget. Para los 5 bots de `flota.ejemplo.txt` (10 USDT cada uno, 2x):

```
Bot          Mercado  --usdt  Posición real                        Apal.  Margen  Pérdida máx.
ema-btc      BTCUSDT  10      8.95                                 2x     4.48    1.19
rsi-eth      ETHUSDT  10      13.77 ← sube al mínimo del contrato  2x     6.88    1.29
bandas-sol   SOLUSDT  10      5.45                                 2x     2.72    1.12
ruptura-xrp  XRPUSDT  10      9.64                                 2x     4.82    1.20
oro-rsi      XAUUSDT  10      37.01 ← sube al mínimo del contrato  2x     18.50   1.78

  Margen de todas las posiciones abiertas a la vez   37.41 USDT
  Lo que pueden perder antes de que paren sus frenos 6.59 USDT
  Mínimo para que ningún bot se quede sin margen    43.99 USDT
  Con colchón ×2 (deslizamiento, huecos de precio)   87.98 USDT
```

**Cómo se calcula, bot por bot:**

| Paso | Fórmula | Ejemplo: oro con `--usdt 10` |
|---|---|---|
| 1. Posición real | `--usdt`, o el mínimo del contrato si `--usdt` no alcanza | El contrato mínimo es 0.01 oz ≈ **37 USDT** |
| 2. Margen | posición real ÷ apalancamiento | 37 ÷ 2 = **18.50 USDT** |
| 3. Pérdida máxima | `--usdt` × `--perdida-max` + un stop más (la operación que cruza el freno) + comisiones | 10 × 10 % + 37 × 2 % + comisiones ≈ **1.78 USDT** |
| 4. Capital | Σ margen de todos + Σ pérdida máxima de todos | 37.41 + 6.59 ≈ **44 USDT** |
| 5. Colchón | × 2, por deslizamiento y huecos de precio | ≈ **88 USDT** |

**Los mismos 5 bots con otros tamaños** (precios del 15 dic 2026):

| `--usdt` por bot | Mínimo | Con colchón ×2 |
|---|---|---|
| 10 | ~44 USDT | ~88 USDT |
| 50 | ~143 USDT | ~286 USDT |
| 100 | ~293 USDT | ~586 USDT |

Dos cosas que hay que saber:

- **Los mínimos mandan.** Con `--usdt 10`, el bot de oro opera 37 USDT y el de ETH 13.77, porque son los contratos más chicos que existen. Por eso el oro pide la mitad del margen de toda la flota.
- **Es aritmética, no una recomendación.** Dice cuánto pide la flota para que ningún bot se quede sin margen si todos tienen posición a la vez y todos llegan a su freno. No dice si las estrategias ganan; eso lo dice el backtest.


### Servidor 24/7

Tres caminos, todos listos en [`despliegue/`](despliegue/):

| Dónde | Cómo |
|---|---|
| VPS o AWS (Lightsail / EC2), Ubuntu | `curl -fsSL https://raw.githubusercontent.com/MarxMad/Bitget-Alg/main/despliegue/instalar-vps.sh \| sudo bash` → servicio `flota` de systemd |
| Railway | *Deploy from GitHub repo*; usa `railway.json`. Llaves, `FLOTA_MODO` y `FLOTA_BOTS` en *Variables* |
| Docker | `docker build -f despliegue/Dockerfile -t flota .` y `docker run --env-file .env flota` |

Paso a paso, con región, IP fija y checklist: [guía 8](guias/08-varios-bots-y-servidor.md).

## 7. Haz un backtest

No necesita llaves: baja velas públicas de Bitget.

```bash
source .venv/bin/activate
python backtest.py --todas                                   # compara todas las estrategias
python backtest.py --estrategia rsi --tf 1H --dias 365       # una estrategia, un año
python backtest.py --estrategia tendencia --tf 4H --dias 900 --azar 20   # contra 20 series al azar
```

`--azar N` repite la prueba sobre N series barajadas: si tu estrategia no le gana al azar, no tiene ventaja. Más en la [guía 3](guias/03-datos-y-backtest.md).

## Estrategias base: construye sobre ellas

Cada archivo de [`estrategias/`](estrategias/) es una estrategia que el bot y el backtest usan por su nombre.

| Estrategia | Idea | Parámetros |
|---|---|---|
| `tendencia` | Cruce EMA 12/100 en velas de 4H: la que mejor aguantó 2,5 años (ver abajo) | `--rapida 12 --lenta 100`, usar con `--tf 4H` |
| `cruce_ema` (por defecto) | Sigue la tendencia: EMA rápida contra lenta | `--rapida 9 --lenta 21` |
| `rsi` | Reversión: compra sobreventa, vende sobrecompra | `--periodo 14 --sobreventa 30 --sobrecompra 70` |
| `bollinger` | Reversión a la media con bandas | `--periodo 20 --desv 2.0` |
| `ruptura` | Entra cuando el precio rompe su rango (Donchian) | `--canal 20 --salida 10` |
| `tendencia_rsi` | Combina filtro de tendencia y entrada en retroceso | `--tendencia 100 --periodo 14 --entrada 40 --salida 60` |
| `plantilla` | Momentum simple: **cópiala para crear la tuya** | `--velas 12 --umbral 0.005` |

```bash
python backtest.py --todas                       # compara todas con velas reales (sin llaves)
python backtest.py --estrategia rsi --azar 20    # entrenamiento, prueba y comparación contra azar
python bot.py --estrategia rsi                   # papel
python bot.py --estrategia rsi --live --real --usdt 10   # real

cp estrategias/plantilla.py estrategias/mi_estrategia.py   # tu estrategia: cambia senal()
```

Ninguna trae ventaja garantizada: son puntos de partida para medir, cambiar y volver a medir.

**Qué dicen 2,5 años de datos (jun 2024 – dic 2026, BTCUSDT, comisiones incluidas, sin apalancamiento).**
Con sus parámetros por defecto, `cruce_ema`, `rsi`, `bollinger` y `ruptura` pierden en 1H y 4H. `tendencia`
(EMA 12/100 en 4H) ganó +212 % con una caída máxima de −29 %: ~3,7 % al mes de promedio, pero con meses de hasta
−21 % y solo 55 % de meses en verde. Ganó en las dos mitades del periodo, solo 1 de 20 series al azar le igualó,
y la misma regla ganó en ETH y SOL (con caídas más grandes). Reprodúcelo:

```bash
python backtest.py --estrategia tendencia --tf 4H --dias 900 --azar 20
```

Ninguna estrategia probada aquí da 10 % cada mes. Subir el apalancamiento para llegar ahí duplica las caídas
(−56 % a 2x) sin duplicar la ganancia. Material educativo: un backtest no garantiza el futuro.

## Pruebas antes del taller

```bash
python -m unittest -v              # 19 pruebas sin internet ni llaves: estrategias, backtest, órdenes y bot en papel
python herramientas/ensayo.py      # ensayo general con Bitget real: conexión, backtest, bot en papel y tu cuenta (solo lee)
```

Ninguna de las dos manda órdenes. La prueba con dinero real la hace una persona a mano:
`python bot.py --live --real --usdt 10 --cerrar-al-salir`.

## Estructura

```
Bitget-Alg/
├── bot.py              ← el bot: corre cualquier estrategia en papel o en tu cuenta
├── flota.py            ← corre varios bots a la vez (lista en flota.txt)
├── flota.ejemplo.txt   ← 5 bots de ejemplo; cópialo a flota.txt
├── flota.emas.txt      ← 5 bots de cruce_ema en 1m (python flota.py --emas)
├── backtest.py         ← prueba cualquier estrategia con velas reales de Bitget
├── estrategias/        ← estrategias base + plantilla (aquí construyes la tuya)
├── guias/              ← guías paso a paso (empieza aquí)
├── herramientas/
│   ├── check_conexion.py     revisa tu API key (solo lectura)
│   ├── descargar_datos.py    baja velas históricas de Bitget a data/bitget/
│   └── ensayo.py             ensayo general (nunca manda órdenes)
├── shared/             ← cliente de Bitget, órdenes, horario y salida de la terminal
├── despliegue/         ← servidor 24/7: Dockerfile, instalador de VPS, servicio systemd
├── railway.json        ← configuración para Railway
├── tests/              ← pruebas automáticas (python -m unittest)
├── scripts/            ← instalación en un paso (setup.sh / setup.ps1)
└── .env.example        ← plantilla de variables (copia a .env)
```

`data/` y `.env` están en `.gitignore`: tus datos y tus llaves nunca se suben.

## Mejora tus estrategias con Claude Code

[Claude Code](https://claude.com/claude-code) es Claude en tu terminal: lee el repo, escribe y edita estrategias, corre el backtest y te explica el resultado. Tú apruebas cada cambio.

### 1. Instálalo

```bash
# macOS o Linux
curl -fsSL https://claude.ai/install.sh | bash

# Windows (PowerShell)
irm https://claude.ai/install.ps1 | iex
```

Necesitas una cuenta de Claude con plan de pago (Pro o Max) o créditos de la API de Anthropic. Si prefieres VS Code, instala la extensión **Claude Code** desde el Marketplace: es lo mismo, en un panel al lado de tu código.

### 2. Ábrelo dentro del repo

```bash
cd Bitget-Alg
source .venv/bin/activate      # Windows: .venv\Scripts\activate
claude
```

La primera vez te pide iniciar sesión en el navegador. Dentro del repo, Claude carga sola la skill [`bitget-bot`](.claude/skills/bitget-bot/SKILL.md), que ya conoce `bot.py`, `backtest.py`, `estrategias/` y las reglas del taller: nunca lee tu `.env`, no activa retiros y siempre prueba antes de operar.

### 3. El ciclo para mejorar una estrategia

Escríbele en español, una cosa a la vez:

| Paso | Qué le pides | Qué hace |
|---|---|---|
| 1. Entender | *«Lee estrategias/cruce_ema.py y explícame la regla en 5 líneas»* | Lee el código y lo explica |
| 2. Medir | *«Corre el backtest de cruce_ema con --azar 20 y dime si supera al azar»* | Corre `python backtest.py --estrategia cruce_ema --azar 20` |
| 3. Mejorar | *«Crea estrategias/cruce_ema_filtro.py: igual, pero solo largos si el precio está arriba de la EMA 200. Primero dame el plan»* | Te propone el plan y luego escribe el archivo |
| 4. Comparar | *«Compara las dos con el backtest y dime cuál es mejor en el periodo de prueba»* | Corre ambos y arma la tabla |
| 5. Papel | *«Córrela en papel 10 minutos»* | `python bot.py --estrategia cruce_ema_filtro` |
| 6. Real | Lo corres **tú** con poco: `python bot.py --estrategia cruce_ema_filtro --live --real --usdt 10` | — |

Más ideas para pedirle:

- *«Agrega un stop por ATR en lugar del 2 % fijo»*
- *«Prueba rsi en ETHUSDT 15m con periodos de 7 a 21 y dime cuál aguanta en el periodo de prueba, no solo en entrenamiento»*
- *«Arma una flota con mis 3 mejores estrategias y dime cuánto capital pide»*
- *«Este error me salió: [pega el error]. ¿Qué pasa?»*

### Reglas para trabajar con Claude

- **Pide el plan antes del código** y lee lo que cambia antes de aceptar.
- **Una mejora en el backtest no es una ganancia.** Si una idea solo funciona con parámetros muy finos, es sobreajuste. Pide siempre el resultado en el periodo de prueba (el último tercio) y contra el azar.
- **Nunca pegues tus llaves en el chat.** Van solo en `.env`, que Claude no abre; para revisarlas usa `python herramientas/check_conexion.py`.
- **El dinero real lo decides tú.** Claude puede correr backtests y papel; los comandos con `--live --real` córrelos tú.

## Usa este repo como base para tus desarrollos

El repo está separado en capas para que cambies una sin romper las otras:

```
estrategias/   → QUÉ hacer   (señal +1 / -1 / 0)            ← aquí empiezas
bot.py         → CUÁNDO      (ciclo, riesgo, stop, pérdida máxima)
shared/        → CÓMO        (cliente firmado de Bitget, órdenes, motor de backtest)
```

### Crea tu estrategia en 3 pasos

```bash
cp estrategias/plantilla.py estrategias/mi_estrategia.py
python backtest.py --estrategia mi_estrategia --azar 20      # mídela
python bot.py --estrategia mi_estrategia                     # pruébala en papel
```

Una estrategia es un archivo con cuatro piezas; el bot y el backtest la encuentran sola por su nombre:

```python
from estrategias.indicadores import ema, rsi, sma, atr, maximo, minimo

DESCRIPCION = "Mi idea en una línea"
PARAMS = {"rapida": 9, "lenta": 21}          # se cambian con --rapida 12

def velas_necesarias(p):                     # cuántas velas cerradas necesita
    return p["lenta"] + 1

def senal(velas, p, pos):                    # velas: [{ts, open, high, low, close, volumen}, ...]
    cierres = [v["close"] for v in velas]
    return 1 if ema(cierres, p["rapida"])[-1] > ema(cierres, p["lenta"])[-1] else -1
```

### Usa el cliente de Bitget en tu propio código

```python
from shared.config import client_from_env

publico = client_from_env(public_only=True)        # sin llaves: precios y velas
velas = publico.get_kline("BTCUSDT", granularity="1H", limit=200)
libro = publico.get_depth("BTCUSDT", limit=20)

cliente = client_from_env()                        # con tu .env
print(cliente.get_account())                       # saldo
print(cliente.get_positions("BTCUSDT"))            # posiciones
```

Métodos disponibles en `shared/bitget_client.py`: `get_tickers`, `get_depth`, `get_kline`, `get_instruments`, `get_recent_fills`, `get_funding_rate`, `get_account`, `get_positions`, `set_leverage`, `place_order`, `cancel_order`, `cancel_all_orders`, `get_pending_orders`, `close_positions`.

### Ideas para seguir

- **Otro activo o temporalidad:** `--symbol ETHUSDT --tf 4H`, sin tocar código.
- **Filtros de riesgo:** tamaño por volatilidad con `atr`, horario de operación, no operar con funding alto.
- **Validación seria:** `python backtest.py --dias 900 --azar 20` en varios activos y temporalidades.
- **Varias monedas a la vez:** corre un bot por símbolo, cada uno en su terminal.
- **Dejarlo corriendo:** `nohup` y un servidor, en la [guía 5](guias/05-despliegue.md).
- **Alertas:** manda cada operación a Telegram o Discord desde `bot.py`.

### Antes de subir cambios

```bash
python -m unittest -v              # pruebas sin internet ni llaves
python herramientas/ensayo.py      # ensayo con Bitget real: solo lee, nunca manda órdenes
```

Trabaja en una rama (`git checkout -b mi-estrategia`) y abre un Pull Request a este repo si quieres compartir tu estrategia con la comunidad. Nunca incluyas `.env`, llaves ni capturas de tu cuenta.

## Practicar sin dinero: Demo

Todo lo de Demo, en un solo lugar. Bitget tiene **Demo trading** con fondos simulados: los mismos comandos, sin riesgo.

**1. Crea una key de Demo** (se crea *dentro* del modo Demo):

| | |
|---|---|
| **1.** Barra superior → **Futures** → *Explore* → **Demo trading** | ![Menú Futures → Demo trading](guias/img/demo-1-menu-futures.png) |
| **2.** Elige **UTA demo trading** | ![UTA demo trading](guias/img/demo-2-uta-demo-trading.png) |
| **3.** Revisa que junto al logo diga **Demo UTA** | ![Encabezado Demo UTA](guias/img/demo-3-encabezado-demo-uta.png) |
| **4.** Foto de perfil → **API management** → **Create API key** (mismo formulario que la real) | ![API management](guias/img/demo-4-api-management.png) |

**2. Ponla en `.env` con `BITGET_DEMO=1`.** Una key de Demo **solo sirve en Demo** y una real **solo en real**; si las mezclas sale el error `40099`.

**3. Corre lo mismo, sin `--real`:**

```bash
python herramientas/check_conexion.py      # debe decir "Entorno: DEMO"
python bot.py --live                        # un bot en Demo
python flota.py --emas --modo demo          # la flota de EMAs en Demo
python flota.py --modo demo                 # tu flota en Demo
```

Para volver a la cuenta real: tu key real en `.env` y `BITGET_DEMO=0`.

## Errores comunes

| Código | Qué pasa | Solución |
|---|---|---|
| `40006` | Key de otro entorno | Key de Demo con `BITGET_DEMO=0`, o key real con `BITGET_DEMO=1` |
| `40099` | *exchange environment is incorrect* | Key real con `BITGET_DEMO=1`: cámbialo a `BITGET_DEMO=0` |
| `40009` | Firma inválida | Revisa `BITGET_SECRET_KEY` completo, sin espacios ni comillas, y la hora de tu computadora |
| `40011` / `40012` | Passphrase o key incorrecta | La passphrase no se recupera: borra la key y crea otra |
| `40014` | Falta un permiso (*need UTA manage read*: solo falla el saldo) | Edita la key en Bitget → API Management y activa **Lectura** además de trading. Sin lectura el bot opera igual, solo no ve tu saldo |
| `40035` | KYC pendiente | Completa la verificación de identidad |
| `40037` | La key no existe | La copiaste incompleta o la borraste |
| `40085` | Cuenta en modo clásico | Cambia tu cuenta a Cuenta Unificada (UTA) |

Lista completa y FAQ: [guía 6](guias/06-seguridad-y-faq.md).

## Torneo de trading Bitget: equipo CriptoUNAM

Compite con lo que construyas aquí. Inscríbete con el equipo de CriptoUNAM (código **8N38YYRS**):

<p><a href="https://www.bitget.com/es/activity/competitionNew/f81cc854704753a88164042c970fe69d?teamId=1530&name=BGUSER-8N38YYRS&clacCode=8N38YYRS"><img src="guias/img/qr-torneo.svg" width="160" alt="QR para inscribirte al torneo de Bitget con el equipo CriptoUNAM"></a></p>

👉 [Inscribirme al torneo](https://www.bitget.com/es/activity/competitionNew/f81cc854704753a88164042c970fe69d?teamId=1530&name=BGUSER-8N38YYRS&clacCode=8N38YYRS)

**Bots del equipo para el torneo:** [`torneo/`](torneo/README.md) tiene un bot de volumen (maker, TP/SL en %) y un bot de ROI (tendencia 4H con SL y trailing en ATR), con el plan en 3 fases que usa las tarjetas de reinicio de ROI.

## Licencia

MIT. Úsalo para aprender; si operas con dinero real, la responsabilidad es tuya.
