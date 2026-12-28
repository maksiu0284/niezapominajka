# Niezapominajka na telefon (wersja próbna)

Wersja dla jednej osoby na Androida i iPhone'a. Wszystkie dane są tylko w telefonie, zaszyfrowane
(SQLite3 Multiple Ciphers, klucz w Android Keystore / iOS Keychain). Aplikacja nie ma uprawnienia
INTERNET i niczego nie udostępnia w sieci. Licencja AGPL-3.0, jak program na komputer.

- `app/` – aplikacja Flutter 3.50.4 (Dart 3.14.4), kod systemowy w `android/` (Kotlin) i `ios/` (Swift).
- `app/test/` – testy logiki (porównanie z wersją na komputer), bazy, kopii i wyglądu.
- `app/integration_test/` – test na emulatorze Androida i symulatorze iPhone'a.
- `narzedzia/wektory_z_komputera.py` – przypadki testowe liczone kodem wersji na komputer.

Budowa wersji próbnej: `cd app && NZK_PROBA=1 flutter build apk --release`.
Wydania APK nie są jeszcze publikowane.
