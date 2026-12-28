# Publikacja na GitHubie

Komendy są dla Ubuntu. Gałąź i pull request są publiczne od kroku 2, kod w `main` i tag – po zielonej próbie. Instalatory są niewidoczne dla innych aż do kroku 5.

## Jednorazowe przygotowanie

```bash
sudo apt install -y gh git rsync unzip python3-venv
gh auth login -h github.com -p https -w -s workflow
gh auth setup-git
```

Jeśli `gh auth status` pokazuje już konto z zakresami `repo` i `workflow`, pomiń ten krok. Git musi mieć ustawione `user.name` i `user.email`.

## 1. Test bez wysyłania

Z kopii git na gałęzi `wydanie-1.2.0` (albo z rozpakowanej paczki źródeł – wtedy tylko ten krok):

```bash
cd "$HOME/niezapominajka" && git switch wydanie-1.2.0 &&
bash wydaj-wersje.sh 1.2.0 --test
```

Skrypt tworzy osobne środowisko, uruchamia wszystkie testy na fikcyjnych bazach, pip-audit (także paczek tylko dla Windows) i Bandit. Nie używa danych firmy i niczego nie wysyła.

## 2. Próba w pull requeście, potem kod i tag

```bash
bash wydaj-wersje.sh 1.2.0 --proba
gh pr checks wydanie-1.2.0 -R maksiu0284/niezapominajka --watch
```

Skrypt powtarza testy, wysyła gałąź `wydanie-1.2.0` i otwiera pull request do `main` (po wpisaniu `PROBA-1.2.0`). Przepływ [Instalatory i szkic wydania](https://github.com/maksiu0284/niezapominajka/actions/workflows/wydanie.yml) w trybie próby buduje i sprawdza wszystkie paczki – na Windows także aktualizację z 1.1.2 z zachowaniem danych, HTTPS i odinstalowanie – ale nie tworzy tagu, szkicu ani wydania i ma tylko prawo odczytu. Równolegle idą „Testy programu” i CodeQL.

Dopiero gdy wszystko jest zielone:

```bash
bash wydaj-wersje.sh 1.2.0
```

Skrypt sprawdza, że pull request ma ten sam commit i zieloną próbę, czeka na wpisanie `WYSLIJ-1.2.0`, łączy pull request z `main` i wysyła tag `v1.2.0` na commit połączenia. Istniejącego tagu nie nadpisuje.

## 3. Budowanie

```bash
cd "$HOME/Niezapominajka-120/niezapominajka-1.2.0" &&
bash packaging/budowanie.sh status v1.2.0
```

GitHub buduje i uruchamia na próbę instalator Windows, wersję przenośną, AppImage oraz paczkę serwerową. Potem tworzy szkic wydania. Postęp: [Instalatory i szkic wydania](https://github.com/maksiu0284/niezapominajka/actions/workflows/wydanie.yml).

- Zadanie trwa: poczekaj.
- Zadania nie ma po 90 sekundach i nie ma szkicu: użyj raz `bash packaging/budowanie.sh start v1.2.0`.
- Zadanie zakończyło się błędem: nie wysyłaj tagu ponownie, sprawdź log nieudanego kroku.

## 4. Pobranie szkicu i próby

```bash
cd "$HOME/Niezapominajka-120/niezapominajka-1.2.0" &&
bash opublikuj-wersje.sh 1.2.0 --test
```

Skrypt pobiera cztery pliki, sprawdza sumy i poświadczenia pochodzenia (`gh attestation verify`). Uruchom je na testowym Windows i Linuksie, najlepiej także jako aktualizację poprzedniej wersji na kopii danych. Zachowaj folder i komendę wypisaną na końcu.

## 5. Udostępnienie

Uruchom komendę wypisaną w kroku 4 (z `--publikuj` i ścieżką sprawdzonego folderu), potem wpisz `PUBLIKUJ-1.2.0`. Skrypt porównuje zestaw ze szkicem i oznacza wydanie jako najnowsze. Od tej chwili program u innych użytkowników pokaże informację o aktualizacji. Sprawdź [listę wydań](https://github.com/maksiu0284/niezapominajka/releases).

## Ustawienia repozytorium (jednorazowo, klikane na github.com)

Tych ustawień nie zmienia żaden skrypt – włącz je sam jako właściciel repozytorium:

1. **Alerty o lukach w zależnościach**: Settings → Code security (Advanced Security) → Dependabot alerts → Enable. Tam też włącz „Dependabot security updates”. Plik `.github/dependabot.yml` pilnuje 7 dni odczekania przy aktualizacjach wersji.
2. **Prywatne zgłaszanie luk**: Settings → Code security → Private vulnerability reporting → Enable. Zgłoszenia trafią do zakładki Security → Advisories (opis w `SECURITY.md`).
3. **CodeQL**: Settings → Code security → Code scanning – wyniki pojawią się po pierwszym uruchomieniu `.github/workflows/codeql.yml` (nie włączaj „Default setup”, bo repozytorium ma własny plik).
4. **Ochrona gałęzi main**: Settings → Rules → Rulesets → New branch ruleset → nazwa „main”, Enforcement: Active, Target: Default branch → zaznacz „Restrict deletions”, „Block force pushes”, „Require status checks to pass” (wybierz „Testy”) → Create.
5. **Akcje**: Settings → Actions → General → „Allow … actions and reusable workflows” z listą: `actions/*, github/codeql-action/*, anchore/sbom-action/*` oraz „Require actions to be pinned to a full-length commit SHA”.

Gałąź robocza wydania 1.2.0 to `wydanie-1.2.0`. Wysyła ją `wydaj-wersje.sh 1.2.0 --proba` (krok 2), a połączenie z `main` i tag – `wydaj-wersje.sh 1.2.0` po zielonej próbie.
