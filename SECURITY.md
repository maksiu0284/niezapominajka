# Bezpieczeństwo Niezapominajki

## Zgłaszanie luk

Luki zgłaszaj prywatnie: zakładka **Security → Report a vulnerability** w repozytorium
[maksiu0284/niezapominajka](https://github.com/maksiu0284/niezapominajka/security/advisories/new)
albo e-mailem do autora: maksymilianstaszewski@gmail.com.

Nie publikuj opisu luki w zgłoszeniach (Issues) ani w pull requestach, dopóki poprawka nie jest wydana.
Odpowiedź dostaniesz zwykle w ciągu 7 dni.

## Wspierane wersje

Poprawki bezpieczeństwa trafiają do najnowszego wydania. Aktualizuj program do najnowszej wersji
(Panel → Ustawienia → Sprawdzanie aktualizacji).

## Jak powstają wydania

- Biblioteki są przypięte do wersji i sum kontrolnych (`requirements.txt`, `wymagania/*.txt`).
- Nowe wersje bibliotek, Pythona i narzędzi czekają co najmniej 7 dni od publikacji. Wyjątek: wydanie usuwające znaną lukę.
- Przed wydaniem i co tydzień działa `pip-audit`, Bandit i CodeQL. Znana luka zatrzymuje wydanie.
- Akcje GitHub są przypięte do pełnych numerów SHA. Paczki dostają poświadczenie pochodzenia i spis składników (SBOM).

## Zalecenia dla użytkowników

- Zaszyfruj dysk komputera z programem: BitLocker na Windows, LUKS na Linuksie.
  Szyfrowanie w programie nie pomoże, gdy ktoś przejmie cały komputer razem z kluczem.
- Ustaw hasło kopii zapasowych i trzymaj drugą kopię na innym nośniku.
- Przy dostępie spoza firmy włącz logowanie dwuetapowe dla wszystkich właścicieli.
