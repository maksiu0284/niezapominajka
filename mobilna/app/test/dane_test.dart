// Baza, terminy, urlopy, kopie i plan powiadomień – na prawdziwej zaszyfrowanej bazie (SQLite3 Multiple Ciphers).
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:niezapominajka/dane/baza.dart';
import 'package:niezapominajka/dane/uslugi.dart';
import 'package:niezapominajka/logika/daty.dart';
import 'package:niezapominajka/logika/eksport.dart';
import 'package:niezapominajka/logika/kopia_format.dart';
import 'package:niezapominajka/logika/plan_powiadomien.dart';
import 'package:niezapominajka/logika/pliki.dart';
import 'package:sqlite3/sqlite3.dart';

Uint8List klucz(int z) => Uint8List.fromList(List.filled(32, z));

void main() {
  late Directory dir;
  late Baza b;
  late Uslugi u;
  setUp(() {
    dir = Directory.systemTemp.createTempSync('nzk-test');
    b = Baza.otworz(dir.path, klucz(7));
    u = Uslugi(b);
  });
  tearDown(() {
    try {
      b.zamknij();
    } catch (_) {}
    dir.deleteSync(recursive: true);
  });

  test('plik bazy jest zaszyfrowany, zły klucz nie otwiera', () {
    final (id, e) = u.zapiszObiekt('employees', null, {'first_name': 'Jan', 'last_name': 'Testowy-Fikcyjny', 'phone': '111111111'});
    expect(e, isEmpty);
    u.dodajZalacznik('umowa.pdf', Uint8List.fromList('%PDF-1.7 Tajny-Dokument'.codeUnits), modul: 'employees', obiekt: id);
    b.db.execute('PRAGMA wal_checkpoint(TRUNCATE)');
    b.zamknij();
    for (final f in dir.listSync(recursive: true).whereType<File>()) {
      final s = String.fromCharCodes(f.readAsBytesSync());
      expect(s.contains('Testowy-Fikcyjny'), isFalse, reason: f.path);
      expect(s.contains('Tajny-Dokument'), isFalse, reason: f.path);
      expect(s.startsWith('SQLite format 3'), isFalse, reason: f.path);
    }
    expect(() => Baza.otworz(dir.path, klucz(8)), throwsA(isA<SqliteException>()));
    b = Baza.otworz(dir.path, klucz(7));
    expect(Uslugi(b).obiekty('employees').single['last_name'], 'Testowy-Fikcyjny');
  });

  test('walidacja obiektów: wymagane pola, unikalna rejestracja', () {
    expect(u.zapiszObiekt('employees', null, {'first_name': ''}).$2, isNotEmpty);
    expect(u.zapiszObiekt('vehicles', null, {'registration': 'wx 11111'}).$2, isEmpty);
    final (_, e) = u.zapiszObiekt('vehicles', null, {'registration': 'WX 11111'});
    expect(e.single, contains('jest już'));
    expect(u.obiekty('vehicles').single['registration'], 'WX 11111');
  });

  test('termin cykliczny: wykonanie planuje kolejny, historia serwisowa', () {
    final (v, _) = u.zapiszObiekt('vehicles', null, {'registration': 'TST 0001'});
    final kat = u.rodzaje('vehicles').firstWhere((r) => r['name'] == 'Przegląd techniczny');
    final (tid, e) = u.zapiszTermin(null, {
      'module': 'vehicles', 'object_id': v, 'category_id': kat['id'], 'due_date': '2026-01-31',
      'interval_value': 12, 'interval_unit': 'months'
    });
    expect(e, isEmpty);
    final t = u.termin(tid!)!;
    expect(t.cykliczny, isTrue);
    final nast = u.nastepnaData(t, parsujDate('2026-02-10')!);
    expect(iso(nast!), '2027-02-10');
    final nowy = u.wykonany(tid, '2026-02-10', 'ok', kolejny: iso(nast), historia: {'kind': 'przeglad', 'meter': 120000});
    expect(nowy, isNotNull);
    expect(u.wykonany(tid, '2026-02-10', 'drugi raz'), isNull, reason: 'podwójne zapisanie');
    expect(u.termin(nowy!)!.termin, '2027-02-10');
    expect(u.historia('vehicles', v!).single['meter'], 120000);
    expect(u.ostrzezenieLicznika('vehicles', v, null, '2026-03-01', 100), contains('niższy'));
    // usunięcie terminu zostawia wpis w historii
    u.usunTermin(tid);
    expect(u.historia('vehicles', v), hasLength(1));
  });

  test('sprawy firmy: kolejny termin od daty terminu', () {
    final kat = u.rodzaje('company').firstWhere((r) => r['name'] == 'ZUS');
    final (tid, _) = u.zapiszTermin(null, {'module': 'company', 'category_id': kat['id'], 'due_date': '2026-01-20', 'interval_value': 1, 'interval_unit': 'months'});
    expect(iso(u.nastepnaData(u.termin(tid!)!, parsujDate('2026-01-25')!)!), '2026-02-20');
  });

  test('urlopy: kolizja dni, przypomnienie jako termin, licznik', () {
    final (p, _) = u.zapiszObiekt('employees', null, {'first_name': 'Anna', 'last_name': 'Próbna'});
    final rok = dzisiaj().year + 1;
    u.zapiszLimit(p!, rok, 26, 4, null);
    final dni = ['$rok-07-01', '$rok-07-02', '$rok-07-03'];
    expect(u.zapiszUrlop(null, p, 'wypoczynkowy', dni, null, przypomnij: true, dniPrzed: 5), isEmpty);
    expect(u.zapiszUrlop(null, p, 'na_zadanie', ['$rok-07-02'], null).single, contains('ma już wpis'));
    final l = u.licznikUrlopow(p, rok);
    expect(l.zaplanowane, 3);
    expect(l.pozostalo, 23);
    final t = u.terminyOtwarte().where((t) => t.r['category'] == 'Zaplanowany urlop').single;
    expect(t.termin, dni.first);
    expect(t.r['remind_days'], 5);
    u.usunUrlop(u.urlopy(pracownik: p).single['id'] as int);
    expect(u.terminyOtwarte().where((t) => t.r['category'] == 'Zaplanowany urlop'), isEmpty);
  });

  test('załączniki: zawartość musi pasować do rozszerzenia', () {
    expect(() => u.dodajZalacznik('wirus.pdf', Uint8List.fromList('MZ....'.codeUnits), modul: 'company'), throwsA(isA<PlikOdrzucony>()));
    expect(() => u.dodajZalacznik('strona.html', Uint8List.fromList('<html>'.codeUnits), modul: 'company'), throwsA(isA<PlikOdrzucony>()));
    expect(() => u.dodajZalacznik('../../x.pdf', Uint8List.fromList('%PDF-1'.codeUnits), modul: 'company'), returnsNormally);
    expect(u.zalaczniki(modul: 'company').single['original_name'], 'x.pdf');
  });

  test('kopia: migawka bez jawnych danych, pakowanie, sprawdzenie, podmiana wykrywana', () {
    u.zapiszObiekt('employees', null, {'first_name': 'Ewa', 'last_name': 'Kopiowa'});
    final kk = losoweBajty(32);
    final db = b.migawka('${dir.path}/tmp', klucz(7), kk);
    expect(String.fromCharCodes(db).contains('Kopiowa'), isFalse);
    expect(Directory('${dir.path}/tmp').listSync(), isEmpty, reason: 'plik tymczasowy usunięty');
    final zip = spakuj({'program': programKopii, 'format': formatKopii, 'schema': 1, 'db_sha256': sha256Hex(db), 'db_key': hex(kk)}, db);
    final sol = losoweBajty(16);
    final k = wyprowadzKlucz('Haslo-kopii-test', sol, 1024, 8, 1);
    final plik = zaszyfruj(zip, k, sol, par: [1024, 8, 1]);
    final (man, baza) = rozpakuj(odszyfruj(plik, k));
    expect(man['db_key'], hex(kk));
    final p = '${dir.path}/odtw.db';
    File(p).writeAsBytesSync(baza);
    final o = Baza.otworzPlik(p, kk);
    expect(o.select('SELECT last_name FROM employees').single['last_name'], 'Kopiowa');
    o.close();
    // podmieniona baza w środku (inna suma kontrolna)
    final zly = spakuj({'program': programKopii, 'format': formatKopii, 'db_sha256': sha256Hex(db)}, Uint8List.fromList([...db]..[100] ^= 1));
    expect(() => rozpakuj(zly), throwsA(isA<BladKopii>()));
    // obcy ZIP (np. kopia z komputera)
    expect(() => rozpakuj(Uint8List.fromList([80, 75, 5, 6, ...List.filled(18, 0)])), throwsA(isA<BladKopii>()));
  });

  test('plan powiadomień: dni zdarzeń, limit, treść bez szczegółów', () {
    final od = parsujDate('2026-12-29')!;
    final plan = planuj([
      TerminDoPlanu(parsujDate('2027-01-28')!, null), // przypomnienie 30 dni wcześniej = 29.12
      TerminDoPlanu(parsujDate('2026-12-20')!, 10), // po terminie: co 7 dni od 20.12 → 03.01, 10.01…
    ], od: od, domyslnie: 30, pilne: 7, powtorz: 7);
    final dni = plan.map((p) => iso(p.dzien)).toList();
    expect(dni.first, '2026-12-29');
    expect(dni, containsAll(['2027-01-03', '2027-01-21', '2027-01-28']));
    expect(dni, isNot(contains('2026-12-27')));
    for (final p in plan) {
      expect(p.tresc, isNot(contains('2027')));
    }
    final duzo = planuj([for (var i = 0; i < 200; i++) TerminDoPlanu(od.add(Duration(days: i)), 1)], od: od);
    expect(duzo.length, lessThanOrEqualTo(60));
  });

  test('eksport: formuły zabezpieczone, xlsx to poprawny ZIP', () {
    final csv = String.fromCharCodes(doCsv(['a'], [
      ['=1+1'],
      ['@x'],
      [12]
    ]));
    expect(csv, contains("'=1+1"));
    expect(csv, contains("'@x"));
    final x = doXlsx([('Terminy', ['a', 'b'], [['=SUM(A1)', 5]])]);
    expect(x.sublist(0, 2), [0x50, 0x4b]);
  });

  test('nowsza baza nie jest zmieniana', () {
    b.db.execute('PRAGMA user_version = 99');
    b.zamknij();
    expect(() => Baza.otworz(dir.path, klucz(7)), throwsA(isA<NowszaBaza>()));
  });
}
