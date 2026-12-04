# 7 · Tu bot en 5 pasos

Tiempo: unos 20 minutos. Es la ruta corta del taller: al final tienes tu propio bot corriendo en el entorno demo de Bitget.

## 1. Haz fork del repositorio

Entra a [github.com/MarxMad/Bitget-Alg](https://github.com/MarxMad/Bitget-Alg) y presiona **Fork**. Así tienes tu copia en `github.com/TU-USUARIO/Bitget-Alg`, donde puedes guardar tus cambios.

## 2. Clona e instala

```bash
git clone https://github.com/TU-USUARIO/Bitget-Alg.git
cd Bitget-Alg
bash scripts/setup.sh                                          # macOS / Linux
# powershell -ExecutionPolicy Bypass -File scripts\setup.ps1   # Windows
```

El script crea el entorno, instala las dependencias, crea tu `.env` y revisa la conexión. La sección **PÚBLICO** debe salir en ✅.

## 3. Pega tu Demo API key

Crea la key siguiendo la [guía 2](02-api-key-demo.md) y pégala en `.env` con tu editor. Deja `BITGET_DEMO=1`.

## 4. Revisa la conexión

```bash
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
python herramientas/check_conexion.py
```

La sección **PRIVADO** debe salir en ✅.

## 5. Corre tu bot

```bash
python bot.py                      # papel: precios reales, órdenes simuladas
python bot.py --live               # demo: órdenes reales con fondos simulados
```

Con `--live` verás la orden en la app de Bitget, en modo Demo. Detén el bot con **Ctrl+C**. Si quieres que cierre la posición al salir, agrega `--cerrar-al-salir`.

Para ver más movimiento en una demostración corta:

```bash
python bot.py --live --tf 1m --rapida 3 --lenta 8 --usdt 20
```

## 6. Cambia de estrategia o crea la tuya

El bot corre cualquier archivo de `estrategias/`. Pruébala primero con velas reales; no necesitas llaves:

```bash
python backtest.py --todas                          # compara las estrategias base
python bot.py --estrategia rsi                      # papel
python bot.py --estrategia rsi --live               # demo
```

Para la tuya, copia la plantilla y cambia la función `senal`:

```bash
cp estrategias/plantilla.py estrategias/mi_estrategia.py
python backtest.py --estrategia mi_estrategia --azar 20
python bot.py --estrategia mi_estrategia --live
```

`senal` recibe las velas cerradas y devuelve `1` (largo), `-1` (corto) o `0` (fuera). El bot pone las órdenes, calcula el tamaño y aplica el stop y la pérdida máxima.

## Usa Claude con la skill del repo

El repo trae la skill `bitget-bot` en `.claude/skills/`. Abre Claude Code en la carpeta y pide, por ejemplo:

- «Ayúdame a correr el bot en demo.»
- «Explícame este error de Bitget.»
- «Crea una estrategia en estrategias/ que combine RSI y Bollinger, y hazle backtest.»

La skill sabe las reglas del taller: solo demo, nunca leer tus llaves y probar antes de operar.

## Guarda tus cambios en tu fork

```bash
git add estrategias/mi_estrategia.py
git commit -m "Mi estrategia"
git push
```

`.env` está en `.gitignore`: tus llaves no se suben.

← [6 · Seguridad, errores y FAQ](06-seguridad-y-faq.md) · [Índice de guías](README.md)
