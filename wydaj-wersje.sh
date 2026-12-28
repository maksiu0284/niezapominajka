#!/usr/bin/env bash
# Publikacja kodu: najpierw próba w pull requeście, potem połączenie z main i tag. Instrukcja: PUBLIKACJA.md
#   bash wydaj-wersje.sh X.Y.Z --test    testy lokalne (rozpakowane źródła albo kopia git) – nic nie wysyła
#   bash wydaj-wersje.sh X.Y.Z --proba   wysyła gałąź wydanie-X.Y.Z i otwiera pull request do main:
#                                        GitHub buduje i sprawdza wszystkie paczki, bez tagu, szkicu i wydania
#   bash wydaj-wersje.sh X.Y.Z           po zielonej próbie: łączy pull request z main i wysyła tag vX.Y.Z
set -euo pipefail
cd "$(dirname "$0")"
repo=maksiu0284/niezapominajka
export GH_PAGER=cat
v=$(sed -n 's/^APP_VERSION = "\(.*\)"/\1/p' app/config.py)
tryb=${2:-}
[[ -n "$v" && ${1:-} == "$v" ]] || { echo "Użyj: bash wydaj-wersje.sh $v [--test|--proba]"; exit 1; }
[[ -z "$tryb" || "$tryb" == --test || "$tryb" == --proba ]] || { echo "Nieznana opcja: $tryb. Użyj --test, --proba albo pomiń."; exit 1; }
galaz="wydanie-$v"
# Rozpakowane źródła mają spis plików z sumami – sprawdzamy go przed i po testach.
[[ -f PLIKI.sha256 ]] && python3 packaging/zrodla.py --sprawdz
work=$(mktemp -d "$HOME/niezapominajka-publikacja-$v-XXXXXXXX")
echo "Oddzielny katalog roboczy: $work"
python3 -m venv "$work/venv"
"$work/venv/bin/python" -m pip install -q --require-hashes -r wymagania/testy.txt
"$work/venv/bin/python" -m pytest -q -p no:cacheprovider
"$work/venv/bin/python" -m pip_audit --strict -r requirements.txt -r wymagania/testy.txt --progress-spinner off
sed -E "s/ ?; sys_platform == 'win32'//" wymagania/windows.txt > "$work/windows-wszystkie.txt"
# Wyjątek zatwierdzony przez właściciela 2026-12-28: Pillow GHSA-rr9w-vmjp-9cg9 (ImageMath, bez poprawionej wersji;
# Pillow tylko do ikony w zasobniku Windows). Usunąć po wydaniu poprawki.
"$work/venv/bin/python" -m pip_audit --strict --disable-pip --no-deps -r "$work/windows-wszystkie.txt" --progress-spinner off --ignore-vuln GHSA-rr9w-vmjp-9cg9
"$work/venv/bin/python" -m bandit -q -r app run.py -c wymagania/bandit.yml
[[ -f PLIKI.sha256 ]] && python3 packaging/zrodla.py --sprawdz
if [[ "$tryb" == --test ]]; then echo "Test lokalny zakończony. Na GitHub nic nie wysłano."; exit 0; fi

# Dalej tylko z kopii git na gałęzi wydania, bez niezatwierdzonych zmian.
[[ -d .git || -f .git ]] || { echo "Wysyłka wymaga kopii git (gałąź $galaz). Nic nie wysłano."; exit 1; }
[[ "$(git rev-parse --abbrev-ref HEAD)" == "$galaz" ]] || { echo "Przejdź na gałąź $galaz. Nic nie wysłano."; exit 1; }
[[ -z "$(git status --porcelain)" ]] || { echo "Są niezatwierdzone zmiany. Nic nie wysłano."; exit 1; }
# Na GitHub trafiają tylko pliki z dozwolonych miejsc, bez baz, kluczy i tokenów.
git ls-files -z | python3 -c '
import re, sys
sys.path.insert(0, "packaging")
from zrodla import BAD, SECRET
for f in sys.stdin.buffer.read().split(b"\0"):
    if not f:
        continue
    p = f.decode()
    if BAD.intersection(p.split("/")) or p.endswith((".db", ".nzk", ".key", ".pem")):
        raise SystemExit("Niedozwolony plik w repozytorium: " + p)
    with open(p, "rb") as h:
        b = h.read()
    if b.startswith(b"SQLite format") or SECRET.search(b):
        raise SystemExit("Plik wygląda na bazę albo zawiera klucz/token: " + p)
