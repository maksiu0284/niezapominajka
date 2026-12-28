// Eksport do Excela (.xlsx) albo CSV, zapisywany w miejscu wybranym przez użytkownika.

import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../dane/uslugi.dart';
import '../logika/daty.dart';
import '../logika/eksport.dart';
import '../logika/konfiguracja.dart';
import 'motyw.dart';
import 'wspolne.dart';

class Eksport extends StatefulWidget {
  const Eksport({super.key});
  @override
  State<Eksport> createState() => _EksportState();
}

class _EksportState extends State<Eksport> {
  final Set<String> _co = {'terms', 'employees', 'vehicles', 'machines', 'leaves', 'history'};
  bool _poufne = false;

  List<(String, List<String>, List<List<Object?>>)> _arkusze(Uslugi u) {
    final out = <(String, List<String>, List<List<Object?>>)>[];
    if (_co.contains('terms')) {
      final t = u.wzbogac(u.b.lista('SELECT * FROM terms ORDER BY status DESC, due_date'));
      out.add((
        'Terminy',
        ['Moduł', 'Dotyczy', 'Rodzaj', 'Opis', 'Termin', 'Status', 'Powtarzanie', 'Wykonano', 'Kwota', 'Dokument', 'Uwagi'],
        [
          for (final x in t)
            [
              moduly[x.modul]!.etykieta, x.nazwaObiektu, x.r['category'], x.r['title'], formatDaty(x.termin), //
              etykietyStatusu[x.statusKlucz],
              x.cykliczny ? 'co ${x.r['interval_value']} ${jednostki[x.r['interval_unit']]}' : '',
              x.r['done_date'] == null ? '' : formatDaty(x.r['done_date']), x.r['amount'], x.r['document_number'], x.r['notes'],
            ]
        ]
      ));
    }
    for (final m in modulyZObiektami) {
      if (!_co.contains(m)) continue;
      final pola = moduly[m]!.pola.where((p) => _poufne || p.nazwa != 'private_notes').toList();
      final prac = u.mapaObiektow('employees');
      out.add((
        moduly[m]!.etykieta,
        [for (final p in pola) p.etykieta],
        [
          for (final r in u.obiekty(m))
            [
              for (final p in pola)
                switch (p.typ) {
                  'date' => r[p.nazwa] == null ? '' : formatDaty(r[p.nazwa]),
                  'employee' => r[p.nazwa] == null ? '' : nazwaObiektu('employees', prac[r[p.nazwa]]),
                  _ => r[p.nazwa],
                }
            ]
        ]
      ));
    }
    if (_co.contains('leaves')) {
      out.add((
        'Urlopy',
        ['Pracownik', 'Rodzaj', 'Dni', 'Liczba dni', 'Notatka'],
        [
          for (final w in u.urlopy())
            [
              '${w['first_name']} ${w['last_name']}', rodzajeUrlopow[w['kind']]?.etykieta ?? w['kind'], w['when'], //
              (w['days'] as List).length, w['note'],
            ]
        ]
      ));
    }
    if (_co.contains('history')) {
      final rows = <List<Object?>>[];
      for (final m in modulyHistorii) {
        final mapa = u.mapaObiektow(m);
        final rodz = u.rodzajeWpisow(m);
        for (final h in u.b.lista('SELECT * FROM service_history WHERE module=? ORDER BY object_id, done_on DESC', [m])) {
          rows.add([
            moduly[m]!.pojedynczo, nazwaObiektu(m, mapa[h['object_id']]), formatDaty(h['done_on']), rodz[h['kind']] ?? h['kind'], //
            h['description'], h['meter'], h['contractor'], h['cost'], h['invoice'], wynikiHistorii[h['result']] ?? '',
          ]);
        }
      }
      out.add(('Historia serwisowa', ['Co', 'Nazwa', 'Data', 'Rodzaj', 'Opis', 'Licznik', 'Wykonawca', 'Koszt', 'Faktura', 'Wynik'], rows));
    }
    return out;
  }

  Future<void> _zapisz(bool xlsx) async {
    final s = context.stan;
    final ark = _arkusze(s.u);
    if (ark.isEmpty) {
      komunikat(context, 'Zaznacz, co wyeksportować.');
      return;
    }
    final t = dzisiaj();
    final data = iso(t).replaceAll('-', '');
    Uint8List bajty;
    String nazwa;
    String mime;
    if (xlsx) {
      bajty = doXlsx(ark);
      nazwa = 'niezapominajka-$data.xlsx';
      mime = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
    } else {
      if (ark.length > 1) {
        komunikat(context, 'CSV mieści jedną tabelę – zaznacz jedną pozycję albo wybierz Excel.');
        return;
      }
      bajty = doCsv(ark.first.$2, ark.first.$3);
      nazwa = 'niezapominajka-${ark.first.$1.toLowerCase().replaceAll(' ', '-')}-$data.csv';
      mime = 'text/csv';
    }
    s.zewnetrznaOd = DateTime.now();
    final uri = await FilePicker.saveFile(fileName: nazwa, bytes: bajty, mimeType: mime);
    if (uri != null && mounted) komunikat(context, 'Zapisano $nazwa.');
  }

  @override
  Widget build(BuildContext context) {
    final opcje = {
      'terms': 'Terminy',
      'employees': 'Pracownicy',
      'vehicles': 'Pojazdy',
      'machines': 'Maszyny',
      'leaves': 'Urlopy',
      'history': 'Historia serwisowa',
    };
    return Scaffold(
      appBar: AppBar(title: const Text('Eksport')),
      body: Formularz(dzieci: [
        Text('Plik eksportu nie jest zaszyfrowany. Zapisz go w bezpiecznym miejscu i usuń, gdy przestanie być potrzebny. '
            'Do przenoszenia danych służy kopia zapasowa.',
            style: TextStyle(color: context.kolory.tekst2)),
        for (final e in opcje.entries)
          CheckboxListTile(
            value: _co.contains(e.key),
            contentPadding: EdgeInsets.zero,
            title: Text(e.value),
            onChanged: (v) => setState(() => v == true ? _co.add(e.key) : _co.remove(e.key)),
          ),
        SwitchListTile(
            value: _poufne,
            contentPadding: EdgeInsets.zero,
            title: const Text('Dołącz notatki poufne pracowników'),
            onChanged: (v) => setState(() => _poufne = v)),
        FilledButton.icon(onPressed: () => _zapisz(true), icon: const Icon(Icons.grid_on), label: const Text('Zapisz jako Excel (.xlsx)')),
        OutlinedButton.icon(onPressed: () => _zapisz(false), icon: const Icon(Icons.text_snippet_outlined), label: const Text('Zapisz jako CSV')),
      ]),
    );
  }
}
