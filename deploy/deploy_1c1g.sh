#!/bin/bash
set -euo pipefail

APP_DIR="/opt/us-breadth-monitor"
SERVICE_NAME="us-breadth"
PYTHON_BIN="${PYTHON_BIN:-python3.12}"

if [ "${EUID}" -ne 0 ]; then
  echo "[ERROR] Please run with sudo"
  exit 1
fi

if ! command -v "${PYTHON_BIN}" >/dev/null 2>&1; then
  echo "[ERROR] ${PYTHON_BIN} not found (Python 3.12 required)"
  exit 1
fi

echo "[INFO] Checking swap for 1C 1G stability..."
if [ "$(swapon --show | wc -l)" -eq 0 ] && [ ! -f /swapfile ]; then
  fallocate -l 1G /swapfile || dd if=/dev/zero of=/swapfile bs=1M count=1024
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
  sysctl -w vm.swappiness=10 >/dev/null
  echo 'vm.swappiness=10' > /etc/sysctl.d/99-us-breadth-swap.conf
  echo "[OK] 1GB swapfile configured"
fi

echo "[INFO] Installing lightweight OS packages (nginx + sqlite3)..."
apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq nginx sqlite3 logrotate

mkdir -p "${APP_DIR}/data/archive" "${APP_DIR}/config"

if [ ! -x "${APP_DIR}/.venv/bin/python" ]; then
  "${PYTHON_BIN}" -m venv "${APP_DIR}/.venv"
fi
"${APP_DIR}/.venv/bin/pip" install --upgrade pip -q
"${APP_DIR}/.venv/bin/pip" install -r "${APP_DIR}/requirements_v2.txt" -q

chown -R www-data:www-data "${APP_DIR}/data" "${APP_DIR}/config"
chmod 750 "${APP_DIR}/data" "${APP_DIR}/config"

mkdir -p /etc/systemd/journald.conf.d
cat > /etc/systemd/journald.conf.d/us-breadth.conf << 'EOF'
[Journal]
SystemMaxUse=50M
EOF
systemctl restart systemd-journald || true

cp "${APP_DIR}/deploy/us-breadth.service" "/etc/systemd/system/${SERVICE_NAME}.service"
cp "${APP_DIR}/deploy/nginx-us.conf" /etc/nginx/sites-available/us-breadth.conf
ln -sf /etc/nginx/sites-available/us-breadth.conf /etc/nginx/sites-enabled/us-breadth.conf
rm -f /etc/nginx/sites-enabled/default
cp "${APP_DIR}/deploy/logrotate-us" /etc/logrotate.d/us-breadth

nginx -t
systemctl daemon-reload
systemctl enable "${SERVICE_NAME}" nginx
systemctl restart "${SERVICE_NAME}" nginx

echo "[OK] Deployed ${SERVICE_NAME} on 1C 1G host"
echo "[INFO] Next: run probe_longbridge.py and verify config/auth.secret.json before exposing public port 80"
