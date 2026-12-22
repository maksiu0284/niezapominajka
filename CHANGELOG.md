# Zmiany

## 1.1.2 – 2026-12-22

Poprawki błędów, bezpieczeństwa i szybkości. Dane z 1.0.x i 1.1.x zostają. Przed zmianą bazy program sam tworzy kopię z dopiskiem „przed-1.1.2” (Panel → Kopie zapasowe). Po aktualizacji wszyscy logują się ponownie.

### Logowanie i bezpieczeństwo

- Po zainstalowaniu innej wersji program wymaga ponownego zalogowania. Zwykły restart nie wylogowuje.
- Kopie zapasowe nie zawierają sesji zalogowanych osób. Przerwana kopia nie zostawia niepełnego pliku ZIP.
- Usunięcie konta od razu kończy jego sesje.
- Starsza wersja programu nie otworzy bazy z nowszej wersji i niczego w niej nie zmieni. Działa to od 1.1.2.

### Import z Excela

- Osoby, pojazdy i maszyny, które już są w programie, są pomijane, a terminy z pliku trafiają do istniejących kart. Powtórny import nie dubluje terminów.
- Inną osobę o tym samym imieniu i nazwisku można zaznaczyć w podglądzie jako nową.
- Gdy kopia przed importem się nie uda, import zostaje przerwany.
- Program odrzuca nieprawidłowe liczby i pętle przełożonych.

### Powiadomienia i dostęp zdalny

- Zestawienie dzienne nie wychodzi drugi raz tego samego dnia po „Wyślij teraz” ani po restarcie.
- „Kopiuj” zapisuje się w dzienniku zdarzeń.
- Adres programu w wiadomościach i na ekranach pokazuje https, gdy działa certyfikat.
- Pliki certyfikatu są sprawdzane przy zapisie. Gdy HTTPS nie działa, właściciel widzi ostrzeżenie.
- Wyłączenie Tailscale w panelu nie usuwa innych usług udostępnionych na tym komputerze.

### Karty, terminy i urlopy

- Przełożeni nie mogą tworzyć pętli.
- Pytanie przed usunięciem karty podaje liczbę wszystkich terminów i wpisów historii.
- Kreator zapisuje próg „pilne” równy 0, zamiast zmieniać go na 7.
- Przycisk CSV w Urlopach. Legenda pokazuje zwolnienie lekarskie tylko osobom, które mogą je widzieć.
- Dziennik zdarzeń używa polskich nazw pól i wartości, także w eksporcie.
- Strony urlopów, terminów i historii otwierają się szybciej przy wielu pracownikach.

### Instalacja

- Windows: program uruchamia się także wtedy, gdy konsola nie obsługuje polskich znaków.
- Serwer Linux: aktualizacja zachowuje port, a odinstalowanie usuwa regułę zapory dodaną przez instalator.
- Uzupełniona instrukcja: przywracanie kopii na serwerze, włączanie sprawdzania aktualizacji, Kalendarz Google.

## 1.1.1 – 2026-12-22

Wygodniejsza praca przy wielu pracownikach i terminach oraz własne listy w historii serwisowej. Dane z 1.0.x i 1.1.0 zostają. Przed zmianą bazy program sam tworzy kopię z dopiskiem „przed-1.1.1” (Panel → Kopie zapasowe).

Wersja 1.1.0 nie była publikowana. Publiczne wydanie 1.1.1 zawiera więc wszystkie zmiany od 1.0.2, także te opisane niżej pod 1.1.0.

### Urlopy

- Kalendarz, „Stan urlopów” i „Limity urlopów” przewijają się na komputerze wewnątrz strony. Nagłówek z dniami i kolumna z nazwiskiem zostają widoczne.
- Szukanie pracownika (także bez polskich znaków) i filtr „Tylko nieobecni w tym miesiącu”. Filtr zostaje przy zmianie miesiąca.

### Karty pracowników, pojazdów i maszyn

- Długie listy terminów, historii, plików, sprzętu i uprawnień przewijają się wewnątrz swojej części. Obok tytułu jest liczba pozycji. Na telefonie widać 5 pierwszych i przycisk „Pokaż wszystkie”.
- Długie nazwy na kafelkach pojazdów i maszyn zawijają się zamiast wychodzić poza ramkę. Numer rejestracyjny nie jest powtarzany.

### Historia serwisowa

- Właściciel dodaje i usuwa rodzaje wpisów osobno dla pojazdów i maszyn (Panel → Rodzaje spraw). Przegląd, Serwis, UDT i Inne są stałe.
- „Opony” nie są już proponowane przy maszynach. Wcześniejsze wpisy zachowują swój rodzaj.
- Własne pola we wpisach historii (Panel → Własne pola), widoczne także na wydruku i w Excelu.

### Dla twórcy

- Nowe wydanie na GitHubie powstaje jako szkic, po testach na Windows i Linux. Udostępnia je dopiero autor (PUBLIKACJA.md).
- Automatyczne testy programu w folderze `testy/`.

