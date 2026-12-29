# Niezapominajka na telefon – konto Google i klucz podpisu

Instrukcja dla właściciela (Maksymilian Staszewski). Zasady Google sprawdzone 29.12.2026.

## Dlaczego to jest potrzebne

Google od stycznia 2027 r. stopniowo, w ciągu kilku miesięcy, we wszystkich krajach blokuje na certyfikowanych telefonach z Androidem instalację aplikacji z niezarejestrowanym identyfikatorem – także plików APK spoza sklepu ([blog Android Developers, 19.11.2026](https://developer.android.com/blog/posts/android-developer-verification-2027)).

Wybrane jest **konto do ograniczonej dystrybucji** (limited distribution): bez opłaty, bez dowodu tożsamości, aplikacja działa na urządzeniach zaproszonych przez właściciela. Obecny limit to 50 urządzeń ([przewodnik Google](https://developer.android.com/developer-verification/guides/limited-distribution)). Pomoc Google w części artykułów podaje jeszcze stary limit 20 urządzeń ([Pomoc Android Developer Console](https://support.google.com/android-developer-console/answer/17131204?hl=en)), więc przyjmij, że pewne jest 20, a zapowiedziane 50.

Google opisuje ten rodzaj konta jako przeznaczony dla hobbystów, uczniów i do użytku prywatnego, bez celu handlowego ([przewodnik Google](https://developer.android.com/developer-verification/guides/limited-distribution)). Niezapominajka jest darmowa i otwarta (AGPL-3.0), ale jeśli kiedyś miałaby trafić do szerszego grona, trzeba przejść na pełną dystrybucję (jednorazowo 25 USD i weryfikacja tożsamości, [Pomoc Google](https://support.google.com/android-developer-console/answer/16604405?hl=en)).

## Ważne zanim cokolwiek zainstalujesz

Konto ograniczonej dystrybucji pozwala zarejestrować **tylko identyfikator, którego Android nigdy wcześniej nie widział** ([Pomoc Google](https://support.google.com/android-developer-console/answer/17131204?hl=en)). Dlatego:

1. Najpierw zarejestruj identyfikatory (krok 3), dopiero potem instaluj APK.
2. Program ma dwa identyfikatory:
   - `io.github.maksiu0284.niezapominajka.proba` – wersja próbna (ikona „Niezapominajka (próba)”), podpisana kluczem próbnym,
   - `io.github.maksiu0284.niezapominajka` – przyszłe wydanie, podpisane Twoim kluczem z kroku 2.
3. Gdyby rejestracja zwróciła błąd „nazwa już istnieje”, nie instaluj niczego i daj znać – zmienię identyfikator.

## Krok 1. Konto Google i Android Developer Console

Potrzebne: konto Google z **weryfikacją dwuetapową**, **profil płatności Google** (tylko imię, nazwisko i adres – nic nie jest pobierane) oraz adres e-mail do kontaktu z Google ([przewodnik Google](https://developer.android.com/developer-verification/guides/limited-distribution)).

1. Włącz weryfikację dwuetapową: [myaccount.google.com/signinoptions/twosv](https://myaccount.google.com/signinoptions/twosv).
2. Wejdź na [stronę Android developer verification](https://developer.android.com/developer-verification) i wybierz zakładanie konta w **Android Developer Console**.
3. Rodzaj dystrybucji: **Limited distribution** (ograniczona). Rodzaj konta: **Personal** (osobiste) – jedyny możliwy przy ograniczonej dystrybucji ([Pomoc Google](https://support.google.com/android-developer-console/answer/16604405?hl=en)).
4. Połącz lub utwórz profil płatności Google, podaj e-mail kontaktowy (nie będzie publiczny).
5. Nazwa twórcy: np. „Maksymilian Staszewski”. Ta nazwa pojawi się na zaproszonym telefonie przy autoryzacji.

## Krok 2. Twój klucz podpisu wydań (Ubuntu)

Klucz tworzysz i przechowujesz sam. Nikt inny (ani ja) nie powinien go znać. Utrata klucza = brak możliwości aktualizacji aplikacji na telefonach bez odinstalowania (czyli bez wyczyszczenia danych – przed tym trzeba zrobić kopię).

Wklej w terminalu:

```bash
sudo apt update && sudo apt install -y openjdk-21-jre-headless
mkdir -p ~/niezapominajka-klucz && chmod 700 ~/niezapominajka-klucz
cd ~/niezapominajka-klucz
keytool -genkeypair -v -storetype PKCS12 -keystore niezapominajka-wydanie.jks \
  -alias niezapominajka -keyalg RSA -keysize 4096 -validity 10000 \
  -dname "CN=Maksymilian Staszewski, O=Niezapominajka, C=PL"
chmod 600 niezapominajka-wydanie.jks
```

`keytool` zapyta dwa razy o hasło – wymyśl długie (np. 5–6 losowych słów) i zapisz w menedżerze haseł.

Odcisk SHA-256 potrzebny w kroku 3:

```bash
keytool -list -v -keystore ~/niezapominajka-klucz/niezapominajka-wydanie.jks -alias niezapominajka | grep 'SHA256:'
```

Kopia klucza: skopiuj `niezapominajka-wydanie.jks` na dwa pendrive'y trzymane w różnych miejscach (hasło osobno). Nie wysyłaj go mailem ani do chmury bez szyfrowania.

## Krok 3. Rejestracja identyfikatorów

W Android Developer Console → **Packages** (Pakiety) → zarejestruj nową nazwę: podaj identyfikator i odcisk SHA-256 certyfikatu podpisu ([przewodnik Google](https://developer.android.com/developer-verification/guides/android-developer-console)).

| Identyfikator | Odcisk SHA-256 |
|---|---|
| `io.github.maksiu0284.niezapominajka.proba` | `11:59:89:60:8D:1D:15:AC:18:E6:B6:36:E0:76:D2:73:E0:1A:86:D8:A9:AB:BC:80:33:DA:E4:AB:37:CF:E8:C1` (klucz próbny) |
| `io.github.maksiu0284.niezapominajka` | wynik polecenia z kroku 2 (Twój klucz) |

Jeśli konsola poprosi o „dowód własności” (podpisany APK), daj znać – przygotuję mały plik APK podpisany właściwym kluczem. Dla identyfikatora wydania podpisujesz go sam poleceniem, które wtedy podam.

## Krok 4. Zaproszenie Twojego telefonu

W Android Developer Console → **Devices** (Urządzenia) ([Pomoc Google](https://support.google.com/android-developer-console/answer/17131204?hl=en)):

1. Dodaj urządzenie i nadaj nazwę, np. „Mój telefon”.
2. Zeskanuj telefonem pokazany kod QR (albo wyślij sobie link – ważny 7 dni).
3. Telefon zapyta, czy znasz i ufasz twórcy – potwierdź; pokaże kod autoryzacji.
4. Wpisz kod w konsoli i wybierz **Add device**.

Usunięcie urządzenia z listy jest nieodwracalne – telefon przestanie dostawać aktualizacje, dopóki nie zostanie zaproszony ponownie.

## Krok 5. Klucz w chronionym środowisku GitHub

Dopiero po udanej próbie na telefonie i Twojej osobnej zgodzie na wydanie. Polecenia zakładają środowisko `mobilna-podpis`, które: wymaga Twojego zatwierdzenia każdego uruchomienia i działa tylko dla tagów `mobilna-v*`.

```bash
R=maksiu0284/niezapominajka
MOJE_ID=$(gh api user --jq .id)
gh api -X PUT repos/$R/environments/mobilna-podpis --input - <<JSON
{"reviewers":[{"type":"User","id":$MOJE_ID}],
 "prevent_self_review":false,
 "deployment_branch_policy":{"protected_branches":false,"custom_branch_policies":true}}
JSON
gh api -X POST repos/$R/environments/mobilna-podpis/deployment-branch-policies -f name='mobilna-v*' -f type=tag

base64 -w0 ~/niezapominajka-klucz/niezapominajka-wydanie.jks | gh secret set NZK_KEYSTORE_B64 --env mobilna-podpis -R $R
gh secret set NZK_KLUCZ_ALIAS --env mobilna-podpis -R $R --body niezapominajka
gh secret set NZK_KEYSTORE_HASLO --env mobilna-podpis -R $R   # wklej hasło, Enter
gh api repos/$R/environments/mobilna-podpis/secrets --jq '.secrets[].name'
```

Sekretów nie da się odczytać z GitHuba – można je tylko nadpisać lub usunąć. Plik `.jks` zostaje u Ciebie.

Ochrona tagów `mobilna-v*` przed utworzeniem przez kogoś innego (zalecane):

```bash
gh api -X POST repos/$R/rulesets --input - <<'JSON'
{"name":"Tagi mobilna","target":"tag","enforcement":"active",
 "conditions":{"ref_name":{"include":["refs/tags/mobilna-v*"],"exclude":[]}},
 "rules":[{"type":"deletion"},{"type":"non_fast_forward"},{"type":"update"}],
 "bypass_actors":[{"actor_id":5,"actor_type":"RepositoryRole","bypass_mode":"always"}]}
JSON
```

## Krok 6. Wydanie (po zgodzie)

Przepływ jest przygotowany w `mobilna/przygotowane/mobilna-wydanie.yml` i jest **nieaktywny**. Po zgodzie: skopiowanie go do `.github/workflows/`, ustawienie numeru wersji, tag `mobilna-v1.0.0`. GitHub zbuduje APK, sprawdzi brak uprawnienia INTERNET i podpis, a potem utworzy osobne wydanie **nieoznaczone jako „Latest”** z informacją, że APK działa tylko na zaproszonych urządzeniach. Do iPhone'a nic nie jest publikowane.

Przejście z wersji próbnej na wydanie: to inna aplikacja (inny identyfikator). Zrób kopię w próbnej (Ustawienia → Kopia zapasowa), zainstaluj wydanie, przywróć kopię, sprawdź dane, dopiero wtedy odinstaluj próbną.
