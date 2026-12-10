# 2 · Tu API key

Tiempo: unos 10 minutos, si ya tienes KYC y 2FA ([guía 0](00-antes-del-taller.md)).

Una **API key** deja que tu código opere tu cuenta sin tu contraseña. En el taller la creamos en tu **cuenta real** y operamos con **poco dinero (10 a 20 USDT)**. Es dinero de verdad: puedes perderlo. Por eso la key **nunca** lleva permiso de retiro y el bot tiene stop y pérdida máxima.

¿Prefieres practicar sin dinero? Al final de esta guía está cómo crear una **Demo API key**.

## 1. Crea la key en Bitget

Hazlo desde la **web en la laptop**:

1. Entra a [bitget.com](https://www.bitget.com) con tu cuenta.
2. Haz clic en tu **foto de perfil** (arriba a la derecha) → **API keys**. Es la página [bitget.com/account/newapi](https://www.bitget.com/account/newapi).
3. Presiona **+ Create API key** y elige el tipo **generada por el sistema** (system-generated, también llamada HMAC).

**4. Llena el formulario:**

| Campo | Qué poner |
|---|---|
| Nombre | `taller-criptounam` |
| Passphrase | Una contraseña nueva **que anotes**. Bitget no la puede recuperar. |
| Permisos | **Trading de la cuenta unificada: lectura y escritura**, y **gestión de la cuenta: lectura**. |
| Retiros | **Nunca** lo actives. |
| IP | Déjalo vacío durante el taller (tu IP cambia de red en red). |

Los nombres exactos de los permisos pueden cambiar un poco; lo importante es **lectura + trading, nunca retiros**.

**5. Confirma** con tu código de 2FA, correo o SMS.

**6. Copia tus llaves.** Bitget te muestra tres datos: **API key**, **Secret key** y tu **Passphrase**. El Secret **solo se muestra una vez**: cópialo ahora.

## 2. Pon las llaves en tu `.env`

Abre el archivo `.env` (lo creaste en la guía 1) con cualquier editor y llénalo:

```bash
BITGET_DEMO=0
BITGET_API_KEY=bg_xxxxxxxxxxxxxxxxxxxx
BITGET_SECRET_KEY=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
BITGET_PASSPHRASE=la-que-elegiste
```

- Sin comillas y sin espacios alrededor del `=`.
- **Una key creada en modo Demo solo sirve en Demo, y una de modo real solo en real.** Si mezclas, el chequeo de conexión falla con el error `40006`.
- `BITGET_DEMO=0` significa cuenta real. Con una Demo API key va `BITGET_DEMO=1`: así cada petición lleva el encabezado `paptrading: 1`, que la dirige al entorno demo.
- `.env` está en `.gitignore`: **nunca** lo subas a GitHub ni lo compartas por chat.

## 3. Prueba la conexión

```bash
python herramientas/check_conexion.py
```

Resultado esperado:

```
Entorno: REAL   ·   símbolo de prueba: BTCUSDT
...
═══ 2. PRIVADO: con tu .env ═══
  Firma: HMAC
  ✅ posiciones           0 abiertas
  ✅ órdenes pendientes   0 pendientes
  ✅ saldo                equity = 20 USDT        ← tu saldo

  🎉 Tu API key funciona. Ya puedes seguir con la guía 03.
```

Si algo sale en ❌, debajo aparece una flecha `→` con lo que significa ese código de error. La lista completa está en la [guía 6](06-seguridad-y-faq.md#errores-de-bitget).

## 4. Fondea tu cuenta con poco

Para que el bot opere necesitas saldo en USDT en tu cuenta (10 a 20 USDT alcanzan: cada orden del taller es de 10 USDT). Deposita o compra USDT en Bitget y revisa que aparezca en tus activos. Nunca pongas dinero que no puedas perder.

## Cómo funciona por dentro

Cada petición privada va firmada. El código en `shared/bitget_client.py` hace esto:

```python
prehash = timestamp + "GET" + "/api/v3/account/assets" + body
firma   = base64( HMAC_SHA256(secret_key, prehash) )
```

Y manda la firma en los encabezados `ACCESS-KEY`, `ACCESS-SIGN`, `ACCESS-TIMESTAMP` y `ACCESS-PASSPHRASE`. Así Bitget sabe que la petición es tuya y que nadie la alteró en el camino, sin que tu secret viaje por internet.

## Opcional: practicar sin dinero (Demo)

Bitget tiene un modo **Demo trading** con fondos simulados. Su página de API keys es la misma dirección que en real, así que si entras directo solo verás tus llaves reales. Primero entra al modo Demo:

**1. Abre el modo Demo.** En la barra de arriba pasa el mouse por **Futures** y, abajo en *Explore*, entra a **Demo trading**.

![Menú Futures → Demo trading](img/demo-1-menu-futures.png)

**2. Elige "UTA demo trading"** (cuenta unificada de prueba, con fondos simulados). Este repo usa la API v3, que es la de la cuenta unificada (UTA).

![Demo trading → UTA demo trading](img/demo-2-uta-demo-trading.png)

**3. Confirma que estás en Demo.** Junto al logo de Bitget debe decir **Demo UTA**. Arriba a la derecha aparece el botón **← Live** (o **Live trading**) para regresar al modo real: no lo presiones todavía.

![Encabezado con la etiqueta Demo UTA](img/demo-3-encabezado-demo-uta.png)

**4. Abre la gestión de API del modo Demo.** Haz clic en tu **foto de perfil** (arriba a la derecha) → **API management**.

![Menú del perfil → API management](img/demo-4-api-management.png)

Llegas a **Manage API keys**, pero ahora con la etiqueta **Demo** junto al logo. Si no ves esa etiqueta, regresaste al modo real: repite desde el paso 1.

Ahí presiona **Create API key** y sigue el mismo formulario. En `.env` pon `BITGET_DEMO=1` y corre el bot con `python bot.py --live` (sin `--real`). Una key Demo solo sirve en Demo y una real solo en real.

← [1 · Instalación](01-instalacion.md) · Siguiente: [3 · Datos y backtest →](03-datos-y-backtest.md)
