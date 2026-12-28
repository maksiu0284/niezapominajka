#!/usr/bin/env bash
# Krok 2 i 3 publikacji: pobranie szkicu do prób, potem udostępnienie. Instrukcja: PUBLIKACJA.md
set -euo pipefail
cd "$(dirname "$0")"
repo=maksiu0284/niezapominajka
v=${1:-}
[[ "$v" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ && ( ${2:-} == --test || ${2:-} == --publikuj ) ]] ||
  { echo "Użyj: bash opublikuj-wersje.sh 1.1.2 --test  albo  --publikuj '/pełna/ścieżka/do/zestawu'"; exit 1; }
export GH_PAGER=cat
gh auth status -h github.com
odcisk() {
  gh api --paginate "repos/$repo/releases?per_page=100" --jq '.[] | select(.draft == true) | [.tag_name,.id,.updated_at,([.assets[].id]|sort|map(tostring)|join(","))] | @tsv' |
    awk -v tag="v$v" '$1==tag {print; n++} END{if(n!=1)exit 1}'
}
przed=$(odcisk) || { echo "Brak jednoznacznego szkicu v$v. Nic nie publikuję."; exit 1; }
work=$(mktemp -d "$HOME/niezapominajka-odbior-$v-XXXXXXXX")
gh release download "v$v" -R "$repo" --dir "$work"
cd "$work"
python3 - "$v" <<'PY'
import hashlib
import sys
from pathlib import Path
v = sys.argv[1]
files = [f"Niezapominajka-{v}-instalator.exe", f"Niezapominajka-{v}-przenosna.exe", f"Niezapominajka-{v}-x86_64.AppImage", f"niezapominajka-{v}-linux-serwer.tar.gz"]
if {p.name for p in Path(".").iterdir()} - {"niezapominajka-sbom.spdx.json"} != {*files, "SHA256SUMS.txt"}:
    raise SystemExit("Nieprawidłowy zestaw plików w szkicu")
for f in files:
    if Path(f).stat().st_size < 1_000_000:
        raise SystemExit("Plik jest za mały: " + f)
if set(Path("SHA256SUMS.txt").read_text().splitlines()) != {hashlib.sha256(Path(f).read_bytes()).hexdigest() + "  " + f for f in files}:
    raise SystemExit("Niezgodne sumy SHA256")
print("Wszystkie cztery sumy SHA256 są poprawne")
PY
# Poświadczenia pochodzenia: każda paczka zbudowana przez przepływ wydania tego repozytorium.
for f in Niezapominajka-"$v"-instalator.exe Niezapominajka-"$v"-przenosna.exe Niezapominajka-"$v"-x86_64.AppImage niezapominajka-"$v"-linux-serwer.tar.gz; do
  gh attestation verify "$f" -R "$repo" --signer-workflow "$repo/.github/workflows/wydanie.yml" >/dev/null ||
    { echo "Brak poprawnego poświadczenia pochodzenia: $f. Nic nie publikuję."; exit 1; }
done
echo "Poświadczenia pochodzenia wszystkich czterech paczek są poprawne"
chmod +x ./*.AppImage
echo "Pobrano do: $work"
if [[ "$2" == --test ]]; then
  echo "To tylko kontrola. Nic nie opublikowano."
  echo "Po próbach na Windows i Linux: bash opublikuj-wersje.sh $v --publikuj '$work'"
  exit 0
fi
[[ ${3:-} == /* && -f "$3/SHA256SUMS.txt" ]] || { echo "Podaj pełną ścieżkę do sprawdzonego zestawu."; exit 1; }
cmp -s "$3/SHA256SUMS.txt" SHA256SUMS.txt || { echo "To inny zestaw niż sprawdzony. Zatrzymano."; exit 1; }
(cd "$3" && sha256sum --check --strict SHA256SUMS.txt)
echo "Wydanie v$v stanie się publiczne i najnowsze. Poprzednie wydania zostają bez zmian."
read -r -p "Po próbach na Windows i Linux wpisz PUBLIKUJ-$v: " ok
[[ "$ok" == "PUBLIKUJ-$v" ]] || { echo "Przerwano. Nic nie opublikowano."; exit 1; }
teraz=$(odcisk)
[[ "$przed" == "$teraz" ]] || { echo "Szkic zmienił się w trakcie. Ponów kontrolę."; exit 1; }
rid=$(cut -f2 <<< "$teraz")
[[ "$rid" =~ ^[0-9]+$ ]] || exit 1
gh api --method PATCH "repos/$repo/releases/$rid" -F draft=false -f make_latest=true --jq .html_url
gh release view "v$v" -R "$repo" --json url,isDraft
