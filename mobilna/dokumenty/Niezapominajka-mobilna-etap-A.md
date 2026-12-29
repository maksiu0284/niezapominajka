# Niezapominajka na telefon – etap A: wybór drogi

Stan: 29 grudnia 2026. Warunek startu spełniony: wydanie [Niezapominajka 1.2.0](https://github.com/maksiu0284/niezapominajka/releases/tag/v1.2.0) jest opublikowane na GitHubie (28.12.2026, oznaczone „Latest”).

## Decyzja

**Wybrano drogę 2: osobna aplikacja na oba systemy (Flutter 3.50.4, Dart 3.14.4) z tą samą strukturą danych.**
Droga 1 (wspólny kod Pythona przez Briefcase/Chaquopy) nie spełnia rozdziału 2 zadania, więc zasada „przy podobnym wyniku wybierz wspólny kod” nie miała zastosowania.

Reguły terminów zostały napisane drugi raz, ale nie są porównywane ręcznie: skrypt `narzedzia/wektory_z_komputera.py` liczy przypadki kodem wersji na komputer, a testy telefonu porównują z nimi swoje wyniki. GitHub robi to przy każdej zmianie, na kodzie z tej samej gałęzi repozytorium.

## Dowody – droga 1 (wspólny Python)

Sprawdzone 28–29.12.2026 na PyPI, w repozytoriach pakietów Chaquopy i BeeWare oraz w bazie luk OSV.

| Sprawdzenie | Wynik | Skutek |
|---|---|---|
| `pydantic-core` 2.50.5 (wymagany przez FastAPI) – pliki na Androida/iOS na PyPI | brak | Brak też w repozytorium Chaquopy i BeeWare. FastAPI nie uruchomi się na telefonie bez samodzielnej kompilacji Rusta dla każdej architektury. |
| `cryptography` 51.0.1 – pliki na Androida/iOS na PyPI | brak | Chaquopy ma najnowszą wersję **42.0.8** (Python do 3.13). OSV: 11 znanych luk, m.in. GHSA-79v4-65xg-pq4g, GHSA-h4gh-qq45-vh27. |
| `cryptography` dla iOS (BeeWare) | 47.0.0 | OSV: 7 znanych luk (m.in. GHSA-537c-gmf6-5ccf). |
| `bcrypt` 5.1.0 – Android | tylko 3.2.2 w Chaquopy | Stara wersja, niezgodna z zasadą „najnowsze stabilne”. |
| Chaquopy 17.2 | Python 3.10–3.15, Android API 24+ | Sam Python działa, problemem są biblioteki z kodem natywnym. |
| Briefcase 0.4.8 – szablon Androida | `android:allowBackup="true"`, uprawnienia z listy w konfiguracji | Do poprawienia, ale wykonalne. |
| Strony bez portu (wymaganie 2.1) | Android `WebViewClient.shouldInterceptRequest` nie przekazuje treści żądań POST | Formularze i załączniki wymagałyby własnego mostu JavaScript ↔ Python – w praktyce przepisanie warstwy stron. |
| Powiadomienia po restarcie, Keystore, biometria | wymagają kodu Kotlin/Swift | Te same prace co w drodze 2. |

Wniosek: droga 1 łamie wymaganie „łaty na luki od razu” (stare `cryptography` z znanymi lukami) oraz wymaga przepisania obsługi stron i formularzy. Nie spełnia rozdziału 2.

## Dowody – droga 2 (Flutter), mała próba

Próba: moduł Pracownicy, zaszyfrowana baza, załącznik, powiadomienie, kopia. Wszystko sprawdzone testami (wyniki w raporcie testów).

| Wymaganie (rozdział 2) | Jak spełnione | Dowód |
|---|---|---|
| 1. Żadnego otwartego portu | Brak serwera; ekrany są natywne (Flutter). | Emulator: 0 gniazd sieciowych o UID aplikacji w `/proc/net/tcp*`, `udp*`. |
| 2. Brak `INTERNET` w APK, bez reklam i statystyk | Uprawnienie usunięte w manifeście (`tools:node="remove"`), żadna biblioteka nie łączy się z siecią. | `aapt2 dump permissions`: tylko POST_NOTIFICATIONS, RECEIVE_BOOT_COMPLETED, USE_BIOMETRIC, USE_FINGERPRINT, VIBRATE. |
| 3. Baza i załączniki zaszyfrowane, klucz w Keystore/Keychain | SQLite3 Multiple Ciphers 2.7.1 (SQLite 3.54.1), ChaCha20-Poly1305; załączniki w bazie; losowy klucz 256 bitów zaszyfrowany kluczem AES z Android Keystore (StrongBox, gdy jest) / iOS Keychain „tylko to urządzenie”. | Test: żaden plik nie zawiera jawnych danych ani nagłówka „SQLite format 3”; zły klucz nie otwiera bazy. |
| 4. PIN/hasło, biometria, opóźnienia, blokada | PIN ≥ 6 cyfr lub hasło ≥ 8 znaków (scrypt); od 5. błędu opóźnienie 30 s, podwajane do 15 min, zapisane w bazie; biometria przez klucz Keystore/Keychain unieważniany po zmianie odcisków/twarzy; blokada po wyjściu i po bezczynności. | Testy jednostkowe i na emulatorze. |
| 5. Zasłonięty podgląd, blokada zrzutów | Android `FLAG_SECURE` + `setRecentsScreenshotEnabled(false)`; iOS zasłona przy przejściu w tło. | Kod; sprawdzenie na telefonie w instrukcji testu. |
| 6. Powiadomienie bez szczegółów | Treść zawsze ogólna („2 sprawy wymagają uwagi”). | Test planu powiadomień. |
| 7. Bez kopii Google i iCloud | `allowBackup=false`, reguły `dataExtractionRules` wykluczają wszystko; iOS `isExcludedFromBackup`, Keychain „ThisDeviceOnly”. | `aapt2 dump xmltree`, `dumpsys package` (brak ALLOW_BACKUP). |
| 8. Kopia na polecenie, hasło, sprawdzenie | Format `.nzk` jak na komputerze (scrypt + AES-256-GCM w porcjach); pełne sprawdzenie przed przywróceniem; przypomnienie o kopii. | Python 1.2.0 odszyfrowuje kopię z telefonu i odwrotnie; testy podmiany i obcięcia. |
| 9. Zapomniany PIN = wyczyszczenie | Brak kodu odzyskiwania i ukrytego wejścia. | Kod, test wyczyszczenia. |
| 10. Sprawdzanie plików, sprzątanie | Te same reguły co `app/files.py`; pliki tymczasowe usuwane przy starcie i blokadzie. | Wektory z wersji na komputer. |

## Zgodność formatu kopii z `.nzk`

Kontener jest wspólny i niczego nie osłabia: ten sam nagłówek `NZKOPIA\x01`, scrypt (N=32768, r=8, p=1), AES-256-GCM w porcjach 1 MiB z wykrywaniem obcięcia i zamiany porcji. Wewnątrz jest manifest „Niezapominajka na telefon” i baza telefonu zaszyfrowana dodatkowo losowym kluczem zapisanym w zaszyfrowanym manifeście (jawna baza nie trafia na dysk nawet na chwilę).

Wersja na komputer odrzuca kopię z telefonu (brak `niezapominajka.db` w środku), a telefon odrzuca kopię z serwera – zgodnie z zadaniem.
