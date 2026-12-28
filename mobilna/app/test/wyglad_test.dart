// Ekrany bez wychodzenia za ekran: mały i duży telefon, tablet w poziomie, duża czcionka, tryb ciemny.
// Każde przepełnienie układu (RenderFlex overflowed) kończy test błędem.
import 'dart:io';

import 'package:flutter/services.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:niezapominajka/main.dart';
import 'package:niezapominajka/stan.dart';
import 'package:niezapominajka/ui/eksport.dart';
import 'package:niezapominajka/ui/glowny.dart';
import 'package:niezapominajka/ui/karta.dart';
import 'package:niezapominajka/ui/kopia.dart';
import 'package:niezapominajka/ui/kreator.dart';
import 'package:niezapominajka/ui/o_programie.dart';
import 'package:niezapominajka/ui/termin.dart';
import 'package:niezapominajka/ui/urlopy.dart';
import 'package:niezapominajka/ui/usterki.dart';
import 'package:niezapominajka/ui/ustawienia.dart';
import 'package:niezapominajka/ui/blokada.dart';
import 'package:niezapominajka/ui/historia.dart';

void zaslepki() {
  final m = TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
  m.setMockMethodCallHandler(const MethodChannel('niezapominajka/natywne'), (c) async {
    switch (c.method) {
      case 'biometriaStan':
        return 'dostepna';
      case 'bezOszczedzania':
        return false;
    }
    return null;
  });
  m.setMockMethodCallHandler(const MethodChannel('dexterous.com/flutter/local_notifications'), (c) async {
    if (c.method == 'pendingNotificationRequests') return <Object>[];
    if (c.method == 'areNotificationsEnabled') return false;
    return null;
  });
  m.setMockMethodCallHandler(const MethodChannel('flutter_timezone'), (c) async => 'Europe/Warsaw');
}

