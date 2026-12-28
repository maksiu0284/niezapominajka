#!/usr/bin/env bash
# Niezapominajka – instalacja serwera (Debian / Ubuntu / inne z systemd)
# Użycie: sudo ./install.sh [--port 8000] [--tylko-lokalnie | --cala-siec]
#   --tylko-lokalnie  program słucha tylko na 127.0.0.1 (np. gdy telefony łączą się wyłącznie przez Tailscale Serve)
#   --cala-siec       program dostępny w sieci firmowej (domyślnie)
# Bez opcji aktualizacja zostawia port i tryb z poprzedniej instalacji.
set -euo pipefail
UNIT=/etc/systemd/system/niezapominajka.service
PORT=""
HOST=""
while [ $# -gt 0 ]; do
  case "$1" in
    --port) PORT="${2:-}"; shift; shift || true ;;
    --tylko-lokalnie) HOST="127.0.0.1"; shift ;;
    --cala-siec) HOST="0.0.0.0"; shift ;;
    *) echo "Nieznana opcja: $1"; exit 1 ;;
  esac
done
if [ -z "$PORT" ] && [ -f "$UNIT" ]; then
  PORT="$(sed -n 's/^Environment="\{0,1\}NIEZAPOMINAJKA_PORT=\([0-9]\{1,5\}\).*/\1/p' "$UNIT" | tail -n 1)"
fi
if [ -z "$HOST" ] && [ -f "$UNIT" ]; then
  HOST="$(sed -n 's/^Environment="\{0,1\}NIEZAPOMINAJKA_HOST=\([0-9.]\{7,15\}\).*/\1/p' "$UNIT" | tail -n 1)"
fi
HOST="${HOST:-0.0.0.0}"
PORT="${PORT:-8000}"
if ! [[ "$PORT" =~ ^[0-9]{1,5}$ ]] || [ "$PORT" -lt 1 ] || [ "$PORT" -gt 65535 ]; then echo "Nieprawidłowy port: $PORT"; exit 1; fi
if [ "$(id -u)" -ne 0 ]; then echo "Uruchom przez sudo: sudo ./install.sh"; exit 1; fi
HERE="$(cd "$(dirname "$0")" && pwd)"
DEST=/opt/niezapominajka
DATA=/var/lib/niezapominajka
KEYDIR=/var/lib/niezapominajka-klucz

echo "Instaluję Niezapominajkę w $DEST, dane: $DATA, klucz: $KEYDIR, port: $PORT, adres: $HOST"
id niezapominajka >/dev/null 2>&1 || useradd --system --home-dir "$DATA" --shell /usr/sbin/nologin niezapominajka
systemctl stop niezapominajka 2>/dev/null || true
rm -rf "$DEST.new"
mkdir -p "$DEST.new"
cp -a "$HERE/python" "$HERE/app" "$DEST.new/"
cp -a "$HERE/uninstall.sh" "$HERE/LICENSE" "$HERE/README.md" "$DEST.new/" 2>/dev/null || true
cp -a "$HERE/niezapominajka-https" "$DEST.new/"
rm -rf "$DEST.old"; [ -d "$DEST" ] && mv "$DEST" "$DEST.old"
mv "$DEST.new" "$DEST"; rm -rf "$DEST.old"
# Dane i klucz szyfrujący tylko dla konta programu (od 1.2.0: 700/600).
mkdir -p "$DATA" "$KEYDIR"
chown -R niezapominajka:niezapominajka "$DATA" "$KEYDIR"
chmod 700 "$DATA" "$KEYDIR"
find "$DATA" "$KEYDIR" -type d -exec chmod 700 {} + ; find "$DATA" "$KEYDIR" -type f -exec chmod 600 {} +
# Od 1.2.0: polecenie HTTPS dla serwera bez ekranu (sudo niezapominajka-https status|wlacz|napraw|wylacz).
install -m 0755 "$DEST/niezapominajka-https" /usr/local/bin/niezapominajka-https
sed -e "s/NIEZAPOMINAJKA_PORT=8000/NIEZAPOMINAJKA_PORT=$PORT/" -e "s/NIEZAPOMINAJKA_HOST=0.0.0.0/NIEZAPOMINAJKA_HOST=$HOST/" \
  "$HERE/niezapominajka.service" > "$UNIT"
systemctl daemon-reload
systemctl enable --now niezapominajka
if [ "$HOST" != "127.0.0.1" ] && command -v ufw >/dev/null 2>&1 && ufw status | grep -q "Status: active"; then
  ufw allow "$PORT/tcp" comment "Niezapominajka" || true
fi
sleep 2
IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
echo
systemctl --no-pager --lines=0 status niezapominajka || true
echo
if [ "$HOST" = "127.0.0.1" ]; then
  echo "Gotowe. Program słucha tylko na tym komputerze: http://127.0.0.1:$PORT (telefony – przez Tailscale Serve)."
else
  echo "Gotowe. Otwórz w przeglądarce: http://${IP:-adres-serwera}:$PORT"
fi
# HTTPS: urząd, certyfikat, port i wymóg HTTPS są w folderze danych i w bazie – aktualizacja ich nie zmienia.
HTTPS_INFO="$(/usr/local/bin/niezapominajka-https status --krotko 2>/dev/null || true)"
if [ -n "$HTTPS_INFO" ]; then
  echo "$HTTPS_INFO"
  echo "Porównaj odcisk na telefonie przed instalacją certyfikatu. Pełny stan: sudo niezapominajka-https status"
else
  echo "HTTPS w sieci lokalnej: wyłączony. Włączenie: sudo niezapominajka-https wlacz (albo w panelu: Panel → HTTPS)."
fi
echo "Panel z innego komputera bez otwierania portów: ssh -L 8001:localhost:$PORT UZYTKOWNIK@${IP:-adres-serwera}, potem http://localhost:8001"
if [ -f "$DATA/kod-instalacyjny.txt" ]; then
  echo "Kod instalacyjny do kreatora (pierwsze uruchomienie):"
  grep -Eo '[A-Z0-9]{4}(-[A-Z0-9]{4}){2,}' "$DATA/kod-instalacyjny.txt" | head -n 1
fi
echo "Klucz szyfrujący sekrety: $KEYDIR – zrób jego kopię razem z kopią zapasową zaszyfrowaną hasłem."
echo "Dziennik: journalctl -u niezapominajka -f"
