// Te same dane wejściowe dają te same wyniki co wersja na komputer (wektory z narzedzia/wektory_z_komputera.py).
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:niezapominajka/logika/daty.dart';
import 'package:niezapominajka/logika/konfiguracja.dart';
import 'package:niezapominajka/logika/pliki.dart';
import 'package:niezapominajka/logika/urlopy.dart';

void main() {
  final w = jsonDecode(File('test/dane/wektory.json').readAsStringSync()) as Map<String, dynamic>;

  test('okresy: miesiące, lata przestępne, dni (${(w['okresy'] as List).length} przypadków)', () {
    for (final c in w['okresy'] as List) {
      final r = dodajOkres(parsujDate(c[0] as String), c[1] as int, c[2] as String);
      expect(r == null ? null : iso(r), c[3], reason: '$c');
    }
  });

  test('statusy terminów', () {
    final dzis = parsujDate(w['statusy_dzis'] as String)!;
    for (final c in w['statusy'] as List) {
      final t = c[0] as Map, s = c[1] as Map;
      final r = statusTerminu(
          status: t['status'] as String,
          dueDate: t['due_date'] as String,
          remindDays: t['remind_days'] as int?,
          domyslneDni: int.parse(s['remind_days'] as String),
          pilneDni: int.parse(s['urgent_days'] as String),
          dzis: dzis);
      expect(r, c[2], reason: '$c');
    }
    for (final c in w['ile_zostalo'] as List) {
      expect(ileZostalo(c[0] as int?), c[1]);
    }
  });

  test('święta ustawowe 2000–2100', () {
    (w['swieta'] as Map).forEach((rok, sw) {
      expect(swieta(int.parse(rok)), Map<String, String>.from(sw as Map), reason: rok);
    });
  });

  test('liczniki urlopów (${(w['urlopy'] as List).length} scenariuszy)', () {
    final dzis = parsujDate(w['urlopy_dzis'] as String)!;
    for (final s in w['urlopy'] as List) {
      final lim = <int, LimitRoku>{
        for (final e in (s['limity'] as Map).entries)
          int.parse(e.key): LimitRoku(int.parse(e.key), (e.value as List)[0] as int, (e.value as List)[1] as int, (e.value as List)[2] as int?)
      };
      final dni = [for (final d in s['dni'] as List) (d[0] as String, d[1] as String)];
      final r = licznikUrlopu(s['rok'] as int, lim, dni, najpierwZalegle: s['najpierw_zalegle'] as bool, dzis: dzis).doMapy();
      expect(r, Map<String, Object>.from(s['wynik'] as Map), reason: jsonEncode(s));
    }
  });

  test('opis dni urlopu', () {
    for (final c in w['opis_dni'] as List) {
      expect(opisDni((c[0] as List).cast<String>()), c[1]);
    }
  });

  test('podpowiedź rodzaju wpisu w historii', () {
    for (final c in w['podpowiedz'] as List) {
      final (k, chce) = podpowiedzHistorii(c[0] as String, rodzajeHistorii.keys);
      expect([k, chce], c[1], reason: c[0] as String);
    }
  });

  test('sprawdzanie plików po zawartości', () {
    for (final c in w['pliki'] as List) {
      final dane = Uint8List.fromList((c[1] as List).cast<int>());
      String? mime;
      try {
        mime = sprawdzPlik(c[0] as String, dane);
      } on PlikOdrzucony {
        mime = null;
      }
      final oczek = (c[2] as String?)?.split(';').first;
      expect(mime, oczek, reason: c[0] as String);
    }
  });

  test('numery telefonów do SMS', () {
    for (final c in w['telefony'] as List) {
      expect(normalizujTelefon(c[0] as String), c[1]);
    }
  });
}
