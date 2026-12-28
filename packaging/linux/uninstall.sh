#!/usr/bin/env bash
# Niezapominajka – odinstalowanie serwera. Dane w /var/lib/niezapominajka i klucz w /var/lib/niezapominajka-klucz zostają,
# chyba że podasz --usun-dane.
set -euo pipefail
if [ "$(id -u)" -ne 0 ]; then echo "Uruchom przez sudo"; exit 1; fi
UNIT=/etc/systemd/system/niezapominajka.service
PORT="$(sed -n 's/^Environment="\{0,1\}NIEZAPOMINAJKA_PORT=\([0-9]\{1,5\}\).*/\1/p' "$UNIT" 2>/dev/null | tail -n 1 || true)"
systemctl disable --now niezapominajka 2>/dev/null || true
rm -f "$UNIT"
systemctl daemon-reload
rm -rf /opt/niezapominajka
rm -f /usr/local/bin/niezapominajka-https
# Tylko reguła dodana przez instalator (port i komentarz „Niezapominajka”).
if [ -n "$PORT" ] && command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | grep -Eq "^$PORT/tcp .*# Niezapominajka[[:space:]]*$"; then
  ufw --force delete allow "$PORT/tcp" >/dev/null || true
  echo "Usunięto regułę zapory dla portu $PORT."
fi
# Reguła HTTPS, jeśli dodano ją komendą z instrukcji (komentarz „Niezapominajka HTTPS”).
if command -v ufw >/dev/null 2>&1; then
  ufw status numbered 2>/dev/null | grep -E "# Niezapominajka HTTPS[[:space:]]*$" | sed -n 's/^\[ *\([0-9]\+\)\].*/\1/p' | sort -rn | \
    while read -r n; do ufw --force delete "$n" >/dev/null || true; echo "Usunięto regułę zapory dla HTTPS."; done || true
fi
if [ "${1:-}" = "--usun-dane" ]; then
  rm -rf /var/lib/niezapominajka /var/lib/niezapominajka-klucz
  userdel niezapominajka 2>/dev/null || true
  echo "Usunięto program i dane."
else
  echo "Usunięto program. Dane zostały w /var/lib/niezapominajka, klucz szyfrujący w /var/lib/niezapominajka-klucz."
fi
