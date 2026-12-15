# 8 · Varios bots a la vez, horario y servidor

Tiempo: unos 20 minutos. Antes, termina la [guía 7](07-tu-bot-en-5-pasos.md): ya debes poder correr `python bot.py` en papel.

```
 1. UN BOT              2. VARIOS BOTS             3. HORARIO              4. SERVIDOR 24/7
 python bot.py          una terminal por bot       --horario 09:00-16:00   VPS · AWS · Railway
                        o python flota.py          --dias lun-vie          python flota.py
```

> **Regla de oro: un mercado por bot.** En Bitget tu posición en `BTCUSDT` es una sola. Si dos bots operan
> `BTCUSDT`, uno cierra lo que abrió el otro. Por eso, en vivo, el bot se niega a arrancar si otro ya usa ese par.

## 1. Varios bots, una terminal por bot

Abre una terminal nueva por bot (en VS Code: botón **+** del panel de terminal, o **⌃⇧`**). En **cada una**:

```bash
source .venv/bin/activate              # Windows: .venv\Scripts\activate
```

y luego un bot distinto en cada terminal:

```bash
python bot.py --nombre ema-btc  --estrategia cruce_ema --symbol BTCUSDT --tf 1m  --usdt 10
python bot.py --nombre rsi-eth  --estrategia rsi       --symbol ETHUSDT --tf 5m  --usdt 10
python bot.py --nombre bandas   --estrategia bollinger --symbol SOLUSDT --tf 15m --usdt 10
```

`--nombre` pone una etiqueta en cada línea para que sepas qué terminal es cuál. `Ctrl+C` detiene solo el bot de esa terminal.

## 2. Varios bots con un solo comando: `flota.py`

Con 5 bots, 5 terminales se vuelve un caos. `flota.py` los corre todos desde una:

```bash
cp flota.ejemplo.txt flota.txt         # tu lista de bots
python flota.py                        # todos en PAPEL
```

`flota.txt` tiene un bot por línea: un nombre y lo mismo que escribirías después de `python bot.py`.

```
# nombre        argumentos de bot.py
ema-btc         --estrategia cruce_ema     --symbol BTCUSDT --tf 1m  --usdt 10
rsi-eth         --estrategia rsi           --symbol ETHUSDT --tf 5m  --usdt 10 --horario 08:00-22:00
bandas-sol      --estrategia bollinger     --symbol SOLUSDT --tf 15m --usdt 10
ruptura-xrp     --estrategia ruptura       --symbol XRPUSDT --tf 15m --usdt 10 --dias lun-vie
oro-rsi         --estrategia tendencia_rsi --symbol XAUUSDT --tf 15m --usdt 10 --horario 07:00-15:00 --dias lun-vie
```

Así se ve:

```
ema-btc     ┃ 09:14:01 │ BTCUSDT 44,739.00 │ EMA9 44,830.50 · EMA21 44,930.62 │ señal ▼ CORTO │ en corto -0.00 USDT
rsi-eth     ┃ 09:14:01 │ ETHUSDT 1,377.47 │ RSI14 40.2 │ señal ■ FUERA │ sin posición +0.00 USDT
bandas-sol  ┃ 09:14:02 │ SOLUSDT 54.49 │ bandas 54.78 | 55.36 | 55.93 │ señal ■ FUERA │ sin posición +0.00 USDT

── Flota · 09:14:11 ─────────────────────────────
  ema-btc      ● corriendo  BTCUSDT 44,739.00 │ … │ señal ▼ CORTO │ en corto -0.00 USDT
  rsi-eth      ● corriendo  ETHUSDT 1,377.47 │ … │ señal ■ FUERA │ sin posición +0.00 USDT
```

| Qué hace la flota | Detalle |
|---|---|
| Un proceso por bot | Si uno falla, los demás siguen |
| Reinicio automático | Si un bot se cae por un error, vuelve en 5 s (hasta 5 veces) |
| Respeta los frenos | Si un bot llega a su pérdida máxima, **se queda detenido** |
| Logs | Cada bot escribe en `logs/<nombre>.log` |
| Resumen | Cada 5 minutos, el estado de todos (`--resumen 60` para cada minuto) |
| `Ctrl+C` | Detiene todos; con `--cerrar-al-salir` en la línea del bot, cierra su posición |

Los modos, para **todos** los bots a la vez (nunca escribas `--live` dentro de `flota.txt`):

```bash
python flota.py                 # PAPEL: órdenes simuladas
python flota.py --modo demo     # entorno demo de Bitget (BITGET_DEMO=1)
python flota.py --modo real     # DINERO REAL (BITGET_DEMO=0)
```

## 3. Horario de operación

Cualquier bot acepta un horario, en hora de la Ciudad de México:

```bash
python bot.py --horario 09:00-16:00 --dias lun-vie    # horario de oficina
python bot.py --horario 22:00-02:00                    # cruza la medianoche
python bot.py --dias sab-dom                           # solo fines de semana, todo el día
python bot.py --horario 08:00-15:00 --zona America/New_York   # otra zona
```

| Opción | Valores |
|---|---|
| `--horario` | `HH:MM-HH:MM` (24 h). Sin él opera todo el día |
| `--dias` | `todos` (por defecto), `lun-vie`, `sab-dom`, `lun,mie,vie` |
| `--zona` | `America/Mexico_City` (por defecto), cualquier zona IANA |

Fuera de horario el bot **no abre nada y cierra lo que tenga abierto**:

```
09:00:02 │  ▶ HORARIO  dentro de horario (09:00–16:00 · lun-vie · hora de America/Mexico_City): opero
16:00:05 │  ⏸ HORARIO  fuera de horario (09:00–16:00 · lun-vie · hora de America/Mexico_City): no abro nada
16:00:05 │  ✖ CIERRO  LARGO BTCUSDT a 44,812.30 · fin del horario  +0.12 USDT
```

## 4. ¿Cuánto capital necesito?

`flota.py` lo calcula con los precios de ahora y los mínimos reales de cada contrato:

```bash
python flota.py --capital
```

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

Cómo se calcula, por bot:

```
posición real  = --usdt, o el mínimo del contrato si --usdt no alcanza (oro: 0.01 oz ≈ 37 USDT)
margen         = posición real ÷ apalancamiento
pérdida máx.   = --usdt × --perdida-max  +  un stop más (la operación que cruza el freno)  +  comisiones
capital mínimo = Σ margen + Σ pérdida máx.        →   y un colchón ×2 encima
```

Los mismos 5 bots con otros tamaños (precios del 15 dic 2026):

| `--usdt` por bot | Mínimo | Con colchón ×2 |
|---|---|---|
| 10 | ~44 USDT | ~88 USDT |
| 50 | ~143 USDT | ~286 USDT |
| 100 | ~293 USDT | ~586 USDT |

Ojo con dos cosas:

- **Los mínimos mandan.** Con `--usdt 10`, el bot de oro opera 37 USDT, porque es el contrato más chico que existe.
- **Es aritmética, no una recomendación.** Las cuentas te dicen cuánto pide la flota para no quedarse sin margen. No te dicen si las estrategias ganan: eso lo dice el backtest ([guía 3](03-datos-y-backtest.md)), y casi siempre la respuesta es "no tanto como crees".

## 5. Dejarlo corriendo 24/7 en un servidor

Tu laptop se duerme y el bot se detiene. Un servidor no.

| Opción | Para quién | Costo aprox.* | IP fija para la API key |
|---|---|---|---|
| **VPS** (DigitalOcean, Hetzner, Vultr) | Lo más simple y barato | 4–6 USD/mes | Sí |
| **AWS** Lightsail o EC2 | Si ya usas AWS | 5 USD/mes o capa gratuita | Sí (IP estática) |
| **Railway** | Sin administrar servidores; despliegas desde GitHub | desde ~5 USD/mes | Solo en planes de pago |
| **Docker** | Cualquiera de las anteriores | — | — |

\* Revisa el precio actual en cada proveedor.

> **Región:** Bitget no da servicio en algunos países (Estados Unidos, entre ellos). Elige un servidor fuera
> de esas zonas, por ejemplo **Tokio, Singapur o Fráncfort**. Antes de prender la flota, corre
> `python herramientas/check_conexion.py` en el servidor y confirma que termina en `🎉`.

### Opción A · VPS o AWS (Ubuntu)

1. Crea el servidor: Ubuntu 24.04, el plan más chico (1 GB de RAM sobra), región fuera de EE. UU.
   - **AWS Lightsail:** *Create instance* → Linux → Ubuntu 24.04 → plan más barato. Luego *Networking* → *Attach static IP*.
   - **AWS EC2:** *Launch instance* → Ubuntu 24.04 → `t4g.micro` o `t3.micro` → crea una llave SSH. Luego *Elastic IP*.
   - **DigitalOcean / Hetzner:** *Create Droplet / Server* → Ubuntu 24.04 → plan básico.
2. Entra por SSH y corre el instalador:

   ```bash
   ssh root@TU_IP              # en EC2: ssh -i tu-llave.pem ubuntu@TU_IP
   curl -fsSL https://raw.githubusercontent.com/MarxMad/Bitget-Alg/main/despliegue/instalar-vps.sh | sudo bash
   ```

   Instala Python, clona el repo en `/home/bot/Bitget-Alg`, crea el entorno y registra la flota como servicio.
3. Pon tus llaves y tus bots (esto lo haces tú, en el servidor):

   ```bash
   sudo -u bot nano /home/bot/Bitget-Alg/.env        # llaves + FLOTA_MODO=papel
   sudo -u bot nano /home/bot/Bitget-Alg/flota.txt   # tus bots
   ```

4. Arranca y mira:

   ```bash
   sudo systemctl start flota      # arranca (y arrancará sola si el servidor se reinicia)
   journalctl -u flota -f          # en vivo; Ctrl+C sale de la vista, la flota sigue
   sudo systemctl stop flota       # detenerla
   ```

5. **Ata tu API key a la IP del servidor.** En Bitget → API Management → editar la key → *IP whitelist* → la IP fija del servidor. Así, aunque alguien robe la key, no la puede usar desde otra máquina.

Cuando todo se vea bien en papel varios días, cambia `FLOTA_MODO=real` en `.env` y `sudo systemctl restart flota`.

### Opción B · Railway

1. En [railway.com](https://railway.com): **New Project → Deploy from GitHub repo** → tu fork de este repo. Railway lee `railway.json` y construye con `despliegue/Dockerfile`.
2. En **Settings → Region** elige Singapur o Ámsterdam.
3. En **Variables** agrega:

   | Variable | Valor |
   |---|---|
   | `BITGET_API_KEY`, `BITGET_SECRET_KEY`, `BITGET_PASSPHRASE` | tus llaves |
   | `BITGET_DEMO` | `0` (real) o `1` (demo) |
   | `FLOTA_MODO` | `papel`, `demo` o `real` |
   | `FLOTA_BOTS` | el contenido de tu `flota.txt` (varias líneas) |

4. **Deploy.** Los logs de todos los bots salen en la pestaña **Deployments → View logs**.

### Opción C · Docker (en tu compu o en cualquier servidor)

```bash
docker build -f despliegue/Dockerfile -t flota .
docker run --rm --env-file .env flota                                    # prueba en papel
docker run -d --name flota --restart unless-stopped --env-file .env \
    -v "$PWD/flota.txt:/app/flota.txt" -e FLOTA_MODO=real flota          # 24/7
docker logs -f flota                                                     # ver
docker stop flota                                                        # detener (cierra limpio)
```

## Antes de dejarlo solo

- [ ] Corrió en **papel** al menos unos días con la misma `flota.txt`.
- [ ] `python flota.py --capital` cabe en lo que estás dispuesto a perder.
- [ ] Un mercado distinto por bot.
- [ ] La API key **sin permiso de retiro** y atada a la IP del servidor.
- [ ] `.env` solo en el servidor (`chmod 600`), nunca en GitHub.
- [ ] Revisas los logs todos los días.

← [7 · Tu bot en 5 pasos](07-tu-bot-en-5-pasos.md) · [Índice de guías](README.md)
