# Niezapominajka na telefon 0.9.0 (próba) – raport testów i bezpieczeństwa

Stan: 29.12.2026. Kod: gałąź robocza `mobilna` w repozytorium [maksiu0284/niezapominajka](https://github.com/maksiu0284/niezapominajka/tree/mobilna) (bez tagu, bez wydania). Testy uruchamia przepływ „Mobilna – testy” przy każdej zmianie. Wynik końcowego przebiegu: patrz sekcja „Wynik ostatniego przebiegu”.

## Wersje

| Składnik | Wersja | Uwagi |
|---|---|---|
| Flutter / Dart | 3.50.4 / 3.14.4 | stabilne z 21.12.2026 (≥ 7 dni) |
| SQLite3 Multiple Ciphers / SQLite | 2.7.1 / 3.54.1 | szyfr ChaCha20-Poly1305, przez pakiet `sqlite3` 3.9.3 |
| flutter_local_notifications | 23.2.0 | |
| file_picker / url_launcher / path_provider | 13.6.3 / 6.3.3 / 2.1.7 | |
| pointycastle / crypto / archive | 4.0.0 / 3.0.8 / 4.7.1 | scrypt, AES-GCM, ZIP |
| Android Gradle Plugin / Gradle / Kotlin | 9.3.1 / 9.5.0 / 2.4.20 | |
| androidx.biometric | 1.4.0 | |
| compileSdk / targetSdk / minSdk | 37 / 36 / 26 | |
| JDK do budowy | 21 (Temurin) | |

Czego nie podniesiono i dlaczego:
- `sqlite3` 3.9.4 (23.12.2026) i `archive` 4.8.3 (26.12.2026) – młodsze niż 7 dni; zostają 3.9.3 i 4.7.1.
- `targetSdk` 36 zamiast 37 – Flutter 3.50.4 domyślnie celuje w 36; 37 (Android 17) bez wsparcia Fluttera grozi zmianami zachowania, których Flutter jeszcze nie obsługuje. `compileSdk` 37 jest wymagany przez biometric 1.4.0.
- JDK 21 zamiast 25 – APK budowany lokalnie i na GitHubie na JDK 21 (LTS), na którym przechodzi cała budowa i testy; JDK 25 nie był sprawdzony do końca (w środowisku budowy zabrakło miejsca na dysku). Do sprawdzenia przy wydaniu 1.0.
- `material_color_utilities`, `vector_math`, `cross_file` – wersje narzuca Flutter SDK / file_picker.

Znane luki: baza [OSV](https://osv.dev) – 0 wpisów dla wszystkich 95 bibliotek Darta z `pubspec.lock` oraz dla androidx.biometric 1.4.0, core-ktx 1.19.0, desugar_jdk_libs 2.1.5, kotlin-stdlib 2.4.20.

## Testy automatyczne

| Zestaw | Gdzie | Zakres | Wynik |
|---|---|---|---|
| Zgodność z wersją na komputer (`zgodnosc_test`) | GitHub + lokalnie | przypadki liczone **kodem 1.2.0 z tej samej gałęzi repozytorium**: 11 017 okresów cykli, 600 statusów, 61 „ile zostało”, święta 2000–2100, 480 scenariuszy urlopów, 50 opisów dni, 39 podpowiedzi historii, 18 kontroli plików, telefony | zgodne w 100% |
| Kopia `.nzk` (`kopia_test`) | GitHub + lokalnie | zapis/odczyt, wykrycie zmiany i obcięcia; **Python 1.2.0 odczytuje kontener z telefonu i odwrotnie** | zaliczone |
| Baza i logika (`dane_test`, 10) | GitHub + lokalnie | szyfrowanie pliku, zły klucz, walidacja, cykle, urlopy, załączniki, kopia, plan powiadomień, eksport (formuły), nowsza baza | zaliczone |
| Przywracanie (`przywracanie_test`, 5) | GitHub + lokalnie | przerwany zapis kopii (obcięcia), podmienione bajty w 4 miejscach, złe hasło, **brak miejsca przy zapisie nowej bazy**, **przerwanie w trakcie** (wyłączony telefon), przerwanie tuż po podmianie, limit 3 kopii lokalnych | zaliczone |
| Wygląd (`wyglad_test`) | GitHub + lokalnie | 19 ekranów × 3 rozmiary (mały telefon, duży, tablet w poziomie) × czcionka 100%/200% × jasny/ciemny; każde przepełnienie = błąd | zaliczone |
| Pełna ścieżka (`integration_test`) | emulator Android 8.0 (API 26), emulator Android 16 (API 36), symulator iPhone 16e | kreator przez ekran, dane, załącznik, **żaden plik bez szyfrowania** (skan plików aplikacji, w tym `shared_prefs`, `no_backup`, Preferences iOS), klucz w Keystore/Keychain, powiadomienia, kopia (złe hasło, zmiana bajtu, śmieci), przywrócenie, brak plików tymczasowych, blokada po wyjściu, błędny PIN z opóźnieniem (także dobry PIN w czasie opóźnienia odrzucony), wyczyszczenie | patrz wynik |
| Kontrola APK | GitHub | `aapt2`: uprawnienia, `allowBackup=false`, `dataExtractionRules`, nie do debugowania | zaliczone |
| Emulator – APK wydania próbnego | API 26 i 36 | `dumpsys package` (brak INTERNET, brak ALLOW_BACKUP), **gniazda sieciowe aplikacji w `/proc/net/tcp,tcp6,udp,udp6`: 0**, liczniki ruchu, logi systemu bez danych z testu | zaliczone |
| iPhone – sieć | symulator | symbole NSURLSession/CFNetwork/nw_connection w kodzie aplikacji: 0 | zaliczone |

Błędy znalezione i poprawione podczas testów:
1. Formularze budowały pola leniwie – na małym ekranie przycisk „Zacznij” nie istniał, dopóki nie przewinięto. Teraz formularze budują wszystkie pola od razu.
2. Przywracanie usuwało starą bazę przed wstawieniem nowej – wyłączenie telefonu w tej chwili zostawiłoby aplikację bez danych. Teraz nowa baza powstaje obok i podmiana jest jednym atomowym przemianowaniem; pozostałości po przerwaniu są sprzątane przy starcie, a PIN z kopii jest zerowany jeszcze przed podmianą.
3. Wynik testu na symulatorze iPhone'a ginął w potoku (`tee`) – przepływ pokazywał sukces mimo błędu. Poprawione (`pipefail`).

## Kontrola APK do próby

| Sprawdzenie | Wynik |
|---|---|
| Identyfikator / wersja | `io.github.maksiu0284.niezapominajka.proba`, 0.9.0-proba (kod 1) |
| Android | min 8.0 (API 26), cel API 36, arm64-v8a |
| Uprawnienia | POST_NOTIFICATIONS, RECEIVE_BOOT_COMPLETED, USE_BIOMETRIC, USE_FINGERPRINT, VIBRATE, wewnętrzne DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION. **Brak INTERNET**, brak dostępu do sieci, pamięci, aparatu, kontaktów, SMS |
| Kopia systemowa | `allowBackup=false`, `dataExtractionRules` wyklucza wszystko (chmura i przenoszenie między urządzeniami) |
| Ruch jawny | `usesCleartextTraffic=false` (i tak brak uprawnienia do sieci) |
| Składniki dostępne z zewnątrz | ekran startowy (wymagany) oraz `ProfileInstallReceiver` biblioteki androidx chroniony uprawnieniem systemowym `DUMP` (niedostępny dla zwykłych aplikacji). Odbiorniki powiadomień i restartu – niedostępne z zewnątrz |
| Podpis | klucz próbny, certyfikat SHA-256 `115989608d1d15ac18e6b636e076d273e01a86d8a9abbc8033dae4ab37cfe8c1` |

## OWASP MASVS 2 – przegląd

| Obszar | Ocena | Uzasadnienie |
|---|---|---|
| STORAGE-1 (dane wrażliwe bezpiecznie zapisane) | spełnione | cała baza i załączniki w zaszyfrowanej bazie; klucz 256-bit zaszyfrowany kluczem Keystore (StrongBox, gdy dostępny) / Keychain `ThisDeviceOnly`; test skanuje pliki |
| STORAGE-2 (brak wycieku) | spełnione | brak kopii Google/iCloud, `FLAG_SECURE`, zasłona na liście ostatnich, ogólne powiadomienia (widoczność `private`), logi bez danych (test na emulatorze), pliki tymczasowe usuwane przy starcie i blokadzie |
| CRYPTO-1/2 | spełnione | tylko sprawdzone algorytmy: ChaCha20-Poly1305 (baza), AES-256-GCM + scrypt N=32768 (kopia), scrypt N=16384 (PIN), losowość z `Random.secure` / systemu |
| AUTH-1..3 | spełnione | PIN ≥ 6 cyfr / hasło ≥ 8 znaków; opóźnienie od 5. próby, zapisane w zaszyfrowanej bazie; biometria związana z kluczem Keystore/Keychain (`CryptoObject`, unieważnienie po zmianie odcisków); brak „tylnych drzwi” – zapomniany PIN = wyczyszczenie |
| NETWORK-1/2 | nie dotyczy | aplikacja nie ma uprawnienia do sieci i nie otwiera portów (sprawdzone na emulatorze) |
| PLATFORM-1..3 | spełnione | tylko niezbędne uprawnienia; składniki niedostępne z zewnątrz; pliki do podglądu przez `FileProvider` tylko na czas otwarcia; brak WebView |
| CODE-1..4 | spełnione | biblioteki najnowsze dozwolone, 0 znanych luk; walidacja wejścia i plików (rozszerzenie a zawartość, rozmiar); zabezpieczenie formuł w eksporcie |
| RESILIENCE | częściowo, świadomie | kod zaciemniony (R8), brak debugowania; bez wykrywania roota/emulatora – dla aplikacji jednej osoby, która nie chroni tajemnic przed właścicielem telefonu, nie jest to potrzebne |
| PRIVACY-1..4 | spełnione | brak statystyk, reklam, identyfikatorów, sieci; dane tylko w telefonie |

Znane ograniczenia (opisane, nie ukryte):
- Kto zna PIN i ma odblokowany telefon, widzi wszystko – zgodnie z założeniem aplikacji dla jednej osoby.
- Na zrootowanym telefonie z działającym złośliwym oprogramowaniem odczyt pamięci w czasie, gdy aplikacja jest odblokowana, jest możliwy – dotyczy każdej aplikacji.
- PIN 6-cyfrowy ma 1 000 000 kombinacji; ochroną przed zgadywaniem jest opóźnienie (do 15 min na próbę) i to, że klucz bazy leży w Keystore, a nie w pliku.

## Czego nie sprawdzono na prawdziwym telefonie

Emulatory i symulator nie zastąpią tych prób – są w liście próby w instrukcji instalacji:
1. Odcisk palca / twarz na prawdziwym czytniku; **unieważnienie biometrii po dodaniu odcisku** (sprawdzone tylko w kodzie i dokumentacji Androida/iOS; emulator nie miał zapisanych odcisków – stan „niezapisana”).
2. StrongBox (osobny układ zabezpieczeń) – emulator go nie ma.
3. Przyjście powiadomienia o czasie, po restarcie telefonu i przy agresywnym oszczędzaniu baterii producenta (Xiaomi, Samsung, Huawei itp.).
4. Zmiana strefy czasowej i przejście na czas letni/zimowy przy zaplanowanych powiadomieniach.
5. Prawdziwy brak miejsca w pamięci telefonu (w testach symulowany błędem zapisu).
6. Zapis kopii na pendrive / kartę przez systemowe okno wyboru miejsca u różnych producentów.
7. SMS i e-mail z szablonu w prawdziwych aplikacjach SMS i poczty.
8. Zasłonięty podgląd na liście ostatnich aplikacji i blokada zrzutów ekranu (na emulatorze bez wyświetlacza nie da się tego obejrzeć).
9. iPhone: wszystko poza symulatorem (zgodnie z zadaniem). W symulatorze **nie da się udzielić zgody na powiadomienia bez dotknięcia okna systemowego**, więc plan powiadomień na iOS sprawdzono tylko w logice (ten sam kod planu co Android) – samo planowanie przez iOS nie zostało sprawdzone.
10. Instalacja po wejściu w życie blokady Google (rejestracja identyfikatora i zaproszenie telefonu).

## Wynik ostatniego przebiegu

Przebieg [52411578045](https://github.com/maksiu0284/niezapominajka/actions/runs/52411578045), zmiana `a5f13d1`, 29.12.2026:

| Zadanie | Wynik |
|---|---|
| Logika: wektory z kodu 1.2.0 wygenerowane na nowo (identyczne z zapisanymi), `flutter analyze` bez uwag, 37 testów | zaliczone |
| Android 8.0 (API 26, emulator x86_64): pełna ścieżka, 9 zaplanowanych powiadomień, APK: 0 gniazd sieciowych, brak INTERNET i ALLOW_BACKUP, logi bez danych | zaliczone |
| Android 16 (API 36, emulator x86_64): jw.; bez zgody na powiadomienia Android i tak przyjmuje plan (9), aplikacja pokazuje ostrzeżenie | zaliczone |
| iPhone 16e (symulator, obraz macOS 26): pełna ścieżka poza planowaniem powiadomień (brak zgody w symulatorze), 0 symboli sieciowych | zaliczone |

Biometria na emulatorach i symulatorze: stan „niezapisana” (brak odcisków) – włączenia nie dało się sprawdzić.