void main() {
  late Directory dir;
  late Stan stan;
  late int prac, poj, term;

  setUpAll(() {
    TestWidgetsFlutterBinding.ensureInitialized();
    zaslepki();
    AndroidFlutterLocalNotificationsPlugin.registerWith();
    dir = Directory.systemTemp.createTempSync('nzk-wyglad');
    stan = Stan()..otworzTestowo('${dir.path}/dane', '${dir.path}/tmp', Uint8List.fromList(List.filled(32, 3)));
    final b = stan.baza;
    b.ustaw('company_name', 'Firma Testowa Bardzo Długa Nazwa Spółka z ograniczoną odpowiedzialnością');
    b.ustaw('setup_done', '1');
    b.ustaw('pin_hash', 'x');
    final u = stan.u;
    prac = u.zapiszObiekt('employees', null, {
      'first_name': 'Bartłomiej-Konstanty', 'last_name': 'Przykładowy-Fikcyjny-Długonazwisko', 'phone': '111111111',
      'email': 'test@example.invalid', 'position': 'Operator wózka widłowego i suwnicy', 'notes': 'Notatka ' * 40,
    }).$1!;
    poj = u.zapiszObiekt('vehicles', null, {'registration': 'WX 11111', 'name': 'Ciężarówka dostawcza numer siedem', 'brand_model': 'Marka Model Długi'}).$1!;
    u.zapiszObiekt('machines', null, {'name': 'Tokarka CNC z bardzo długą nazwą handlową', 'inventory_number': 'INW-1'});
    for (final (m, o) in [('employees', prac), ('vehicles', poj)]) {
      for (final k in u.rodzaje(m).take(4)) {
        u.zapiszTermin(null, {'module': m, 'object_id': o, 'category_id': k['id'], 'due_date': '2026-12-${10 + (k['id'] as int) % 18}',
          'interval_value': 12, 'interval_unit': 'months', 'title': 'Opis terminu, który jest dość długi i zawija się'});
      }
    }
    term = u.terminyOtwarte().first.id;
    final k = u.rodzaje('company').first;
    u.zapiszTermin(null, {'module': 'company', 'category_id': k['id'], 'due_date': '2027-01-20', 'amount': 1234.5, 'counterparty': 'Urząd Skarbowy'});
    u.zapiszUrlop(null, prac, 'wypoczynkowy', ['2027-07-01', '2027-07-02'], 'Wyjazd', przypomnij: true, dniPrzed: 7);
    u.zapiszLimit(prac, 2026, 26, 4, null);
    u.dodajUsterke('vehicles', poj, 'Stuki w zawieszeniu przy hamowaniu na nierównościach, trzeba sprawdzić', 123456);
    u.zapiszWpis(null, {'module': 'vehicles', 'object_id': poj, 'done_on': '2026-05-01', 'kind': 'serwis', 'meter': 120000, 'cost': 1500.0, 'description': 'Wymiana oleju i filtrów'});
    u.dodajZalacznik('zdjecie-bardzo-dlugiej-nazwy-pliku-ze-zdjeciem-usterki.png', Uint8List.fromList([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0]),
        modul: 'vehicles', obiekt: poj);
    stan.odblokowana = true;
  });

  final rozmiary = {'maly-telefon': const Size(320, 568), 'duzy-telefon': const Size(430, 932), 'tablet-poziom': const Size(1280, 800)};
  final ekrany = <String, Widget Function()>{
    'pulpit': () => const Glowny(),
    'kreator': () => const Kreator(),
    'blokada': () => const Blokada(),
    'karta-pracownika': () => KartaObiektu('employees', prac),
    'karta-pojazdu': () => KartaObiektu('vehicles', poj),
    'formularz-pracownika': () => const FormularzObiektu(modul: 'employees'),
    'formularz-terminu': () => const FormularzTerminu(modul: 'company'),
    'termin': () => SzczegolyTerminu(term),
    'wykonanie': () => WykonanieTerminu(term),
    'urlopy': () => const Urlopy(),
    'formularz-urlopu': () => const FormularzUrlopu(),
    'wpis-historii': () => FormularzWpisu('vehicles', poj),
    'usterki': () => const ListaUsterek(),
    'kopia': () => const KopiaEkran(),
    'eksport': () => const Eksport(),
    'ustawienia': () => const Ustawienia(),
    'rodzaje': () => const RodzajeTerminow(),
    'o-programie': () => const OProgramie(),
    'nowy-pin': () => const NowyPin(),
  };

  for (final r in rozmiary.entries) {
    for (final skala in [1.0, 2.0]) {
      for (final ciemny in [false, true]) {
        testWidgets('${r.key}, czcionka x$skala, ${ciemny ? 'ciemny' : 'jasny'}', (t) async {
          t.view.physicalSize = r.value * 2;
          t.view.devicePixelRatio = 2;
          t.platformDispatcher.textScaleFactorTestValue = skala;
          t.platformDispatcher.platformBrightnessTestValue = ciemny ? Brightness.dark : Brightness.light;
          addTearDown(t.view.reset);
          addTearDown(t.platformDispatcher.clearAllTestValues);
          for (final e in ekrany.entries) {
            await t.pumpWidget(Aplikacja(stan: stan, key: UniqueKey()));
            await t.pump();
            final nav = t.state<NavigatorState>(find.byType(Navigator).first);
            nav.push(MaterialPageRoute(builder: (_) => e.value()));
            await t.pump(const Duration(milliseconds: 400));
            await t.pump(const Duration(milliseconds: 400));
            expect(t.takeException(), isNull, reason: '${e.key} (${r.key}, x$skala, ciemny=$ciemny)');
            // przewiń do końca – elementy na dole też nie mogą wychodzić poza ekran
            final s = find.byType(Scrollable);
            if (s.evaluate().isNotEmpty) {
              await t.drag(s.first, const Offset(0, -3000), warnIfMissed: false);
              await t.pump(const Duration(milliseconds: 300));
              expect(t.takeException(), isNull, reason: '${e.key} po przewinięciu');
            }
          }
          await t.pumpWidget(const SizedBox());
        });
      }
    }
  }
}
