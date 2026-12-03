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

## Usa Claude con la skill del repo

El repo trae la skill `bitget-bot` en `.claude/skills/`. Abre Claude Code en la carpeta y pide, por ejemplo:

- «Ayúdame a correr el bot en demo.»
- «Explícame este error de Bitget.»
- «Agrega un filtro de tendencia de 1 hora a la señal de bot.py y pruébalo en papel.»

La skill sabe las reglas del taller: solo demo, nunca leer tus llaves y probar antes de operar.

## Guarda tus cambios en tu fork

```bash
git add bot.py
git commit -m "Mi versión del bot"
git push
```

`.env` está en `.gitignore`: tus llaves no se suben.

← [6 · Seguridad, errores y FAQ](06-seguridad-y-faq.md) · [Índice de guías](README.md)
