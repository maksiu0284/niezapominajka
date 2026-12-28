// Niezapominajka na telefon – stałe programu: moduły, pola, rodzaje terminów i urlopów.
// Wartości są przeniesione z wersji na komputer (app/config.py 1.2.0), bez kont i sieci.

const String nazwaProgramu = 'Niezapominajka';
const String wersjaProgramu = '0.9.0';
const String autor = 'Maksymilian Staszewski';
const String autorEmail = 'maksymilianstaszewski@gmail.com';
const String stronaProgramu = 'https://github.com/maksiu0284/niezapominajka';
const String licencja = 'GNU Affero General Public License v3.0 (AGPL-3.0)';

const int maxZalacznikMb = 25;

class Pole {
  final String nazwa;
  final String etykieta;
  final String typ; // text, tel, email, date, number, textarea, employee
  final bool wymagane;
  final bool unikalne;
  final bool wielkieLitery;
  final String podpowiedz;
  const Pole(this.nazwa, this.etykieta, this.typ,
      {this.wymagane = false, this.unikalne = false, this.wielkieLitery = false, this.podpowiedz = ''});
}

class Modul {
  final String klucz;
  final String etykieta;
  final String pojedynczo;
  final String nowy;
  final String? tabela;
  final List<Pole> pola;
  final List<String> polaListy;
  const Modul(this.klucz, this.etykieta, this.pojedynczo, this.nowy, this.tabela, this.pola, this.polaListy);
  bool get maObiekty => tabela != null;
}

const Map<String, Modul> moduly = {
  'employees': Modul('employees', 'Pracownicy', 'Pracownik', 'Nowy pracownik', 'employees', [
    Pole('first_name', 'Imię', 'text', wymagane: true),
    Pole('last_name', 'Nazwisko', 'text', wymagane: true),
    Pole('position', 'Stanowisko', 'text'),
    Pole('department', 'Dział', 'text'),
    Pole('phone', 'Telefon (do SMS)', 'tel'),
    Pole('email', 'E-mail', 'email'),
    Pole('contract_type', 'Rodzaj umowy', 'text'),
    Pole('hired_on', 'Data zatrudnienia', 'date'),
    Pole('emergency_name', 'Kontakt awaryjny', 'text', podpowiedz: 'Do kogo dzwonić w razie wypadku.'),
    Pole('emergency_relation', 'Kim jest dla pracownika', 'text', podpowiedz: 'Np. żona, brat, rodzic.'),
    Pole('emergency_phone', 'Telefon kontaktu awaryjnego', 'tel'),
    Pole('notes', 'Uwagi', 'textarea'),
    Pole('private_notes', 'Notatki poufne', 'textarea'),
  ], [
    'position',
    'department',
    'phone'
  ]),
  'vehicles': Modul('vehicles', 'Pojazdy', 'Pojazd', 'Nowy pojazd', 'vehicles', [
    Pole('registration', 'Numer rejestracyjny', 'text', wymagane: true, unikalne: true, wielkieLitery: true),
    Pole('name', 'Nazwa / oznaczenie', 'text'),
    Pole('brand_model', 'Marka i model', 'text'),
    Pole('vin', 'VIN', 'text', wielkieLitery: true),
    Pole('production_year', 'Rok produkcji', 'number'),
    Pole('responsible_employee_id', 'Kierowca / opiekun', 'employee'),
    Pole('notes', 'Uwagi', 'textarea'),
  ], [
    'registration',
    'brand_model'
  ]),
  'machines': Modul('machines', 'Maszyny', 'Maszyna', 'Nowa maszyna', 'machines', [
    Pole('name', 'Nazwa maszyny', 'text', wymagane: true),
    Pole('inventory_number', 'Numer inwentarzowy', 'text', unikalne: true, wielkieLitery: true),
    Pole('serial_number', 'Numer seryjny', 'text'),
    Pole('manufacturer', 'Producent / model', 'text'),
    Pole('location', 'Lokalizacja / hala', 'text'),
    Pole('responsible_employee_id', 'Opiekun maszyny', 'employee'),
    Pole('notes', 'Uwagi', 'textarea'),
  ], [
    'inventory_number',
    'location'
  ]),
  'company': Modul('company', 'Sprawy firmy', 'Sprawa firmy', 'Nowy termin firmy', null, [], []),
};

const List<String> modulyZObiektami = ['employees', 'vehicles', 'machines'];

const Map<String, String> jednostki = {'days': 'dni', 'months': 'miesięcy', 'years': 'lat'};

