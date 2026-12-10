# Bitget-Algoritmo-API

Bots de trading algorítmico para **Bitget** en Python: desde descargar datos y hacer un backtest honesto hasta desplegar un bot que opera solo.

Es el repo del **Taller de Trading Algorítmico de CriptoUNAM × Bitget**. Se opera en tu **cuenta real con poco dinero** (10 a 20 USDT), con stop y pérdida máxima. Si prefieres no arriesgar nada, también funciona en el modo Demo de Bitget.

> ⚠️ Material educativo, no asesoría financiera. La mayoría de las estrategias de este repo **no tienen ventaja** después de comisiones, y el repo lo documenta. Ese es justo el aprendizaje.

---

## Empieza aquí

| Paso | Guía | Cuándo |
|---|---|---|
| 0 | [Antes del taller](guias/00-antes-del-taller.md): cuenta, KYC, 2FA | **Una semana antes** |
| 1 | [Instalación](guias/01-instalacion.md): Python, repo, dependencias | Antes del taller |
| 2 | [Tu API key](guias/02-api-key-demo.md): crearla y probarla | Taller, min 10–30 |
| 3 | [Datos y backtest](guias/03-datos-y-backtest.md) | Taller, min 30–70 |
| 4 | [Catálogo de estrategias](guias/04-estrategias.md) | Taller y después |
| 5 | [Despliegue](guias/05-despliegue.md): papel → real con poco → contenedor | Taller, min 80–115 |
| 6 | [Seguridad, errores y FAQ](guias/06-seguridad-y-faq.md) | Cuando algo falle |

Índice completo: [`guias/`](guias/README.md).

## Inicio rápido: tu bot en 5 pasos

1. Haz **Fork** de este repo en GitHub.
2. Clónalo e instala todo:
   ```bash
   git clone https://github.com/TU-USUARIO/Bitget-Alg.git && cd Bitget-Alg
   bash scripts/setup.sh      # Windows: powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
   ```
3. Pega tu API key en `.env` con `BITGET_DEMO=0` ([guía 2](guias/02-api-key-demo.md)).
4. Revisa: `python herramientas/check_conexion.py`
5. Corre el bot: `python bot.py` (papel) y `python bot.py --live --real --usdt 10` (real, con poco).

Lo único que pones tú son las tres llaves de tu API key en `.env`. Todo lo demás ya está conectado.

Detalle en la [guía 7](guias/07-tu-bot-en-5-pasos.md). Con Claude Code, la skill [`bitget-bot`](.claude/skills/bitget-bot/SKILL.md) te guía paso a paso.

## Estrategias base: construye sobre ellas

Cada archivo de [`estrategias/`](estrategias/) es una estrategia que el bot y el backtest usan por su nombre.

| Estrategia | Idea | Parámetros |
|---|---|---|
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

## Estructura

```
Bitget-Algoritmo-API/
├── bot.py              ← el bot: corre cualquier estrategia en papel o en tu cuenta
├── backtest.py         ← prueba cualquier estrategia con velas reales de Bitget
├── estrategias/        ← estrategias base + plantilla (aquí construyes la tuya)
├── guias/              ← guías paso a paso para asistentes (empieza aquí)
├── herramientas/       ← utilidades generales
│   ├── check_conexion.py     revisa tu API key (solo lectura)
│   ├── descargar_datos.py    baja velas históricas de Bitget a data/bitget/
│   ├── scan_edges.py         prueba familias de estrategias en muchos activos
│   ├── significance_check.py ¿el resultado se distingue del azar?
│   └── walkforward.py        validación walk-forward (entrenar → probar)
├── strategies/         ← investigación avanzada: cross-sectional, market maker y más
├── scripts/            ← instalación en un paso (setup.sh / setup.ps1)
├── shared/             ← cliente de Bitget, configuración y motor de backtest
├── deploy/             ← Docker, systemd y Vercel
├── api/  dashboard.html  vercel.json   ← panel y cron en Vercel (cross-sectional)
├── Dockerfile  docker-compose.yml      ← contenedor del market maker
└── .env.example        ← plantilla de variables (copia a .env)
```

`data/` y `.env` están en `.gitignore`: tus datos y tus llaves nunca se suben.

## Investigación avanzada

Estrategias más complejas, con su propio backtest y resultados documentados:

| Estrategia | Estado | Carpeta |
|---|---|---|
| Cross-sectional momentum | ✅ Única que superó su prueba de azar | [`cross_sectional`](strategies/cross_sectional/) |
| Market maker por volatilidad | 🟡 Breakeven: genera volumen sin perder | [`mm_bitget`](strategies/mm_bitget/) |
| Trend-following (cruce de EMAs) | 🟡 Robusto en XLM, no en ETH | [`trend_following`](strategies/trend_following/) |
| Momentum multi-timeframe | ❌ Sin ventaja robusta | [`momentum_mtf`](strategies/momentum_mtf/) |
| Funding carry, pares ETH/BTC, reversión con régimen | 📝 Ideas sin implementar | [`strategies/`](strategies/) |

Detalle de cada una, con comandos y resultados: [guía 04](guias/04-estrategias.md).

## Licencia

MIT. Úsalo para aprender; si operas con dinero real, la responsabilidad es tuya.
