#!/bin/bash
set -e
echo "xPay tunnel — exposes :3000 (frontend) and :8000 (backend)"
if command -v cloudflared >/dev/null 2>&1; then
  echo "Using cloudflared..."
  cloudflared tunnel --url http://localhost:3000
elif command -v ngrok >/dev/null 2>&1; then
  echo "Using ngrok..."
  ngrok http 3000 --host-header=rewrite
else
  echo "No tunneling binary found. Install cloudflared (https://developers.cloudflare.com/cloudflare-one/connections/connect/install/) or ngrok (https://ngrok.com/download)"
  echo "Fallback: try ssh -R 80:localhost:3000 nokey.example.com (not recommended for public demo)"
  exit 1
fi
