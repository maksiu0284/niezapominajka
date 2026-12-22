# Publikacja na GitHubie

Komendy są dla Ubuntu. Kod i tag stają się publiczne po kroku 2. Instalatory są niewidoczne dla innych aż do kroku 5.

## Jednorazowe przygotowanie

```bash
sudo apt install -y gh git rsync unzip python3-venv
gh auth login -h github.com -p https -w -s workflow
gh auth setup-git
```

Jeśli `gh auth status` pokazuje już konto z zakresami `repo` i `workflow`, pomiń ten krok. Git musi mieć ustawione `user.name` i `user.email`.

## 1. Rozpakowanie i test bez wysyłania

```bash
mkdir -p "$HOME/Niezapominajka-112" &&
unzip -q "$(ls -t "$HOME"/Pobrane/*1.1.2*zrodla*.zip | head -1)" -d "$HOME/Niezapominajka-112" &&
cd "$HOME/Niezapominajka-112/niezapominajka-1.1.2" &&
bash wydaj-wersje.sh 1.1.2 --test
```

Skrypt sprawdza pliki z sumami, tworzy osobne środowisko i uruchamia testy na fikcyjnych bazach. Nie używa danych firmy.

## 2. Wysłanie kodu i tagu

```bash
cd "$HOME/Niezapominajka-112/niezapominajka-1.1.2" &&
bash wydaj-wersje.sh 1.1.2
```

Skrypt powtarza testy, pobiera świeżą kopię repozytorium, pokazuje zmiany i czeka na wpisanie `WYSLIJ-1.1.2`. Istniejącego tagu nie nadpisuje.

## 3. Budowanie

```bash
cd "$HOME/Niezapominajka-112/niezapominajka-1.1.2" &&
bash packaging/budowanie.sh status v1.1.2
```

GitHub buduje i uruchamia na próbę instalator Windows, wersję przenośną, AppImage oraz paczkę serwerową. Potem tworzy szkic wydania. Postęp: [Instalatory i szkic wydania](https://github.com/maksiu0284/niezapominajka/actions/workflows/wydanie.yml).

- Zadanie trwa: poczekaj.
- Zadania nie ma po 90 sekundach i nie ma szkicu: użyj raz `bash packaging/budowanie.sh start v1.1.2`.
- Zadanie zakończyło się błędem: nie wysyłaj tagu ponownie, sprawdź log nieudanego kroku.

## 4. Pobranie szkicu i próby

```bash
cd "$HOME/Niezapominajka-112/niezapominajka-1.1.2" &&
bash opublikuj-wersje.sh 1.1.2 --test
```

Skrypt pobiera cztery pliki i sprawdza sumy. Uruchom je na testowym Windows i Linuksie, najlepiej także jako aktualizację poprzedniej wersji na kopii danych. Zachowaj folder i komendę wypisaną na końcu.

## 5. Udostępnienie

Uruchom komendę wypisaną w kroku 4 (z `--publikuj` i ścieżką sprawdzonego folderu), potem wpisz `PUBLIKUJ-1.1.2`. Skrypt porównuje zestaw ze szkicem i oznacza wydanie jako najnowsze. Od tej chwili program u innych użytkowników pokaże informację o aktualizacji. Sprawdź [listę wydań](https://github.com/maksiu0284/niezapominajka/releases).
