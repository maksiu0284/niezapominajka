// Przywracanie kopii w trudnych warunkach: przerwany zapis, brak miejsca, uszkodzona i podmieniona kopia.
// Prawdziwa zaszyfrowana baza i prawdziwy format .nzk; kanały systemowe zastąpione zaślepkami.
import 'dart:io';

import 'package:flutter/services.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:niezapominajka/dane/baza.dart';
import 'package:niezapominajka/logika/kopia_format.dart';
import 'package:niezapominajka/stan.dart';

void zaslepki() {
  final m = TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
  m.setMockMethodCallHandler(const MethodChannel('niezapominajka/natywne'), (c) async => null);
  m.setMockMethodCallHandler(const MethodChannel('dexterous.com/flutter/local_notifications'), (c) async {
    if (c.method == 'pendingNotificationRequests') return <Object>[];
    return null;
  });
  m.setMockMethodCallHandler(const MethodChannel('flutter_timezone'), (c) async => 'Europe/Warsaw');
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  late Directory dir;
  late Stan stan;
  late Uint8List kopia;
  final klucz = Uint8List.fromList(List.filled(32, 9));
  String dane() => '${dir.path}/dane';

  Stan otworz() => Stan()..otworzTestowo('${dir.path}/dane', '${dir.path}/tmp', klucz);
  List<String> nazwiska(Stan s) => [for (final r in s.u.obiekty('employees')) r['last_name'] as String];

  setUpAll(() {
    zaslepki();
    AndroidFlutterLocalNotificationsPlugin.registerWith();
  });

  setUp(() async {
    dir = Directory.systemTemp.createTempSync('nzk-przywracanie');
    stan = otworz();
    await stan.zakonczKreator(firma: 'Firma Próbna', wlasciciel: 'Jan Testowy', pin: '482915', hasloKopii: 'Haslo-kopii-123');
    stan.u.zapiszObiekt('employees', null, {'first_name': 'Jan', 'last_name': 'Wkopii', 'phone': '111111111'});
    kopia = await stan.utworzKopie();
    // zmiana po kopii – po nieudanym przywróceniu ma zostać, po udanym zniknąć
    stan.u.zapiszObiekt('employees', null, {'first_name': 'Ewa', 'last_name': 'Pokopii', 'phone': '111111112'});
  });

  tearDown(() {
    try {
      stan.baza.zamknij();
    } catch (_) {}
    dir.deleteSync(recursive: true);
  });

  void obecneDaneNietkniete(Stan s) {
    expect(nazwiska(s), containsAll(['Wkopii', 'Pokopii']));
    expect(s.sejf.maPin, isTrue, reason: 'PIN bez zmian');
    expect(File('${dane()}/${Baza.nazwaPliku}${Stan.koncowkaNowej}').existsSync(), isFalse, reason: 'bez pozostałości');
  }

  test('udane przywrócenie: stan z kopii, PIN do ustawienia, najwyżej 3 kopie lokalne', () async {
    for (var i = 0; i < 4; i++) {
      await stan.przywroc(kopia, 'Haslo-kopii-123');
    }
    expect(nazwiska(stan), ['Wkopii']);
    expect(stan.sejf.maPin, isFalse);
    expect(Directory('${dane()}/kopie-lokalne').listSync(), hasLength(3));
    expect(File('${dane()}/${Baza.nazwaPliku}${Stan.koncowkaNowej}').existsSync(), isFalse);
  });

  test('uszkodzona, obcięta, podmieniona kopia i złe hasło: obecne dane zostają', () async {
    final obciete = [
      kopia.sublist(0, kopia.length ~/ 2), // przerwany zapis kopii (np. wyjęty pendrive)
      kopia.sublist(0, kopia.length - 1),
      kopia.sublist(0, 40),
      Uint8List(0),
    ];
    for (final k in obciete) {
      await expectLater(stan.przywroc(k, 'Haslo-kopii-123'), throwsA(isA<BladKopii>()));
    }
    for (final poz in [20, 60, kopia.length ~/ 2, kopia.length - 3]) {
      final z = Uint8List.fromList(kopia)..[poz] ^= 0x40;
      await expectLater(stan.przywroc(z, 'Haslo-kopii-123'), throwsA(isA<BladKopii>()));
    }
    await expectLater(stan.przywroc(kopia, 'zle-haslo-kopii'), throwsA(isA<BladKopii>()));
    obecneDaneNietkniete(stan);
  });

  test('brak miejsca przy zapisie nowej bazy: błąd, obecne dane zostają', () async {
    // Zapis nowej bazy kończy się błędem systemu plików – tak samo jak przy zapełnionej pamięci.
    Directory('${dane()}/${Baza.nazwaPliku}${Stan.koncowkaNowej}').createSync();
    await expectLater(stan.przywroc(kopia, 'Haslo-kopii-123'), throwsA(isA<FileSystemException>()));
    Directory('${dane()}/${Baza.nazwaPliku}${Stan.koncowkaNowej}').deleteSync();
    obecneDaneNietkniete(stan);
  });

  test('przerwane przywracanie (wyłączony telefon): po starcie stara baza, pozostałość usunięta', () async {
    // stan w chwili przerwania: nowa baza częściowo zapisana obok obecnej
    File('${dane()}/${Baza.nazwaPliku}${Stan.koncowkaNowej}').writeAsBytesSync(kopia.sublist(0, 5000));
    stan.baza.zamknij();
    stan = otworz();
    obecneDaneNietkniete(stan);
  });

  test('przerwanie tuż po podmianie: nowa baza bez starego PIN-u', () async {
    await stan.przywroc(kopia, 'Haslo-kopii-123');
    stan.baza.zamknij();
    stan = otworz();
    expect(nazwiska(stan), ['Wkopii']);
    expect(stan.sejf.maPin, isFalse, reason: 'PIN z kopii nie obowiązuje na tym telefonie');
    expect(stan.baza.ustawienie('pin_hash'), isEmpty);
  });
}
