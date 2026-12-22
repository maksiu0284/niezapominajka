#!/usr/bin/env bash
# Krok 1 publikacji: testy, wysłanie kodu i tagu na GitHub. Instrukcja: PUBLIKACJA.md
set -euo pipefail
cd "$(dirname "$0")"
src="$PWD"
repo=maksiu0284/niezapominajka
v=$(sed -n 's/^APP_VERSION = "\(.*\)"/\1/p' app/config.py)
[[ -n "$v" && ${1:-} == "$v" ]] || { echo "Użyj: bash wydaj-wersje.sh $v [--test]"; exit 1; }
[[ -z ${2:-} || ${2:-} == --test ]] || { echo "Nieznana opcja: $2. Użyj --test albo pomiń."; exit 1; }
python3 packaging/zrodla.py --sprawdz
work=$(mktemp -d "$HOME/niezapominajka-publikacja-$v-XXXXXXXX")
echo "Oddzielny katalog roboczy: $work"
python3 -m venv "$work/venv"
"$work/venv/bin/python" -m pip install -q -r requirements.txt pytest httpx
"$work/venv/bin/python" -m pytest -q -p no:cacheprovider
python3 packaging/zrodla.py --sprawdz
if [[ ${2:-} == --test ]]; then echo "Test lokalny zakończony. Na GitHub nic nie wysłano."; exit 0; fi
gh auth status -h github.com
gh repo clone "$repo" "$work/repo" -- --branch main --single-branch
cd "$work/repo"
git fetch --tags origin
if git show-ref --verify --quiet "refs/tags/v$v"; then echo "Tag v$v już istnieje. Nic nie wysłano."; exit 1; fi
git var GIT_AUTHOR_IDENT
git var GIT_COMMITTER_IDENT
# Zmieniamy wyłącznie świeży klon; poprzednie wydania zostają w historii.
git rm -qr --ignore-unmatch -- app testy packaging .github
cut -c67- "$src/PLIKI.sha256" | rsync -a --files-from=- "$src/" ./
sha256sum -c --quiet "$src/PLIKI.sha256"
git add -A
git update-index --chmod=+x packaging/linux/AppRun packaging/linux/*.sh packaging/budowanie.sh start.sh wydaj-wersje.sh opublikuj-wersje.sh
git --no-pager diff --cached --stat
echo "Szczegóły zmian w drugim terminalu: git -C '$work/repo' diff --cached"
echo "UWAGA: kod i tag będą publiczne od razu. Tylko wydanie z instalatorami pozostanie szkicem."
read -r -p "Aby wysłać main i tag wpisz WYSLIJ-$v: " ok
[[ "$ok" == "WYSLIJ-$v" ]] || { echo "Przerwano. Nic nie wysłano."; exit 1; }
git commit -q -m "Niezapominajka $v: wydanie" -m "Co-authored-by: Perplexity <noreply@perplexity.ai>"
git tag -a "v$v" -m "Niezapominajka $v"
git push --atomic origin HEAD:refs/heads/main "refs/tags/v$v"
echo "Wysłano kod i tag. Nie powtarzaj wysyłki."
echo "Po udanym budowaniu przejdź do: $src i użyj: bash opublikuj-wersje.sh $v --test"
bash "$src/packaging/budowanie.sh" push "v$v" "$(git rev-parse HEAD)"
