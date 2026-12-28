// Stan aplikacji: otwarcie zaszyfrowanej bazy, blokada, kopie, wyczyszczenie.

import 'dart:convert';
import 'dart:io';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/foundation.dart';
import 'package:path_provider/path_provider.dart';

import 'dane/baza.dart';
import 'dane/natywne.dart';
import 'dane/powiadomienia.dart';
import 'dane/schemat.dart';
import 'dane/sejf.dart';
import 'dane/uslugi.dart';
import 'logika/daty.dart';
import 'logika/konfiguracja.dart';
import 'logika/kopia_format.dart';

class Stan extends ChangeNotifier {
  late String katalogDanych;
  late String katalogTymczasowy;
  Baza? _baza;
  Uslugi? _uslugi;
  Sejf? _sejf;
  Uint8List? _klucz;
  bool odblokowana = false;
  String? bladStartu;

  /// Trwa akcja w innej aplikacji (wybór pliku, SMS) – krótkie wyjście nie blokuje od razu.
  DateTime? zewnetrznaOd;

  Baza get baza => _baza!;
  Uslugi get u => _uslugi!;
  Sejf get sejf => _sejf!;
  bool get gotowa => _baza != null;
  bool get skonfigurowana => _baza != null && baza.ustawienie('setup_done') == '1';

  Future<void> start() async {
    try {
      final sup = await getApplicationSupportDirectory();
      katalogDanych = '${sup.path}/dane';
      final tmp = await getTemporaryDirectory();
      katalogTymczasowy = '${tmp.path}/nzk-tymczasowe';
      await Directory(katalogDanych).create(recursive: true);
      await Natywne.wykluczZKopii(sup.path);
      await wyczyscTymczasowe();
      final istnieje = File('$katalogDanych/${Baza.nazwaPliku}').existsSync();
      if (istnieje && !await Natywne.maKluczBazy()) {
        bladStartu = 'Dane w aplikacji są, ale klucz do nich zniknął z urządzenia (np. po zmianie zabezpieczeń '
            'telefonu). Bez klucza nie da się ich odczytać. Wyczyść aplikację i przywróć kopię zapasową.';
        notifyListeners();
        return;
      }
      _klucz = await Natywne.kluczBazy(utworz: !istnieje);
      _otworz();
      u.zamknijMinioneUrlopy();
      await Powiadomienia.start();
      if (skonfigurowana) {
        try {
          await Powiadomienia.odswiez(u);
        } catch (_) {}
      }
    } catch (e) {
      bladStartu = e.toString();
    }
    notifyListeners();
  }

  /// Tylko testy: baza w podanym katalogu z podanym kluczem (bez Keystore i powiadomień).
  @visibleForTesting
  void otworzTestowo(String katalog, String tymczasowy, Uint8List klucz) {
    katalogDanych = katalog;
    katalogTymczasowy = tymczasowy;
    _klucz = klucz;
    _otworz();
    notifyListeners();
  }

  static const koncowkaNowej = '.przywracana';

  void _otworz() {
    // pozostałość po przerwanym przywracaniu (wyłączony telefon, brak miejsca) – stara baza jest nietknięta
    for (final s in ['', '-journal', '-wal', '-shm']) {
      final f = File('$katalogDanych/${Baza.nazwaPliku}$koncowkaNowej$s');
      if (f.existsSync()) f.deleteSync();
    }
    _baza = Baza.otworz(katalogDanych, _klucz!);
    _uslugi = Uslugi(_baza!);
    _sejf = Sejf(_baza!);
  }

  Future<void> wyczyscTymczasowe() async {
    try {
      final d = Directory(katalogTymczasowy);
      if (d.existsSync()) d.deleteSync(recursive: true);
    } catch (_) {}
    try {
      await FilePicker.clearTemporaryFiles();
    } catch (_) {}
  }

  void odblokuj() {
    odblokowana = true;
    notifyListeners();
  }

  Future<void> zablokuj() async {
    if (!odblokowana) return;
    odblokowana = false;
    notifyListeners();
    await wyczyscTymczasowe();
  }