print("Pliki repozytorium sprawdzone.")'
gh auth status -h github.com >/dev/null
git var GIT_AUTHOR_IDENT >/dev/null
git fetch -q origin main --tags
if git show-ref --verify --quiet "refs/tags/v$v" || git ls-remote --exit-code --tags origin "refs/tags/v$v" >/dev/null; then
  echo "Tag v$v już istnieje. Nic nie wysłano."; exit 1
fi
git merge-base --is-ancestor origin/main HEAD || { echo "Gałąź $galaz nie zawiera aktualnego main. Nic nie wysłano."; exit 1; }
sha=$(git rev-parse HEAD)
pr=$(gh pr list -R "$repo" --head "$galaz" --base main --state open --json number --jq '.[0].number // empty')

if [[ "$tryb" == --proba ]]; then
  git --no-pager log --oneline origin/main..HEAD
  echo "UWAGA: gałąź $galaz i pull request będą publiczne. Tagu, szkicu i wydania próba nie tworzy."
  read -r -p "Aby wysłać gałąź i otworzyć próbę wpisz PROBA-$v: " ok
  [[ "$ok" == "PROBA-$v" ]] || { echo "Przerwano. Nic nie wysłano."; exit 1; }
  git push origin "HEAD:refs/heads/$galaz"
  if [[ -z "$pr" ]]; then
    body="$work/pr.md"
    { echo "Niezapominajka $v – próba przed wydaniem."
      echo
      echo "Przepływ „Instalatory i szkic wydania” w trybie próby buduje i sprawdza wszystkie paczki Windows i Linux, bez tagu, szkicu i wydania. Zmiany: CHANGELOG.md."
      echo
      echo "<sub>Created with Perplexity</sub>"; } > "$body"
    gh pr create -R "$repo" --base main --head "$galaz" --title "Niezapominajka $v" --body-file "$body"
  fi
  echo "Wysłano. Postęp: gh pr checks $galaz -R $repo --watch"
  echo "Po zielonej próbie: bash wydaj-wersje.sh $v"
  exit 0
fi

# Wydanie: tylko po zielonej próbie tego samego commita.
[[ -n "$pr" ]] || { echo "Brak otwartego pull requestu z $galaz. Najpierw: bash wydaj-wersje.sh $v --proba"; exit 1; }
[[ "$(gh pr view "$pr" -R "$repo" --json headRefOid --jq .headRefOid)" == "$sha" ]] ||
  { echo "Pull request ma inny commit niż ta kopia. Nic nie zmieniono."; exit 1; }
gh pr view "$pr" -R "$repo" --json statusCheckRollup --jq '.statusCheckRollup[] | [.name, (.conclusion // .state // "-")] | @tsv' > "$work/proby.tsv"
cat "$work/proby.tsv"
python3 - "$work/proby.tsv" <<'PY'
import sys
wyniki = dict(line.rstrip("\n").split("\t", 1) for line in open(sys.argv[1], encoding="utf-8") if "\t" in line)
wymagane = {"linux", "windows", "pytest", "analiza"}
brak = wymagane - set(wyniki)
zle = {k: v for k, v in wyniki.items() if v not in ("SUCCESS", "SKIPPED", "NEUTRAL")}
if brak or zle:
    raise SystemExit(f"Próba nie jest zielona. Brak: {sorted(brak)}, nieudane lub w toku: {zle}")
print("Próba zielona: testy, CodeQL, budowa i próby Windows oraz Linux.")
PY
echo "UWAGA: po połączeniu kod w main i tag v$v będą publiczne. Wydanie z instalatorami pozostanie szkicem."
read -r -p "Aby połączyć z main i wysłać tag wpisz WYSLIJ-$v: " ok
[[ "$ok" == "WYSLIJ-$v" ]] || { echo "Przerwano. Nic nie zmieniono."; exit 1; }
gh pr merge "$pr" -R "$repo" --merge --match-head-commit "$sha" --subject "Niezapominajka $v: wydanie" \
  --body "Co-authored-by: Perplexity <noreply@perplexity.ai>"
git fetch -q origin main
m=$(git rev-parse origin/main)
[[ "$(git rev-parse "$m^2" 2>/dev/null)" == "$sha" ]] || { echo "main nie wskazuje na połączenie z $sha. Tagu nie wysłano."; exit 1; }
git tag -a "v$v" "$m" -m "Niezapominajka $v"
git push origin "refs/tags/v$v"
echo "Wysłano tag v$v ($m). Nie powtarzaj wysyłki."
echo "Po udanym budowaniu: bash opublikuj-wersje.sh $v --test"
bash packaging/budowanie.sh push "v$v" "$m"
