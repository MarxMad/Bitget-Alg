#!/usr/bin/env bash
# Instala la flota en un servidor Ubuntu 22.04/24.04 (DigitalOcean, Hetzner, AWS EC2 o Lightsail…).
# Córrelo como root en el servidor:
#   curl -fsSL https://raw.githubusercontent.com/MarxMad/Bitget-Alg/main/despliegue/instalar-vps.sh | sudo bash
# o, si ya clonaste el repo:  sudo bash despliegue/instalar-vps.sh
set -euo pipefail

REPO="${REPO:-https://github.com/MarxMad/Bitget-Alg.git}"
DIR=/home/bot/Bitget-Alg

echo "▶ Paquetes del sistema"
apt-get update -qq
apt-get install -y -qq python3 python3-venv git >/dev/null

echo "▶ Usuario 'bot' (la flota no corre como root)"
id bot >/dev/null 2>&1 || useradd --create-home --shell /bin/bash bot

echo "▶ Código en $DIR"
if [ -d "$DIR/.git" ]; then
  sudo -u bot git -C "$DIR" pull --ff-only
else
  sudo -u bot git clone -q "$REPO" "$DIR"
fi

echo "▶ Entorno de Python"
sudo -u bot python3 -m venv "$DIR/.venv"
sudo -u bot "$DIR/.venv/bin/pip" install -q -r "$DIR/despliegue/requirements.txt"

echo "▶ Archivos de configuración"
[ -f "$DIR/flota.txt" ] || sudo -u bot cp "$DIR/flota.ejemplo.txt" "$DIR/flota.txt"
if [ ! -f "$DIR/.env" ]; then
  sudo -u bot cp "$DIR/.env.example" "$DIR/.env" 2>/dev/null || sudo -u bot touch "$DIR/.env"
fi
chmod 600 "$DIR/.env"

echo "▶ Servicio de systemd"
cp "$DIR/despliegue/flota.service" /etc/systemd/system/flota.service
systemctl daemon-reload
systemctl enable flota >/dev/null

cat <<FIN

✔ Listo. Falta lo que solo tú puedes hacer:

  1. Tus llaves:        sudo -u bot nano $DIR/.env
                        (BITGET_API_KEY, BITGET_SECRET_KEY, BITGET_PASSPHRASE, BITGET_DEMO,
                         y FLOTA_MODO=papel | demo | real)
  2. Tus bots:          sudo -u bot nano $DIR/flota.txt
  3. Revisa la conexión: sudo -u bot $DIR/.venv/bin/python $DIR/herramientas/check_conexion.py
  4. Arranca:           sudo systemctl start flota
  5. Míralo en vivo:    journalctl -u flota -f        (o: tail -f $DIR/logs/*.log)
     Detenlo:           sudo systemctl stop flota
FIN