## 1.1.0 – 2026-12-22 (wersja wewnętrzna, niepublikowana)

Urlopy, rozbudowana karta pracownika i historia serwisowa. Dane z 1.0.x zostają. Przed zmianą bazy program sam tworzy kopię zapasową z dopiskiem „przed-1.1.0” (Panel → Kopie zapasowe).

### Urlopy i nieobecności

- Limit urlopu na rok dla każdego pracownika i osobny limit na żądanie (domyślnie 4 dni). Dni na żądanie zmniejszają też pulę ogólną.
- Zaznaczanie całych dni w kalendarzu. Liczą się tylko dni wybrane przez właściciela lub osobę z prawem edycji pracowników. Święta ustawowe i weekendy są pokazane informacyjnie.
- Planowanie z wyprzedzeniem: zaplanowane dni od razu zmniejszają liczbę pozostałych. Opcjonalne przypomnienie działa jak każdy inny termin.
- Niewykorzystane dni przechodzą na kolejny rok jako zaległe. Ustawienie „Najpierw odliczaj urlop zaległy” (domyślnie włączone).
- Liczniki w karcie pracownika i wspólny kalendarz firmy. Konto powiązane z pracownikiem widzi tylko jego urlopy.
- Urlop bezpłatny, okolicznościowy, opieka, inne nieobecności i zwolnienia lekarskie nie zmniejszają limitu. Zwolnienia (tylko daty) widzą osoby z prawem edycji i sam pracownik.
- Eksport do Excela, CSV i kalendarza .ics; urlopy są też w subskrypcji kalendarza.

### Karta pracownika

- Podsumowanie: po terminie, najbliższe 30 dni, pozostały urlop.
- Dział, przełożony, kontakt w nagłym wypadku, notatki poufne (tylko dla osób z prawem edycji).
- Wydany sprzęt z datą wydania i zwrotu, uprawnienia z datą ważności i przypomnieniem.
- Kategorie plików: umowy, badania, certyfikaty, inne.

### Pojazdy i maszyny

- W pojeździe wymagany jest tylko numer rejestracyjny.
- Historia serwisowa: wpis powstaje przy oznaczaniu terminu jako wykonany albo ręcznie. Data, rodzaj, licznik, opis, wykonawca, koszt, faktura, wynik i pliki.
- Podsumowanie, filtry, wydruk i Excel (także bez kosztów). Koszty wpisów widzą tylko osoby z prawem edycji.
- Ostrzeżenie, gdy stan licznika jest niższy niż w starszym wpisie.
- Terminy wykonane w poprzednich wersjach trafiają do historii automatycznie (bez ubezpieczeń, leasingu i opłat).

### Pozostałe

- Historia zmian w karcie pracownika, pojazdu i maszyny (dla osób z prawem edycji).

## 1.0.2 – 2026-11-03

Wydanie z poprawkami bezpieczeństwa. Dane z 1.0.0 i 1.0.1 zostają – baza aktualizuje się sama przy pierwszym uruchomieniu. Po aktualizacji wszyscy muszą zalogować się jeszcze raz.

### Załączniki

- Typ pliku jest ustalany po zawartości (sygnatura), a nie po rozszerzeniu i typie podanym przez przeglądarkę. Plik, którego treść nie pasuje do rozszerzenia, jest odrzucany (np. strona HTML ze skryptem zapisana jako `zdjecie.png`).
- Zablokowane rodzaje plików: HTML, SVG, XML, skrypty i programy.
- W przeglądarce otwierają się tylko zdjęcia i PDF, reszta jest pobierana. Pobierane pliki mają nagłówki `X-Content-Type-Options: nosniff` i `Content-Security-Policy: sandbox`.
- Załączniki dodane we wcześniejszych wersjach są sprawdzane przy starcie; podejrzane są od tej pory tylko pobierane, nigdy wyświetlane.

### Logowanie i sesje

- Sesje przechowywane na serwerze: wylogowanie, zmiana hasła i reset 2FA unieważniają sesję od razu. „Wyloguj wszędzie” w profilu, wylogowanie dowolnego konta przez właściciela w panelu.
- Zamiast blokady konta: rosnące opóźnienie dla adresu, z którego przychodzą błędne hasła (od 6. próby 1, 2, 4… s, najwyżej 15 min). Nikt nie zablokuje cudzego konta.
- Ten sam komunikat i czas odpowiedzi dla nieistniejącego loginu i złego hasła.
- Ciasteczko z flagą Secure przy połączeniu HTTPS (także przez Tailscale, Cloudflare i własny proxy).
- Kod odzyskiwania znika z sesji po wyświetleniu; plik z kodem można pobrać raz, w ciągu 10 minut.
- Kod odzyskiwania nie włącza wyłączonego konta. Wyłączenie konta lub odebranie roli właściciela unieważnia jego kod.
- Login, e-mail, hasło i 2FA głównego właściciela może zmienić tylko on sam.
- Parametr powrotu (`back`) przyjmuje tylko adresy wewnątrz programu.
- Ostrzeżenie o niezaszyfrowanym połączeniu HTTP na stronie logowania (można je ukryć na danym urządzeniu) i w panelu właściciela.

