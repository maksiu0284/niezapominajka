#!/usr/bin/env bash
# Odświeża pliki wymagań z sumami kontrolnymi. Data odcięcia = dziś minus 7 dni (zasada Z10).
# Użycie: bash wymagania/odswiez.sh [RRRR-MM-DD]   (wymaga programu uv)
set -euo pipefail
cd "$(dirname "$0")/.."
DO=${1:-$(date -u -d '7 days ago' +%F)}
C="--exclude-newer ${DO}T00:00:00Z --generate-hashes --universal --python-version 3.15 --no-header"
{ echo "# Niezapominajka – biblioteki programu z sumami kontrolnymi (pip sprawdza je przy instalacji)."
  echo "# Źródło: wymagania/program.in. Zasada Z10: tylko wersje opublikowane co najmniej 7 dni wcześniej."
  echo "# Odświeżenie: bash wymagania/odswiez.sh RRRR-MM-DD (data odcięcia)"
  uv pip compile $C wymagania/program.in; } > requirements.txt
{ echo "# Windows: program, ikona w zasobniku i PyInstaller (z sumami kontrolnymi)."
  uv pip compile $C wymagania/windows.in -c requirements.txt; } > wymagania/windows.txt
# PyInstaller nie dołącza python3t.dll – w paczkach Windows tylko zwykłe paczki abi3 (bez „abi3t”).
python3 wymagania/bez_abi3t.py wymagania/windows.txt
{ echo "# Testy i kontrola bezpieczeństwa (z sumami kontrolnymi)."
  uv pip compile $C wymagania/testy.in -c requirements.txt; } > wymagania/testy.txt
echo "Gotowe (odcięcie $DO). Uruchom testy i pip-audit przed wydaniem."