// (moduł, nazwa, co ile, jednostka) – jak w wersji na komputer.
const List<(String, String, int?, String?)> domyslneRodzaje = [
  ('employees', 'Badania lekarskie okresowe', null, null),
  ('employees', 'Szkolenie BHP okresowe', null, null),
  ('employees', 'Koniec umowy', null, null),
  ('employees', 'Uprawnienia (UDT, SEP, prawo jazdy)', null, null),
  ('employees', 'Badania psychotechniczne', 5, 'years'),
  ('employees', 'Ubezpieczenie pracownika', 12, 'months'),
  ('employees', 'Inne', null, null),
  ('vehicles', 'Przegląd techniczny', 12, 'months'),
  ('vehicles', 'Ubezpieczenie OC', 12, 'months'),
  ('vehicles', 'Ubezpieczenie AC', 12, 'months'),
  ('vehicles', 'Serwis okresowy', 12, 'months'),
  ('vehicles', 'Wymiana opon', 6, 'months'),
  ('vehicles', 'Legalizacja tachografu', 2, 'years'),
  ('vehicles', 'Rata leasingu', 1, 'months'),
  ('vehicles', 'Inne', null, null),
  ('machines', 'Przegląd okresowy', 12, 'months'),
  ('machines', 'Serwis', 6, 'months'),
  ('machines', 'Badanie UDT', 12, 'months'),
  ('machines', 'Pomiary elektryczne', 5, 'years'),
  ('machines', 'Kalibracja / legalizacja', 12, 'months'),
  ('machines', 'Inne', null, null),
  ('company', 'Płatność', 1, 'months'),
  ('company', 'Podatek', 1, 'months'),
  ('company', 'ZUS', 1, 'months'),
  ('company', 'Licencja / abonament', 12, 'months'),
  ('company', 'Umowa najmu / dzierżawy', null, null),
  ('company', 'Ubezpieczenie firmy', 12, 'months'),
  ('company', 'Inne', null, null),
];

class RodzajUrlopu {
  final String etykieta;
  final String kod;
  final bool limit;
  const RodzajUrlopu(this.etykieta, this.kod, this.limit);
}

const Map<String, RodzajUrlopu> rodzajeUrlopow = {
  'wypoczynkowy': RodzajUrlopu('Urlop wypoczynkowy', 'W', true),
  'na_zadanie': RodzajUrlopu('Urlop na żądanie', 'Ż', true),
  'bezplatny': RodzajUrlopu('Urlop bezpłatny', 'B', false),
  'okolicznosciowy': RodzajUrlopu('Urlop okolicznościowy', 'O', false),
  'opieka': RodzajUrlopu('Opieka nad dzieckiem', 'D', false),
  'inny': RodzajUrlopu('Inna nieobecność', 'I', false),
  'zwolnienie': RodzajUrlopu('Zwolnienie lekarskie', 'L4', false),
};
const int urlopNaZadanieDomyslnie = 4;
const String rodzajTerminuUrlopu = 'Zaplanowany urlop';

const List<String> modulyHistorii = ['vehicles', 'machines'];
const Map<String, String> rodzajeHistorii = {
  'przeglad': 'Przegląd',
  'serwis': 'Serwis',
  'naprawa': 'Naprawa',
  'opony': 'Opony',
  'udt': 'UDT',
  'inne': 'Inne',
};
const Map<String, String> wynikiHistorii = {'pozytywny': 'Pozytywny', 'z_uwagami': 'Z uwagami', 'negatywny': 'Negatywny'};
const Map<String, (String, String)> licznik = {
  'vehicles': ('Przebieg', 'km'),
  'machines': ('Motogodziny', 'mth'),
};

const Map<String, String> statusyUsterek = {
  'new': 'Nowe',
  'accepted': 'Przyjęte',
  'done': 'Załatwione',
  'rejected': 'Odrzucone',
};

const Map<String, String> kategoriePlikow = {
  'umowy': 'Umowy',
  'badania': 'Badania',
  'certyfikaty': 'Certyfikaty i szkolenia',
  'inne': 'Inne',
};

const String szablonSms =
    'Dzień dobry {osoba}. Przypomnienie z firmy {firma}: {sprawa} – {obiekt}. Termin: {termin} ({ile}). Proszę o zajęcie się sprawą.';
const String szablonTematu = 'Przypomnienie: {sprawa} – termin {termin}';
const String szablonEmail =
    'Dzień dobry {osoba},\n\nprzypominam o terminie: {sprawa}\nDotyczy: {obiekt}\nTermin: {termin} ({ile})\n\nProszę o zajęcie się sprawą.\n\nPozdrawiam\n{nadawca}\n{firma}';

const Map<String, String> domyslneUstawienia = {
  'company_name': '',
  'owner_name': '',
  'remind_days': '30',
  'urgent_days': '7',
  'leave_carry_first': '1',
  'notify_hour': '8',
  'notify_repeat_days': '7',
  'lock_minutes': '3',
  'template_sms': szablonSms,
  'template_email_subject': szablonTematu,
  'template_email_body': szablonEmail,
  'backup_last': '',
  'backup_remind_days': '30',
};

// Biblioteki dołączone do aplikacji (karta „O programie”).
const List<(String, String)> biblioteki = [
  ('Flutter i Dart', 'BSD-3-Clause'),
  ('SQLite', 'domena publiczna'),
  ('SQLite3 Multiple Ciphers', 'MIT'),
  ('sqlite3 (Dart)', 'MIT'),
  ('flutter_local_notifications', 'BSD-3-Clause'),
  ('timezone', 'BSD-2-Clause'),
  ('flutter_timezone', 'Apache-2.0'),
  ('file_picker', 'MIT'),
  ('url_launcher', 'BSD-3-Clause'),
  ('path_provider', 'BSD-3-Clause'),
  ('PointyCastle', 'MIT'),
  ('archive', 'MIT'),
  ('crypto', 'BSD-3-Clause'),
  ('AndroidX Biometric', 'Apache-2.0'),
];