### Pozostałe

- Nagłówki bezpieczeństwa: Content-Security-Policy, X-Frame-Options, Referrer-Policy, nosniff. Skrypty wbudowane w strony przeniesione do plików.
- Strony po zalogowaniu nie są zapisywane w pamięci podręcznej przeglądarki (`Cache-Control: no-store`).
- Eksport do Excela i CSV: tekst zaczynający się od `=`, `+`, `-`, `@` nie jest traktowany jak formuła (także w dzienniku zdarzeń).
- Okno powiadomienia: pełna lista kontaktów tylko dla osób z prawem podglądu pracowników; pozostali widzą osobę odpowiedzialną.
- Ostrzeżenie przy adresie bramki SMS Android zaczynającym się od `http://`.
- Instalator Windows: folder danych dostępny tylko dla Administratorów, SYSTEM i konta instalującego (dawniej modyfikować mogli wszyscy użytkownicy komputera). Dotyczy też istniejącego folderu.
- Wersja przenośna: ostrzeżenie w Pomocy i w panelu o ochronie folderu `dane`.
- Folder danych na Linuksie bez dostępu dla innych użytkowników.
- Przypięte wersje bibliotek. Usunięta zależność itsdangerous i plik `klucz_sesji.txt`.
- Poprawka: ikona lupy nie nachodzi na tekst w polu wyszukiwania.

## 1.0.1 – 2026-11-02

- Poprawka: pasek boczny przewija się, gdy menu nie mieści się w oknie (niskie okno na komputerze, menu na telefonie). Pozycje „Mój profil” i „Wyloguj” są zawsze osiągalne.

## 1.0.0 – 2026-11-02

Pierwsze wydanie pod nazwą Niezapominajka. Program zastępuje „Terminy firmowe” (pas.py, Streamlit) i nie przenosi danych z tamtej wersji.

### Terminy

- Cztery moduły: pracownicy, pojazdy, maszyny i sprawy firmy, wspólnie w jednej liście terminów.
- Rodzaje spraw z domyślnym cyklem.
- Terminy cykliczne: oznaczenie „wykonane” planuje kolejny termin.
- Osoba odpowiedzialna przy każdym terminie.
- Załączniki: pliki biurowe i zdjęcia.
- Własne pola, wyszukiwanie i filtry, eksport do Excela i CSV, druk.
- Import z Excela z podglądem i automatyczną kopią przed zapisem.
- Kalendarz ICS: subskrypcja z prywatnym adresem w profilu oraz eksport do pliku.

### Konta i bezpieczeństwo

- Kreator pierwszego uruchomienia: silne hasło i kod odzyskiwania, bez domyślnego konta.
- Wielu właścicieli. Użytkownicy z uprawnieniami per moduł: podgląd, dodawanie, edycja, usuwanie i powiadamianie.
- Dziennik zdarzeń z wartościami przed i po zmianie.
- Logowanie dwuetapowe (TOTP) jako opcja w panelu: obowiązkowe dla właścicieli, dobrowolne dla użytkowników.
- Blokada konta po 5 błędnych logowaniach. Hasła tymczasowe z wymuszeniem zmiany.

### Powiadomienia

- Ręczne SMS (link `sms:`) i e-mail (`mailto:`) z szablonów. Przycisk „Kopiuj” kopiuje treść.
- Automatyczne powiadomienia raz dziennie:
  - e-mail przez SMTP lub Gmail z hasłem aplikacji;
  - SMS przez SMSAPI;
  - SMS przez telefon z Androidem (SMS Gateway for Android, tryb lokalny lub chmurowy).
- Codzienne zestawienie dla użytkowników. Dziennik wysyłki chroni przed wysłaniem tej samej wiadomości dwa razy.

### Dostęp zdalny

Tryb wybierany w panelu: wyłączony, Tailscale, Cloudflare Tunnel albo własny serwer pośredniczący. Opcjonalnie własny certyfikat HTTPS.

### Wygląd

- Nowa ikona: mózg i kwiat niezapominajki.
- Niebieska kolorystyka i tryb ciemny.
- Interfejs dopasowany do telefonu (PWA).

### Program

- Karty „Pomoc” i „O programie”: licencja AGPL-3.0, twórca, użyte komponenty, wsparcie przez GitHub Sponsors.
- Sprawdzanie aktualizacji na GitHubie (można wyłączyć).
- Kopie zapasowe: automatyczne co dobę (14 najnowszych) i ręczne.

### Wydania

- Windows: instalator (skrót, autostart, reguła zapory) i wersja przenośna z ikoną w zasobniku.
- Linux: AppImage oraz paczka serwerowa z usługą systemd.
