# 7 · Tu bot en 5 pasos

Tiempo: unos 20 minutos. Es la ruta corta del taller: al final tienes tu propio bot operando en tu cuenta de Bitget con un monto pequeño.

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

## 3. Pega tu API key

Crea la key siguiendo la [guía 2](02-api-key-demo.md) y pégala en `.env` con tu editor. Deja `BITGET_DEMO=0` (cuenta real) y ten 10 a 20 USDT de saldo.

## 4. Revisa la conexión

```bash
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
python herramientas/check_conexion.py
```

La sección **PRIVADO** debe salir en ✅.

## 5. Corre tu bot

Primero activa el entorno (en cada terminal nueva). Si ves `command not found: python`, te faltó este paso:

```bash
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
python bot.py                      # papel: precios reales, órdenes simuladas
python bot.py --live --real --usdt 10   # real: órdenes de 10 USDT en tu cuenta
```

Con `--live --real` verás la posición en Bitget (Futures → Positions). Es dinero real: el bot cierra con un stop de 2 % y se detiene si la sesión pierde 10 %. Detén el bot con **Ctrl+C**. Si quieres que cierre la posición al salir, agrega `--cerrar-al-salir`.

Para ver más movimiento en una demostración corta:

```bash
python bot.py --live --real --tf 1m --rapida 3 --lenta 8 --usdt 10
```

## 6. Cambia de estrategia o crea la tuya

El bot corre cualquier archivo de `estrategias/`. Pruébala primero con velas reales; no necesitas llaves:

```bash
python backtest.py --todas                          # compara las estrategias base
python bot.py --estrategia rsi                      # papel
python bot.py --estrategia rsi --live --real --usdt 10   # real
```

Para la tuya, copia la plantilla y cambia la función `senal`:

```bash
cp estrategias/plantilla.py estrategias/mi_estrategia.py
python backtest.py --estrategia mi_estrategia --azar 20
python bot.py --estrategia mi_estrategia --live --real --usdt 10
```

`senal` recibe las velas cerradas y devuelve `1` (largo), `-1` (corto) o `0` (fuera). El bot pone las órdenes, calcula el tamaño y aplica el stop y la pérdida máxima.

## Usa Claude con la skill del repo

El repo trae la skill `bitget-bot` en `.claude/skills/`. Abre Claude Code en la carpeta y pide, por ejemplo:

- «Ayúdame a correr el bot con 10 USDT.»
- «Explícame este error de Bitget.»
- «Crea una estrategia en estrategias/ que combine RSI y Bollinger, y hazle backtest.»

La skill sabe las reglas del taller: montos pequeños, nunca leer tus llaves y probar antes de operar.

## Guarda tus cambios en tu fork

```bash
git add estrategias/mi_estrategia.py
git commit -m "Mi estrategia"
git push
```

`.env` está en `.gitignore`: tus llaves no se suben.

← [6 · Seguridad, errores y FAQ](06-seguridad-y-faq.md) · [Índice de guías](README.md) · Siguiente: [8 · Varios bots y servidor →](08-varios-bots-y-servidor.md)
