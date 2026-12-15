# 5 · De papel a real, y dejarlo corriendo

Tiempo: unos 15 minutos. Requiere tu `.env` con la API key ([guía 2](02-api-key-demo.md)).

Se pasa por tres escalones y no se salta ninguno:

```
 1. PAPEL                 2. DEMO (opcional)              3. REAL
 sin --live               BITGET_DEMO=1 + --live          BITGET_DEMO=0 + --live --real
 órdenes simuladas        órdenes en el entorno demo       dinero de verdad, con poco
```

## 1. Revisa antes de operar

```bash
source .venv/bin/activate
python herramientas/check_conexion.py
```

Solo lee: precio, libro de órdenes, tu saldo y tus posiciones. Debe terminar en `🎉 Tu API key funciona`.

## 2. Papel

```bash
python bot.py --estrategia cruce_ema --usdt 10
```

## 3. Real, con poco

```bash
python bot.py --estrategia cruce_ema --live --real --usdt 10 --cerrar-al-salir
```

Cuando veas `✔ ABRO`, confírmalo en Bitget: **Futuros → USDT-M → pestaña Posiciones**. `Ctrl+C` detiene el bot y, con `--cerrar-al-salir`, cierra la posición.

## Los frenos del bot

| Freno | Opción | Por defecto |
|---|---|---|
| Tamaño fijo por operación | `--usdt` | 50 USDT (en el taller usamos 10) |
| Stop por operación | `--stop` | 2 % |
| Pérdida máxima de la sesión | `--perdida-max` | 10 %: el bot se detiene |
| Apalancamiento | `--apalancamiento` | 2x |
| La key | — | Nunca con permiso de retiro |

## Dejarlo corriendo

El bot corre mientras la terminal esté abierta. Para que siga aunque cierres la ventana:

```bash
# macOS / Linux
nohup python bot.py --estrategia tendencia --tf 4H --live --real --usdt 10 > bot.log 2>&1 &
tail -f bot.log          # ver lo que hace
pkill -f bot.py          # detenerlo
```

Si apagas la laptop, el bot se detiene. Para que corra 24/7 necesitas un servidor; empieza siempre con poco y revisa `bot.log` todos los días.

← [4 · Catálogo de estrategias](04-estrategias.md) · Siguiente: [6 · Seguridad, errores y FAQ →](06-seguridad-y-faq.md)
