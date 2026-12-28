// Plan powiadomień w telefonie: jedno powiadomienie dziennie w dniu, w którym coś się zmienia:
// początek przypominania, wejście w „Pilne”, dzień terminu i co [powtorz] dni po terminie.
// Treść nigdy nie zawiera nazwisk ani szczegółów – tylko liczbę spraw (bezpieczne na zablokowanym ekranie
// i w pamięci systemu, gdzie zaplanowane powiadomienia są przechowywane jawnie).

import 'daty.dart';

class TerminDoPlanu {
  final DateTime termin;
  final int? przypomnij; // dni wcześniej; null = domyślnie
  const TerminDoPlanu(this.termin, this.przypomnij);
}

class Powiadomienie {
  final DateTime dzien;
  final int liczba;
  const Powiadomienie(this.dzien, this.liczba);
  String get tytul => 'Niezapominajka';
  String get tresc => liczba == 1
      ? '1 sprawa wymaga uwagi. Otwórz aplikację, aby zobaczyć szczegóły.'
      : '$liczba ${_sprawy(liczba)} wymaga uwagi. Otwórz aplikację, aby zobaczyć szczegóły.';
}

String _sprawy(int n) {
  final r10 = n % 10, r100 = n % 100;
  if (r10 >= 2 && r10 <= 4 && (r100 < 12 || r100 > 14)) return 'sprawy';
  return 'spraw';
}

/// Dni powiadomień od [od] (włącznie) przez [dni] dni, najwyżej [max] pozycji (iPhone pozwala na 64).
List<Powiadomienie> planuj(List<TerminDoPlanu> terminy,
    {required DateTime od, int dni = 60, int max = 60, int domyslnie = 30, int pilne = 7, int powtorz = 7}) {
  final koniec = od.add(Duration(days: dni));
  final licz = <DateTime, int>{};
  void dodaj(DateTime d) {
    if (d.isBefore(od) || !d.isBefore(koniec)) return;
    licz[d] = (licz[d] ?? 0) + 1;
  }

  for (final t in terminy) {
    final przyp = t.przypomnij ?? domyslnie;
    final zdarzenia = <DateTime>{t.termin};
    if (przyp > 0) zdarzenia.add(t.termin.subtract(Duration(days: przyp)));
    if (pilne > 0 && pilne < przyp) zdarzenia.add(t.termin.subtract(Duration(days: pilne)));
    if (t.termin.isBefore(od)) {
      // po terminie: przypomnienie co [powtorz] dni, licząc od dnia terminu
      final rp = powtorz < 1 ? 1 : powtorz;
      final minelo = roznicaDni(od, t.termin);
      var k = (minelo + rp - 1) ~/ rp;
      for (var d = t.termin.add(Duration(days: k * rp)); d.isBefore(koniec); d = d.add(Duration(days: rp))) {
        zdarzenia.add(d);
        k++;
      }
    } else {
      final rp = powtorz < 1 ? 1 : powtorz;
      for (var d = t.termin.add(Duration(days: rp)); d.isBefore(koniec); d = d.add(Duration(days: rp))) {
        zdarzenia.add(d);
      }
    }
    zdarzenia.forEach(dodaj);
  }
  final dniLista = licz.keys.toList()..sort();
  return [for (final d in dniLista.take(max)) Powiadomienie(d, licz[d]!)];
}
