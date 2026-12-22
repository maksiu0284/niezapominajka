#!/usr/bin/env bash
# Kontrola budowania wydania na GitHubie: start | status | push <tag>
set -euo pipefail
export GH_PAGER=cat
repo=maksiu0284/niezapominajka
tryb=${1:-}
tag=${2:-}
[[ "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "Użyj: bash packaging/budowanie.sh start|status v1.1.2"; exit 1; }
api="repos/$repo/actions/workflows/wydanie.yml"
echo "Zadania: https://github.com/$repo/actions/workflows/wydanie.yml"
case "$tryb" in
  start)
    gh api "repos/$repo/git/ref/tags/$tag" --jq '.ref' | grep -Fx "refs/tags/$tag" || { echo "Nie potwierdzono tagu $tag na GitHubie."; exit 1; }
    lista=$(gh api --paginate "repos/$repo/releases?per_page=100" --jq '.[].tag_name')
    if grep -Fxq "$tag" <<< "$lista"; then echo "Wydanie lub szkic już istnieje. Nie nadpisuję."; exit 1; fi
    id=$(python3 -c 'import uuid;print(uuid.uuid4().hex[:12])')
    tytul="Niezapominajka $tag / $id"
    event=workflow_dispatch
    gh workflow run wydanie.yml -R "$repo" --ref main -f tag="$tag" -f proba="$id"
    ;;
  push)
    event=push
    tytul="Niezapominajka $tag / push"
    [[ ${3:-} =~ ^[a-f0-9]{40}$ ]] || { echo "Brak numeru commita."; exit 1; }
    ;;
  status)
    gh api "$api/runs?per_page=100" --jq '.workflow_runs[] | [.display_title, .status, (.conclusion // "-"), .html_url] | @tsv' |
      awk -v t="$tag" '$1=="Niezapominajka" && $2==t {print; n++} END{if(!n) print "Brak widocznego uruchomienia dla " t}'
    exit 0 ;;
  *) echo "Użyj: bash packaging/budowanie.sh start|status v1.1.2"; exit 1 ;;
esac
echo "Sprawdzam, czy GitHub zarejestrował zadanie „$tytul” (do 90 s)."
for ((i=0;i<19;i++)); do
  if wynik=$(gh api "$api/runs?event=$event&per_page=100" --jq '.workflow_runs[] | [.display_title,.head_sha,.status,(.conclusion // "-"),.html_url] | @tsv'); then
    while IFS=$'\t' read -r nazwa sha stan rezultat url; do
      [[ "$nazwa" == "$tytul" ]] || continue
      [[ "$tryb" != push || "$sha" == "$3" ]] || continue
      echo "GitHub zarejestrował zadanie: $stan / $rezultat"
      echo "Postęp: $url"
      if [[ "$stan" == completed && "$rezultat" != success ]]; then exit 1; fi
      exit 0
    done <<< "$wynik"
  fi
  if (( i < 18 )); then sleep 5; fi
done
echo "Nie potwierdzono startu. Sprawdź: bash packaging/budowanie.sh status $tag"
echo "Nie wysyłaj tagu ponownie. Jeśli zadania nie ma, użyj raz: bash packaging/budowanie.sh start $tag"
exit 2