  int get minutyBlokady => int.tryParse(baza.ustawienie('lock_minutes', '3')) ?? 3;

  /// Po każdej zmianie terminów: nowy plan powiadomień.
  Future<void> zmianaTerminow() async {
    try {
      await Powiadomienia.odswiez(u);
    } catch (_) {}
    notifyListeners();
  }

  // ---------- kreator ----------

  Future<void> zakonczKreator(
      {required String firma, required String wlasciciel, required String pin, required String hasloKopii}) async {
    await sejf.ustawPin(pin);
    await ustawHasloKopii(hasloKopii);
    baza.ustaw('company_name', firma.trim());
    baza.ustaw('owner_name', wlasciciel.trim());
    baza.ustaw('setup_done', '1');
    odblokowana = true;
    notifyListeners();
  }

  // ---------- kopie ----------

  Future<void> ustawHasloKopii(String haslo) async {
    final sol = losoweBajty(16);
    final k = await compute(_wyprowadz, [haslo, sol, 32768, 8, 1]);
    baza.ustaw('backup_salt', base64.encode(sol));
    baza.ustaw('backup_key', base64.encode(k));
  }

  bool get maHasloKopii => baza.ustawienie('backup_key').isNotEmpty;

  int? get dniOdKopii {
    final d = parsujDate(baza.ustawienie('backup_last'));
    return d == null ? null : roznicaDni(dzisiaj(), d);
  }

  bool get przypomnijOKopii {
    final n = dniOdKopii;
    final co = int.tryParse(baza.ustawienie('backup_remind_days', '30')) ?? 30;
    if (u.b.jeden('SELECT 1 x FROM terms LIMIT 1') == null && u.b.jeden('SELECT 1 x FROM employees LIMIT 1') == null) {
      return false;
    }
    return n == null || n >= co;
  }

  /// Tworzy zaszyfrowaną kopię i sprawdza ją od razu (odszyfrowanie i sumy kontrolne). Zwraca bajty pliku.
  Future<Uint8List> utworzKopie() async {
    final sol = Uint8List.fromList(base64.decode(baza.ustawienie('backup_salt')));
    final k = Uint8List.fromList(base64.decode(baza.ustawienie('backup_key')));
    final kluczKopii = losoweBajty(32);
    final db = baza.migawka(katalogTymczasowy, _klucz!, kluczKopii);
    final man = <String, Object?>{
      'program': programKopii,
      'format': formatKopii,
      'program_version': wersjaProgramu,
      'schema': wersjaSchematu,
      'created': teraz(),
      'firma': baza.ustawienie('company_name'),
      'db_sha256': sha256Hex(db),
      'db_key': hex(kluczKopii),
    };
    final plik = await compute(_szyfruj, [man, db, k, sol]);
    await compute(_sprawdz, [plik, k]);
    return plik;
  }

  void kopiaZapisana() {
    baza.ustaw('backup_last', iso(dzisiaj()));
    notifyListeners();
  }

