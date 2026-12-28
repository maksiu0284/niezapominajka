// Urlopy: święta ustawowe i liczniki – te same zasady co w wersji na komputer (app/leave.py).
//
// - liczą się tylko dni zaznaczone w kalendarzu, zawsze całe,
// - dzień do dziś włącznie = wykorzystany, późniejszy = zaplanowany; oba zmniejszają pozostałą pulę,
// - urlop na żądanie zmniejsza i własny limit, i pulę ogólną,
// - niewykorzystane dni przechodzą na kolejny rok jako zaległe (można wpisać własną liczbę).

import 'daty.dart';
import 'konfiguracja.dart';

const List<String> miesiace = [
  '', 'styczeń', 'luty', 'marzec', 'kwiecień', 'maj', 'czerwiec', 'lipiec', 'sierpień', 'wrzesień', //
  'październik', 'listopad', 'grudzień'
];

/// Niedziela wielkanocna (algorytm Meeusa/Jonesa/Butchera).
DateTime wielkanoc(int rok) {
  final a = rok % 19, b = rok ~/ 100, c = rok % 100;
  final d = b ~/ 4, e = b % 4;
  final f = (b + 8) ~/ 25;
  final g = (b - f + 1) ~/ 3;
  final h = (19 * a + b - d - g + 15) % 30;
  final i = c ~/ 4, k = c % 4;
  final m = (32 + 2 * e + 2 * i - h - k) % 7;
  final n = (a + 11 * h + 22 * m) ~/ 451;
  final x = h + m - 7 * n + 114;
  return DateTime.utc(rok, x ~/ 31, x % 31 + 1);
}

/// Święta ustawowe: {„2026-12-25”: „Boże Narodzenie”}.
Map<String, String> swieta(int rok) {
  final e = wielkanoc(rok);
  final out = <DateTime, String>{
    dzien(rok, 1, 1): 'Nowy Rok',
    dzien(rok, 1, 6): 'Święto Trzech Króli',
    e: 'Wielkanoc',
    e.add(const Duration(days: 1)): 'Poniedziałek Wielkanocny',
    dzien(rok, 5, 1): 'Święto Pracy',
    dzien(rok, 5, 3): 'Święto Konstytucji 3 Maja',
    e.add(const Duration(days: 49)): 'Zesłanie Ducha Świętego',
    e.add(const Duration(days: 60)): 'Boże Ciało',
    dzien(rok, 8, 15): 'Wniebowzięcie NMP',
    dzien(rok, 11, 1): 'Wszystkich Świętych',
    dzien(rok, 11, 11): 'Święto Niepodległości',
    dzien(rok, 12, 25): 'Boże Narodzenie',
    dzien(rok, 12, 26): 'Drugi dzień Bożego Narodzenia',
  };
  if (rok >= 2025) out[dzien(rok, 12, 24)] = 'Wigilia';
  final klucze = out.keys.toList()..sort();
  return {for (final d in klucze) iso(d): out[d]!};
}

bool dzienWolny(DateTime d) => d.weekday >= 6 || swieta(d.year).containsKey(iso(d));

/// Dni z zakresu; z pominięciem sobót, niedziel i świąt, gdy [tylkoRobocze].
List<String> dniZakresu(DateTime od, DateTime doo, {bool tylkoRobocze = true}) {
  final out = <String>[];
  for (var d = od; !d.isAfter(doo); d = d.add(const Duration(days: 1))) {
    if (!tylkoRobocze || !dzienWolny(d)) out.add(iso(d));
    if (out.length > 400) break;
  }
  return out;
}

/// Ciągłe okresy z listy dat ISO.
List<(DateTime, DateTime)> okresy(Iterable<String> dni) {
  final lista = dni.map((e) => parsujDate(e)!).toList()..sort();
  final out = <List<DateTime>>[];
  for (final d in lista) {
    if (out.isNotEmpty && roznicaDni(d, out.last[1]) == 1) {
      out.last[1] = d;
    } else {
      out.add([d, d]);
    }
  }
  return [for (final r in out) (r[0], r[1])];
}

/// „21.12.2026–23.12.2026, 28.12.2026”.
String opisDni(Iterable<String> dni) => okresy(dni)
    .map((r) => r.$1 == r.$2 ? formatDaty(r.$1) : '${formatDaty(r.$1)}–${formatDaty(r.$2)}')
    .join(', ');

class LimitRoku {
  final int rok;
  final int dni;
  final int naZadanie;
  final int? zalegle; // null = liczone automatycznie
  const LimitRoku(this.rok, this.dni, this.naZadanie, this.zalegle);
}

