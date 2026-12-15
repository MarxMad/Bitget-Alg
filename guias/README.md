# Guías del taller

Síguelas en orden. Cada una dice cuánto tarda y cómo saber que terminaste.

| # | Guía | Tiempo | Terminaste cuando… |
|---|---|---|---|
| 0 | [Antes del taller](00-antes-del-taller.md) | 15 min + espera del KYC | Tu KYC dice "Verificado" y tienes 2FA |
| 1 | [Instalación](01-instalacion.md) | 15 min | `python herramientas/check_conexion.py` muestra la parte pública en ✅ |
| 2 | [Tu API key](02-api-key-demo.md) | 10 min | La parte privada también sale en ✅ |
| 3 | [Datos y backtest](03-datos-y-backtest.md) | 30 min | Corriste un backtest y entiendes por qué el resultado de train ≠ test |
| 4 | [Catálogo de estrategias](04-estrategias.md) | lectura | Sabes cuál probar y por qué |
| 5 | [De papel a real](05-despliegue.md) | 15 min | Tu bot corrió un ciclo en papel y uno con dinero real (10 USDT) |
| 6 | [Seguridad, errores y FAQ](06-seguridad-y-faq.md) | consulta | — |
| 7 | [Tu bot en 5 pasos](07-tu-bot-en-5-pasos.md) | 20 min | `python bot.py --live --real --usdt 10` colocó una orden y probaste otra estrategia |
| 8 | [Varios bots, horario y servidor](08-varios-bots-y-servidor.md) | 20 min | `python flota.py` corre 5 bots a la vez y sabes cuánto capital piden |

## El semáforo del taller

Al llegar te preguntaremos tu color:

- 🟢 **Verde:** KYC aprobado, 2FA activo, repo instalado. Llegas directo a la guía 2.
- 🟡 **Amarillo:** KYC aprobado pero falta 2FA o la instalación. Lo resolvemos en la mesa de soporte (14:00–15:00).
- 🔴 **Rojo:** KYC pendiente. Puedes seguir todo el taller con datos públicos y hacer la parte de órdenes en pareja.
