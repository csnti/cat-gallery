#!/usr/bin/env bash
# Serve the gallery on the local network (Ctrl-C to stop).
#   ./serve.sh            -> http://<this-machine-ip>:8765/
#   ./serve.sh 9000       -> custom port
#   BIND=127.0.0.1 ./serve.sh   -> localhost only
cd "$(dirname "$0")" || exit 1
PORT="${1:-8765}"
BIND="${BIND:-0.0.0.0}"
DIR="${DIR:-$PWD/docs}"

echo "Serving $DIR on:"
echo "  http://localhost:$PORT/"
if [ "$BIND" = "0.0.0.0" ]; then
  for ip in $(hostname -I 2>/dev/null); do
    case "$ip" in *:*) continue;; esac
    echo "  http://$ip:$PORT/"
  done
fi
echo "(Ctrl-C to stop)"
exec python3 -m http.server "$PORT" --bind "$BIND" --directory "$DIR"
