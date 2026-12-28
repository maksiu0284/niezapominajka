// Test na emulatorze Androida i symulatorze iPhone'a: prawdziwy Keystore/Keychain, szyfrowanie plików,
// powiadomienia, kopia, blokada i wyczyszczenie. Uruchamiaj z --dart-define=NZK_TEST=true.
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:niezapominajka/dane/natywne.dart';
import 'package:niezapominajka/dane/powiadomienia.dart';
import 'package:niezapominajka/logika/kopia_format.dart';
import 'package:niezapominajka/main.dart';
import 'package:niezapominajka/stan.dart';
import 'package:niezapominajka/ui/glowny.dart';
import 'package:path_provider/path_provider.dart';

const nazwisko = 'Fikcyjny-Testowy-Zxq';
const dokument = 'Tajny-Dokument-Zxq';

Future<void> czekaj(WidgetTester t, Finder f, {int s = 30}) async {
  for (var i = 0; i < s * 10; i++) {
    await t.pump(const Duration(milliseconds: 100));
    if (f.evaluate().isNotEmpty) return;
  }
  throw TestFailure('Nie pojawiło się: $f');
}

Future<List<String>> plikiZJawnymiDanymi() async {
  final out = <String>[];
  final katalogi = <Directory>[await getApplicationSupportDirectory(), await getTemporaryDirectory()];
  if (Platform.isAndroid) {
    katalogi.add(Directory('${(await getApplicationSupportDirectory()).parent.path}/shared_prefs'));
    katalogi.add(Directory('${(await getApplicationSupportDirectory()).parent.path}/no_backup'));
  } else {
    katalogi.add(await getApplicationDocumentsDirectory());
    katalogi.add(Directory('${(await getLibraryDirectory()).path}/Preferences'));
  }
  for (final d in katalogi) {
    if (!d.existsSync()) continue;
    for (final f in d.listSync(recursive: true).whereType<File>()) {
      try {
        final s = String.fromCharCodes(f.readAsBytesSync());
        if (s.contains(nazwisko) || s.contains(dokument) || s.startsWith('SQLite format 3')) out.add(f.path);
      } catch (_) {}
    }
  }
  return out;
}

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('pełna ścieżka: kreator, dane, szyfrowanie, powiadomienia, kopia, blokada, wyczyszczenie', (t) async {
    final stan = Stan();
    await t.pumpWidget(Aplikacja(stan: stan));
    await stan.start();
    if (stan.skonfigurowana) {
      await stan.wyczyscWszystko(); // po poprzednim przebiegu
    }
    await czekaj(t, find.text('Zacznij'));

    // --- kreator (przez interfejs)
    final pola = find.byType(TextField);
    await t.enterText(pola.at(0), 'Firma Próbna');
    await t.enterText(pola.at(2), '482915');
    await t.enterText(pola.at(3), '482915');
    await t.enterText(pola.at(4), 'Haslo-kopii-123');
    await t.enterText(pola.at(5), 'Haslo-kopii-123');
    await t.ensureVisible(find.text('Zacznij'));
    await t.tap(find.text('Zacznij'));
    await czekaj(t, find.text('Pulpit'), s: 60);
    expect(stan.odblokowana, isTrue);

    // --- dane przez usługi
    final u = stan.u;
    final (p, _) = u.zapiszObiekt('employees', null, {'first_name': 'Jan', 'last_name': nazwisko, 'phone': '111111111'});
    final kat = u.rodzaje('employees').first;
    final jutro = DateTime.now().add(const Duration(days: 3));
    final d = '${jutro.year}-${jutro.month.toString().padLeft(2, '0')}-${jutro.day.toString().padLeft(2, '0')}';
    u.zapiszTermin(null, {'module': 'employees', 'object_id': p, 'category_id': kat['id'], 'due_date': d});
    u.dodajZalacznik('umowa.pdf', Uint8List.fromList('%PDF-1.7 $dokument'.codeUnits), modul: 'employees', obiekt: p);
    await stan.zmianaTerminow();
    await t.pump(const Duration(seconds: 1));
    // nad listą mogą być ostrzeżenia (powiadomienia, bateria, kopia) – lista buduje się leniwie, więc przewijamy
    await t.scrollUntilVisible(find.textContaining(kat['name'] as String), 300,
        scrollable: find.descendant(of: find.byType(Pulpit), matching: find.byType(Scrollable)).first, maxScrolls: 30);
    expect(find.textContaining(kat['name'] as String), findsWidgets);

    // --- szyfrowanie: żaden plik aplikacji nie ma jawnych danych
    stan.baza.db.execute('PRAGMA wal_checkpoint(TRUNCATE)');
    expect(await plikiZJawnymiDanymi(), isEmpty);
    expect(await Natywne.maKluczBazy(), isTrue);

    // --- powiadomienia zaplanowane, treść bez nazwiska
    // iOS w symulatorze: zgody na powiadomienia nie da się udzielić bez dotknięcia okna systemu, a bez zgody
    // iOS nie przyjmuje planu. Wtedy sprawdzamy tylko, że brak zgody jest wykrywany (pulpit pokazuje ostrzeżenie).
    final zgoda = await Powiadomienia.wlaczone();
    debugPrint('powiadomienia: zgoda=$zgoda, zaplanowane=${await Powiadomienia.zaplanowane()}');
    if (Platform.isIOS && !zgoda) {
      debugPrint('powiadomienia: iOS bez zgody w symulatorze – planu nie da się tu sprawdzić');
    } else {
      expect(await Powiadomienia.zaplanowane(), greaterThan(0));
    }

    // --- kopia: utworzenie, zły plik, złe hasło, przywrócenie
    final kopia = await stan.utworzKopie();
    expect(String.fromCharCodes(kopia).contains(nazwisko), isFalse);
    await expectLater(stan.przywroc(kopia, 'zle-haslo-123'), throwsA(isA<BladKopii>()));
    final zmieniona = Uint8List.fromList(kopia)..[kopia.length - 5] ^= 1;
    await expectLater(stan.przywroc(zmieniona, 'Haslo-kopii-123'), throwsA(isA<BladKopii>()));
    await expectLater(stan.przywroc(Uint8List.fromList([1, 2, 3]), 'Haslo-kopii-123'), throwsA(isA<BladKopii>()));
    u.zapiszObiekt('vehicles', null, {'registration': 'TST 0001'});
    await stan.przywroc(kopia, 'Haslo-kopii-123');
    expect(stan.u.obiekty('vehicles'), isEmpty, reason: 'stan sprzed kopii');
    expect(stan.u.obiekty('employees').single['last_name'], nazwisko);
    expect(stan.u.zalaczniki(modul: 'employees', obiekt: stan.u.obiekty('employees').single['id'] as int), hasLength(1));
    expect(stan.sejf.maPin, isFalse, reason: 'po przywróceniu ustawia się nowy PIN');
    await czekaj(t, find.text('Ustaw PIN dla tego telefonu'));
    await stan.sejf.ustawPin('739164');
    stan.odblokuj();
    await t.pump(const Duration(seconds: 1));
    expect(await plikiZJawnymiDanymi(), isEmpty, reason: 'po przywróceniu nie zostały pliki tymczasowe');

    // --- blokada po wyjściu z aplikacji
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
    await t.pump(const Duration(milliseconds: 300));
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await czekaj(t, find.text('Odblokuj'));
    expect(stan.odblokowana, isFalse);

    // --- błędny PIN: rosnące opóźnienie, zapamiętane w bazie
    for (var i = 0; i < 5; i++) {
      expect(await stan.sejf.sprawdz('000000'), isFalse);
    }
    expect(stan.sejf.czekaj(), greaterThan(0));
    expect(await stan.sejf.sprawdz('739164'), isFalse, reason: 'w czasie opóźnienia nawet dobry PIN nie przechodzi');
    stan.baza.ustaw('pin_next', '0');
    expect(await stan.sejf.sprawdz('739164'), isTrue);
    stan.odblokuj();

    // --- biometria: na emulatorze/symulatorze bez zapisanych odcisków nie da się jej włączyć
    final bio = await Natywne.biometriaStan();
    debugPrint('biometria: $bio');

    // --- wyczyszczenie: dane i klucz znikają
    await stan.wyczyscWszystko();
    await czekaj(t, find.text('Zacznij'));
    expect(await Powiadomienia.zaplanowane(), 0);
    expect(File('${stan.katalogDanych}/niezapominajka.db').existsSync(), isTrue, reason: 'nowa, pusta baza');
    expect(stan.u.obiekty('employees'), isEmpty);
  }, timeout: const Timeout(Duration(minutes: 10)));
}
