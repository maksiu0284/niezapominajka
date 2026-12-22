Poprawki błędów zgłoszonych po wydaniu 1.1.1, bezpieczniejsze logowanie i szybsze strony urlopów.

## Najważniejsze zmiany

- **Logowanie**: po zainstalowaniu nowej wersji wszyscy logują się ponownie. Kopie zapasowe nie zawierają już sesji.
- **Import z Excela**: istniejące osoby, pojazdy i maszyny nie są dublowane, a terminy trafiają do ich kart. Bez udanej kopii zapasowej import się nie zacznie.
- **Powiadomienia**: zestawienie dzienne wychodzi tylko raz dziennie, a „Kopiuj” zostawia ślad w dzienniku.
- **Dostęp zdalny**: sprawdzanie certyfikatu, poprawny adres https i ostrzeżenie, gdy HTTPS nie działa.
- **Dziennik zdarzeń**: polskie nazwy pól i wartości.
- **Serwer Linux**: aktualizacja zachowuje wybrany port.

Pełna lista jest w pliku [CHANGELOG.md](https://github.com/maksiu0284/niezapominajka/blob/v1.1.2/CHANGELOG.md).

## Który plik pobrać

- **Windows**: `Niezapominajka-1.1.2-instalator.exe` (zalecany) albo `Niezapominajka-1.1.2-przenosna.exe` bez instalacji.
- **Linux z pulpitem**: `Niezapominajka-1.1.2-x86_64.AppImage`.
- **Serwer Linux**: `niezapominajka-1.1.2-linux-serwer.tar.gz`.

Pliki Windows nie mają podpisu wydawcy, dlatego SmartScreen może pokazać ostrzeżenie. Sumy kontrolne są w `SHA256SUMS.txt`.

## Aktualizacja

Zainstaluj nową wersję na poprzedniej. Dane zostają. Przed zmianą bazy program sam tworzy kopię „przed-1.1.2”. Na ważnym komputerze przed aktualizacją zrób też własną kopię (Panel → Kopie zapasowe) i zapisz ją na innym nośniku. Po aktualizacji trzeba zalogować się ponownie. Powrót do starszej wersji wymaga przywrócenia tej kopii.

Serwer Linux: jeśli program działa na innym porcie niż 8000, po tej aktualizacji sprawdź adres. Nowy `install.sh` sam odczyta poprzedni port.