class Licznik {
  final int rok;
  final bool ustawiony;
  final int dni, zalegle, zalegleAuto, razem, wykorzystane, zaplanowane, pozostalo;
  final bool zalegleReczne;
  final int zalegleZostalo, biezaceZostalo;
  final int naZadanie, naZadanieWykorzystane, naZadanieZostalo;
  final bool naZadaniePonad;
  final Map<String, int> inne;
  const Licznik({
    required this.rok,
    required this.ustawiony,
    required this.dni,
    required this.zalegle,
    required this.zalegleAuto,
    required this.zalegleReczne,
    required this.razem,
    required this.wykorzystane,
    required this.zaplanowane,
    required this.pozostalo,
    required this.zalegleZostalo,
    required this.biezaceZostalo,
    required this.naZadanie,
    required this.naZadanieWykorzystane,
    required this.naZadanieZostalo,
    required this.naZadaniePonad,
    required this.inne,
  });

  Map<String, Object> doMapy() => {
        'year': rok, 'is_set': ustawiony, 'days': dni, 'carry': zalegle, 'carry_auto': zalegleAuto, //
        'carry_manual': zalegleReczne, 'total': razem, 'used': wykorzystane, 'planned': zaplanowane,
        'left': pozostalo, 'carry_left': zalegleZostalo, 'current_left': biezaceZostalo,
        'on_demand': naZadanie, 'on_demand_used': naZadanieWykorzystane, 'on_demand_left': naZadanieZostalo,
        'on_demand_over': naZadaniePonad, 'other': inne,
      };
}

/// Liczniki pracownika w roku [rok].
/// [limity] – wiersze leave_limits pracownika, [dniUrlopow] – (dzień ISO, rodzaj) wszystkich jego wpisów.
Licznik licznikUrlopu(int rok, Map<int, LimitRoku> limity, List<(String, String)> dniUrlopow,
    {bool najpierwZalegle = true, DateTime? dzis}) {
  final today = iso(dzis ?? dzisiaj());
  final zLimitem = [for (final e in rodzajeUrlopow.entries) if (e.value.limit) e.key];
  final uzyteWRoku = <int, int>{};
  final cnt = <(String, int), int>{}; // (rodzaj, zaplanowany 0/1) w roku [rok]
  for (final (d, rodzaj) in dniUrlopow) {
    final r = int.parse(d.substring(0, 4));
    if (zLimitem.contains(rodzaj)) uzyteWRoku[r] = (uzyteWRoku[r] ?? 0) + 1;
    if (r == rok) {
      final k = (rodzaj, d.compareTo(today) > 0 ? 1 : 0);
      cnt[k] = (cnt[k] ?? 0) + 1;
    }
  }
  var auto = 0;
  if (limity.isNotEmpty) {
    final pierwszy = limity.keys.reduce((a, b) => a < b ? a : b);
    for (var y = pierwszy; y < rok; y++) {
      final row = limity[y];
      final carry = row?.zalegle ?? auto;
      final v = carry + (row?.dni ?? 0) - (uzyteWRoku[y] ?? 0);
      auto = v > 0 ? v : 0;
    }
  }
  final row = limity[rok];
  final reczne = row != null && row.zalegle != null;
  final carry = reczne ? row.zalegle! : auto;
  final days = row?.dni ?? 0;
  final odLimit = row?.naZadanie ?? 0;
  final taken = zLimitem.fold<int>(0, (s, k) => s + (cnt[(k, 0)] ?? 0));
  final planned = zLimitem.fold<int>(0, (s, k) => s + (cnt[(k, 1)] ?? 0));
  final odUsed = (cnt[('na_zadanie', 0)] ?? 0) + (cnt[('na_zadanie', 1)] ?? 0);
  final total = taken + planned;
  int mn(int a, int b) => a < b ? a : b;
  int mx(int a, int b) => a > b ? a : b;
  final carryUsed = najpierwZalegle ? mn(total, carry) : mn(mx(0, total - days), carry);
  final left = days + carry - total;
  return Licznik(
    rok: rok,
    ustawiony: row != null,
    dni: days,
    zalegle: carry,
    zalegleAuto: auto,
    zalegleReczne: reczne,
    razem: days + carry,
    wykorzystane: taken,
    zaplanowane: planned,
    pozostalo: left,
    zalegleZostalo: carry - carryUsed,
    biezaceZostalo: days - (total - carryUsed),
    naZadanie: odLimit,
    naZadanieWykorzystane: odUsed,
    naZadanieZostalo: mx(0, mn(odLimit - odUsed, left)),
    naZadaniePonad: odUsed > odLimit,
    inne: {
      for (final e in rodzajeUrlopow.entries)
        if (!e.value.limit) e.key: (cnt[(e.key, 0)] ?? 0) + (cnt[(e.key, 1)] ?? 0)
    },
  );
}
