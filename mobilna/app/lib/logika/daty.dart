// Daty i statusy terminów – te same reguły co w wersji na komputer (app/services.py).

/// Data bez godziny (UTC, żeby zmiana czasu i strefy nie przesuwała dni).
DateTime dzien(int r, int m, int d) => DateTime.utc(r, m, d);

DateTime dzisiaj([DateTime? teraz]) {
  final t = teraz ?? DateTime.now();
  return DateTime.utc(t.year, t.month, t.day);
}

final RegExp _iso = RegExp(r'^(\d{4})-(\d{2})-(\d{2})');

/// „2026-12-28” → data; zła wartość → null.
DateTime? parsujDate(String? v) {
  if (v == null) return null;
  final m = _iso.firstMatch(v.trim());
  if (m == null) return null;
  final r = int.parse(m[1]!), mi = int.parse(m[2]!), d = int.parse(m[3]!);
  if (mi < 1 || mi > 12 || d < 1 || d > dniWMiesiacu(r, mi)) return null;
  return DateTime.utc(r, mi, d);
}

String iso(DateTime d) =>
    '${d.year.toString().padLeft(4, '0')}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';

String formatDaty(Object? v) {
  final d = v is DateTime ? v : parsujDate(v?.toString());
  if (d == null) return '—';
  return '${d.day.toString().padLeft(2, '0')}.${d.month.toString().padLeft(2, '0')}.${d.year}';
}

bool przestepny(int r) => (r % 4 == 0 && r % 100 != 0) || r % 400 == 0;

int dniWMiesiacu(int r, int m) {
  const dni = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
  return m == 2 && przestepny(r) ? 29 : dni[m - 1];
}

/// Dodanie okresu: dni, miesiące lub lata. Koniec miesiąca przycinany (31.01 + 1 mies. = 28/29.02).
DateTime? dodajOkres(DateTime? d, int? wartosc, String? jednostka) {
  if (d == null || wartosc == null || wartosc == 0 || jednostka == null || jednostka.isEmpty) return null;
  if (jednostka == 'days') return d.add(Duration(days: wartosc));
  final miesiace = jednostka == 'months' ? wartosc : wartosc * 12;
  final m0 = d.month - 1 + miesiace;
  final r = d.year + (m0 ~/ 12) - (m0 < 0 && m0 % 12 != 0 ? 1 : 0);
  final m = ((m0 % 12) + 12) % 12 + 1;
  final dd = d.day < dniWMiesiacu(r, m) ? d.day : dniWMiesiacu(r, m);
  return DateTime.utc(r, m, dd);
}

int roznicaDni(DateTime a, DateTime b) =>
    DateTime.utc(a.year, a.month, a.day).difference(DateTime.utc(b.year, b.month, b.day)).inDays;

String slowoDni(int n) {
  n = n.abs();
  return n == 1 ? '1 dzień' : '$n dni';
}

String ileZostalo(int? dni) {
  if (dni == null) return '—';
  if (dni == 0) return 'dziś';
  if (dni == 1) return 'jutro';
  if (dni < 0) return '${slowoDni(dni)} po terminie';
  return 'za ${slowoDni(dni)}';
}

const Map<String, String> etykietyStatusu = {
  'overdue': 'Po terminie',
  'urgent': 'Pilne',
  'soon': 'Wkrótce',
  'ok': 'W normie',
  'done': 'Wykonane',
};

/// Status terminu: done / overdue / urgent / soon / ok.
String statusTerminu(
    {required String status,
    required String dueDate,
    int? remindDays,
    required int domyslneDni,
    required int pilneDni,
    DateTime? dzis}) {
  if (status == 'done') return 'done';
  final d = parsujDate(dueDate);
  if (d == null) return 'ok';
  final left = roznicaDni(d, dzis ?? dzisiaj());
  final remind = remindDays ?? domyslneDni;
  if (left < 0) return 'overdue';
  if (left <= pilneDni) return 'urgent';
  if (left <= remind) return 'soon';
  return 'ok';
}

/// Telefon do SMS: same cyfry i „+”, 9 cyfr = numer polski.
String normalizujTelefon(String? phone) {
  if (phone == null || phone.isEmpty) return '';
  var p = phone.split('').where((c) => '0123456789+'.contains(c)).join();
  if (p.startsWith('00')) p = '+${p.substring(2)}';
  if (!p.startsWith('+') && p.length == 9) p = '+48$p';
  return p;
}

String wypelnijSzablon(String szablon, Map<String, String> dane) {
  var out = szablon;
  dane.forEach((k, v) => out = out.replaceAll('{$k}', v));
  return out.trim();
}