  /// Pełne sprawdzenie kopii, potem zamiana bazy. Bieżąca baza trafia najpierw do lokalnej kopii bezpieczeństwa.
  Future<void> przywroc(Uint8List plik, String haslo) async {
    final (man, db) = await compute(_odszyfruj, [plik, haslo]);
    final kluczKopii = _zHex(man['db_key'] as String? ?? '');
    final schema = man['schema'] as int? ?? 999;
    if (schema > wersjaSchematu) throw BladKopii('Kopia pochodzi z nowszej wersji aplikacji. Zaktualizuj aplikację.');
    // Nowa baza powstaje obok obecnej (ten sam katalog = ten sam system plików), a podmiana to jedno
    // atomowe przemianowanie. Przerwanie w dowolnym momencie zostawia albo starą, albo nową bazę – nigdy żadnej.
    final tmp = '$katalogDanych/${Baza.nazwaPliku}$koncowkaNowej';
    File(tmp).writeAsBytesSync(db, flush: true);
    try {
      final t = Baza.otworzPlik(tmp, kluczKopii);
      try {
        final ok = t.select('PRAGMA integrity_check').first.values.first;
        if (ok != 'ok') throw BladKopii('Baza w kopii jest uszkodzona.');
        if (t.select("SELECT 1 FROM sqlite_master WHERE type='table' AND name='terms'").isEmpty) {
          throw BladKopii('Kopia nie zawiera danych Niezapominajki.');
        }
        t.execute('PRAGMA journal_mode = DELETE');
        // PIN należy do telefonu, nie do kopii – zerowany przed podmianą, więc obowiązuje także po przerwaniu.
        t.execute("UPDATE settings SET value='' WHERE key IN ('pin_hash','bio_hash')");
        t.execute("PRAGMA hexrekey='${hex(_klucz!)}'");
      } finally {
        t.close();
      }
      // lokalna kopia bezpieczeństwa obecnych danych (zaszyfrowana tym samym kluczem), najwyżej 3 ostatnie
      final kopie = '$katalogDanych/kopie-lokalne';
      Directory(kopie).createSync(recursive: true);
      baza.db.execute('VACUUM INTO ?', ['$kopie/przed-przywroceniem-${DateTime.now().microsecondsSinceEpoch}.db']);
      final stare = Directory(kopie).listSync().whereType<File>().toList()..sort((a, b) => b.path.compareTo(a.path));
      for (final f in stare.skip(3)) {
        f.deleteSync();
      }
      baza.zamknij();
      _baza = null;
      for (final s in ['-wal', '-shm']) {
        final f = File('$katalogDanych/${Baza.nazwaPliku}$s');
        if (f.existsSync()) f.deleteSync();
      }
      File(tmp).renameSync('$katalogDanych/${Baza.nazwaPliku}');
      _otworz();
      baza.ustaw('pin_hash', '');
      sejf.wylaczBiometrie();
      try {
        await Natywne.biometriaWylacz();
      } catch (_) {}
      baza.ustaw('setup_done', '1');
      baza.ustaw('backup_last', iso(dzisiaj()));
      await zmianaTerminow();
    } finally {
      final f = File(tmp);
      if (f.existsSync()) f.deleteSync();
      if (_baza == null) _otworz();
    }
  }

  /// Zapomniany PIN albo przekazanie telefonu: usuwa dane, klucze i powiadomienia.
  Future<void> wyczyscWszystko() async {
    try {
      _baza?.zamknij();
    } catch (_) {}
    _baza = null;
    try {
      await Powiadomienia.anulujWszystkie();
    } catch (_) {}
    try {
      final d = Directory(katalogDanych);
      if (d.existsSync()) d.deleteSync(recursive: true);
    } catch (_) {}
    await wyczyscTymczasowe();
    await Natywne.usunKlucze();
    odblokowana = false;
    bladStartu = null;
    _klucz = null;
    await start();
  }
}

Uint8List _zHex(String s) {
  if (s.length != 64) throw BladKopii('Kopia jest uszkodzona (klucz bazy).');
  return Uint8List.fromList([for (var i = 0; i < 64; i += 2) int.parse(s.substring(i, i + 2), radix: 16)]);
}

Uint8List _wyprowadz(List<Object> a) =>
    wyprowadzKlucz(a[0] as String, a[1] as Uint8List, a[2] as int, a[3] as int, a[4] as int);

Uint8List _szyfruj(List<Object> a) {
  final zip = spakuj(a[0] as Map<String, Object?>, a[1] as Uint8List);
  return zaszyfruj(zip, a[2] as Uint8List, a[3] as Uint8List);
}

void _sprawdz(List<Object> a) {
  rozpakuj(odszyfruj(a[0] as Uint8List, a[1] as Uint8List));
}

(Map<String, dynamic>, Uint8List) _odszyfruj(List<Object> a) {
  final plik = a[0] as Uint8List;
  final h = czytajNaglowek(plik);
  final k = wyprowadzKlucz(a[1] as String, h.sol, h.n, h.r, h.p);
  return rozpakuj(odszyfruj(plik, k));
}
