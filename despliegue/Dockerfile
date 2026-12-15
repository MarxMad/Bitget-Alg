# Imagen de la flota de bots. Sirve para Railway, AWS, un VPS con Docker o tu compu.
#   docker build -f despliegue/Dockerfile -t flota .
#   docker run --rm --env-file .env flota                    # papel, con flota.ejemplo.txt
#   docker run -d --restart unless-stopped --env-file .env \
#       -v "$PWD/flota.txt:/app/flota.txt" -e FLOTA_MODO=real flota
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

COPY despliegue/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY . .
RUN useradd --create-home bot && chown -R bot /app
USER bot

# Las llaves llegan como variables de entorno (nunca dentro de la imagen).
# FLOTA_MODO = papel | demo | real      FLOTA_BOTS = el contenido de flota.txt (opcional)
CMD ["python", "flota.py"]
