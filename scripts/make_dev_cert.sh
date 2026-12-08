#!/usr/bin/env bash
# Create a self-signed TLS certificate for running Liquidio over HTTPS on the office LAN (REQ-407).
# Browsers will warn once because the certificate is self-signed; for a public deployment use a real
# certificate (e.g. Let's Encrypt behind Caddy or nginx) instead.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p certs
IP=$(ip route get 1.1.1.1 2>/dev/null | awk '{for(i=1;i<=NF;i++) if($i=="src") print $(i+1)}' | head -1 || true)
SAN="DNS:localhost,IP:127.0.0.1"
[ -n "${IP:-}" ] && SAN="$SAN,IP:$IP"
openssl req -x509 -newkey rsa:2048 -nodes -days 825 \
  -keyout certs/liquidio-key.pem -out certs/liquidio-cert.pem \
  -subj "/CN=Liquidio (development)" -addext "subjectAltName=$SAN"
chmod 600 certs/liquidio-key.pem
echo "Created certs/liquidio-cert.pem for $SAN"
echo "Start with HTTPS:  HTTPS=1 bash scripts/dev.sh"
