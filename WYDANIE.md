Uprawnienia do każdego rodzaju terminu, zgłaszanie usterek pojazdów i maszyn, szyfrowanie haseł i kopii zapasowych, mocniejsze logowanie oraz HTTPS w sieci lokalnej.

## Najważniejsze zmiany

- **Uprawnienia**: dostęp Brak / Podgląd / Edycja do każdego rodzaju terminu, osobno koszty serwisów, notatki poufne, urlopy, zwolnienia, limity i eksport. Osoba odpowiedzialna nie dostaje już przez to dostępu.
- **Rodzaje spraw**: osoba odpowiedzialna za rodzaj trafia do nowych terminów i importu.
- **Usterki**: kierowca lub operator zgłasza usterkę ze zdjęciem z telefonu; osoba od serwisu ją przyjmuje i dopisuje do historii serwisowej.
- **Szyfrowanie**: hasła powiadomień, klucze 2FA i adresy kalendarza są w bazie zaszyfrowane kluczem trzymanym poza folderem danych.
- **Kopie**: zaszyfrowane hasłem, sprawdzane po utworzeniu, przywracane z panelu; druga kopia w innym folderze.
- **HTTPS w sieci lokalnej**: jeden przycisk w Panel → HTTPS (albo `sudo niezapominajka-https wlacz` na serwerze bez ekranu) tworzy lokalny urząd certyfikacji ograniczony do adresów prywatnych i nazw lokalnych. Telefony instalują certyfikat ze strony `/https`, potem właściciel może wymagać HTTPS. Aktualizacja sama nie włącza HTTPS.
- **Logowanie**: kod instalacyjny w kreatorze, dostęp zdalny tylko z 2FA, alerty o nowych urządzeniach i błędnych hasłach, lista urządzeń, krótszy czas bezczynności właściciela.

- **Poprawka kodu QR logowania dwuetapowego**: w 1.1.2 kod mógł być ucięty i nie dawał się zeskanować. Kto nie mógł włączyć 2FA w 1.1.2, zrobi to teraz.

Pełna lista jest w pliku [CHANGELOG.md](https://github.com/maksiu0284/niezapominajka/blob/v1.2.0/CHANGELOG.md).

## Który plik pobrać

- **Windows**: `Niezapominajka-1.2.0-instalator.exe` (zalecany) albo `Niezapominajka-1.2.0-przenosna.exe` bez instalacji.
- **Linux z pulpitem**: `Niezapominajka-1.2.0-x86_64.AppImage`.
- **Serwer Linux**: `niezapominajka-1.2.0-linux-serwer.tar.gz`.

Pliki Windows nie mają podpisu wydawcy, dlatego SmartScreen może pokazać ostrzeżenie. Sumy kontrolne są w `SHA256SUMS.txt`, a poświadczenia pochodzenia paczek – w zakładce Attestations repozytorium.

## Aktualizacja

Zainstaluj nową wersję na poprzedniej. Dane zostają. Przed zmianą bazy program sam tworzy kopię „przed-1.2.0”. Po aktualizacji:

1. Ustaw hasło kopii (Panel → Kopie zapasowe) i zapisz je w bezpiecznym miejscu.
2. Kopię „przed-1.2.0” i starsze zaszyfruj albo usuń – zawierają jawne hasło poczty i tokeny SMS.
3. Kto miał własny certyfikat HTTPS z 1.1.x: adres to teraz `https://…:8443` (osobny port), „Wymagaj HTTPS” jest włączone. Tailscale z własnym certyfikatem – naciśnij ponownie „Udostępnij przez Tailscale”.
4. Sprawdź uprawnienia kont (Panel → Użytkownicy) i osoby odpowiedzialne bez dostępu (Panel → Rodzaje spraw).

Obok folderu danych pojawia się folder z kluczem szyfrującym (`…-klucz`). Kopiując program na inny komputer, kopiuj oba albo przywróć kopię zaszyfrowaną hasłem. Powrót do starszej wersji wymaga przywrócenia kopii „przed-1.2.0”.

## Wersje składników

Każde wydanie powstaje na najnowszych stabilnych wersjach Pythona, bibliotek, składników paczek i narzędzi budowania – ale tylko takich, które są opublikowane co najmniej 7 dni wcześniej (wyjątek: łata na znaną lukę). Wersje są przypięte z sumami kontrolnymi w `requirements.txt` i `wymagania/`, a przed wydaniem sprawdzane narzędziem pip-audit. 1.2.0: Python 3.15.3, FastAPI 0.168.3, Starlette 1.11.2, Uvicorn 0.58.0, cryptography 51.0.1, bcrypt 5.1.0, Inno Setup 7.1.1.

Znana luka bez poprawki (wyjątek zatwierdzony przez właściciela 28.12.2026): Pillow 13.0.0, [GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) – tylko w paczkach Windows, gdzie Pillow otwiera wyłącznie ikonę programu w zasobniku; program nie używa `ImageMath`. Wyjątek zniknie po wydaniu poprawionej Pillow.
