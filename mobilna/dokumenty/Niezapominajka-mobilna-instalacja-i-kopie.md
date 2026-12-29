# Niezapominajka na telefon 0.9.0 (próba) – instalacja i kopie zapasowe

Wersja próbna dla jednej osoby. Dane są tylko w telefonie, zaszyfrowane. Aplikacja nie łączy się z internetem
i nie ma uprawnienia do internetu. W przykładach używaj tylko danych zmyślonych (np. „Jan Testowy”, telefon 111111111).

## Wymagania

- Android 8.0 lub nowszy, procesor 64-bitowy ARM (praktycznie każdy telefon z ostatnich lat).
- Ok. 60 MB wolnego miejsca.
- iPhone: wersja na iPhone'a jest sprawdzana tylko w symulatorze; pliku do instalacji na iPhonie nie ma.

## Instalacja na telefonie z Androidem

Przed styczniową blokadą Google APK zainstaluje się bez rejestracji. Gdy blokada obejmie Polskę, telefon musi być
zaproszony, a identyfikator zarejestrowany (patrz „Niezapominajka-mobilna-konto-Google-i-klucz.md”) – **najlepiej zrób
kroki 1, 3 i 4 tamtej instrukcji przed pierwszą instalacją.**

1. Skopiuj `Niezapominajka-telefon-0.9.0-proba.apk` na telefon (kabel USB lub pendrive OTG).
2. Sprawdź sumę kontrolną na komputerze (Ubuntu):
   ```bash
   sha256sum -c Niezapominajka-telefon-0.9.0-proba.apk.sha256
   ```
3. Na telefonie otwórz plik w aplikacji „Pliki”. Android zapyta o zgodę na instalację z tego źródła – zezwól tylko tej
   aplikacji „Pliki”, a po instalacji tę zgodę wyłącz (Ustawienia → Aplikacje → Dostęp specjalny → Instalowanie
   nieznanych aplikacji).
4. Play Protect może ostrzec o nieznanej aplikacji – to normalne dla wersji spoza sklepu.

Albo z komputera przez kabel (włączone debugowanie USB):

```bash
sudo apt install -y adb
adb install Niezapominajka-telefon-0.9.0-proba.apk
```

Na ekranie pojawi się ikona **„Niezapominajka (próba)”**. To osobna aplikacja – nie zastąpi przyszłego wydania i nie
łączy się z programem na komputerze.

## Pierwsze uruchomienie

1. Kreator prosi o PIN (co najmniej 6 cyfr) albo hasło (co najmniej 8 znaków). **Nie ma odzyskiwania PIN-u.**
   Zapomniany PIN = wyczyszczenie danych („Nie pamiętam PIN-u” na ekranie blokady) i przywrócenie z kopii.
2. W kreatorze ustawiasz też **hasło kopii zapasowej** (co najmniej 10 znaków, inne niż PIN). Zapisz je poza telefonem –
   bez niego kopii nikt nie odczyta. Na nowym telefonie wybierz w kreatorze „Mam kopię z innego telefonu – przywróć”.
3. Opcjonalnie włącz odcisk palca / twarz (Ustawienia). Po dodaniu nowego odcisku w telefonie biometria w Niezapominajce
   przestaje działać i trzeba ją włączyć ponownie PIN-em – to celowe zabezpieczenie.
4. Zgoda na powiadomienia: powiadomienia pokazują tylko liczbę spraw, bez nazwisk i szczegółów.
5. Jeśli Android oszczędza baterię kosztem Niezapominajki, na ekranie głównym i w Ustawieniach pojawi się ostrzeżenie
   z przyciskiem – bez wyłączenia oszczędzania przypomnienia mogą się spóźniać.

Aplikacja blokuje się po wyjściu z niej i po bezczynności (Ustawienia → „Zablokuj po bezczynności”). Krótkie wyjście
do wyboru pliku albo wysłania SMS-a (do 2 minut) nie blokuje. Po 4 błędnych próbach PIN-u każda kolejna wymaga
odczekania: 30 s, potem dwa razy dłużej, do 15 minut. Licznik nie znika po zamknięciu aplikacji.

## Kopia zapasowa

Aplikacja jest wyłączona z kopii Google i iCloud – bez Twojej kopii utrata telefonu oznacza utratę danych.

Zrobienie kopii: menu → **Kopia zapasowa → Utwórz kopię i wybierz miejsce zapisu**

1. Wybierz miejsce zapisu (np. pendrive, karta pamięci, folder „Pobrane” – potem skopiuj plik na komputer).
2. Plik ma rozszerzenie `.nzk` i jest zaszyfrowany hasłem kopii (scrypt + AES-256-GCM, tak samo jak w programie
   na komputer). „Zmień hasło kopii” dotyczy kolejnych kopii – starsze otwiera poprzednie hasło.
3. Ekran główny przypomina o kopii, gdy jej brak lub jest starsza niż wybrany okres (domyślnie co miesiąc,
   do zmiany na ekranie Kopia zapasowa).

Przywracanie: menu → **Kopia zapasowa → Przywróć z kopii**

1. Wybierz plik `.nzk` i podaj hasło tej kopii.
2. Aplikacja najpierw sprawdza całą kopię (hasło, każdą porcję danych, kompletność, bazę). Jeśli cokolwiek się nie
   zgadza, obecne dane zostają nietknięte.
3. Po przywróceniu ustawiasz nowy PIN; biometrię włączasz ponownie.

Kopie z programu na komputer lub serwer nie są przyjmowane (inny zakres danych) – i odwrotnie.

## Przeniesienie na nowy telefon

Kopia na starym telefonie → plik `.nzk` na nowy telefon → instalacja → w kreatorze „Mam kopię z innego telefonu – przywróć”.

## Co sprawdzić na swoim telefonie (lista próby)

1. Instalacja, kreator, PIN, odcisk palca.
2. Dodanie zmyślonego pracownika i terminu za 2 dni → czy przyjdzie powiadomienie (także po restarcie telefonu).
3. Lista ostatnich aplikacji: podgląd ma być zasłonięty; zrzut ekranu w aplikacji ma być zablokowany.
4. Dodanie nowego odcisku palca w ustawieniach telefonu → biometria w aplikacji ma się wyłączyć.
5. Załącznik: dodanie zdjęcia/PDF i otwarcie go.
6. Kopia na pendrive, odinstalowanie, ponowna instalacja, przywrócenie.
7. SMS i e-mail z szablonu (otwiera się aplikacja SMS / poczty z gotową treścią, nic nie jest wysyłane samo).
8. Duża czcionka w telefonie i tryb ciemny – czy wszystko się mieści.

Uwagi i błędy zapisuj (bez prawdziwych danych) – na ich podstawie powstanie wersja do wydania.

## Odinstalowanie

Odinstalowanie usuwa wszystkie dane aplikacji i klucz z Keystore – bez kopii nie da się ich odzyskać.
