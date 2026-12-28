// Operacje na danych: obiekty, terminy, urlopy, historia serwisowa, usterki, załączniki, wyszukiwanie.

import 'dart:typed_data';

import '../logika/daty.dart';
import '../logika/konfiguracja.dart';
import '../logika/pliki.dart';
import '../logika/urlopy.dart';
import 'baza.dart';

typedef Wiersz = Map<String, Object?>;

String nazwaObiektu(String modul, Wiersz? r) {
  if (r == null) return '(usunięty)';
  switch (modul) {
    case 'employees':
      return '${r['first_name']} ${r['last_name']}';
    case 'vehicles':
      final n = (r['name'] as String?) ?? '';
      return n.isNotEmpty ? '$n (${r['registration']})' : '${r['registration']}';
    case 'machines':
      final inv = (r['inventory_number'] as String?) ?? '';
      return inv.isNotEmpty ? '${r['name']} ($inv)' : '${r['name']}';
  }
  return 'Firma';
}

String porzadek(String modul) => switch (modul) {
      'vehicles' => "COALESCE(NULLIF(name,''), registration) COLLATE NOCASE",
      'employees' => 'last_name COLLATE NOCASE, first_name COLLATE NOCASE',
      _ => 'name COLLATE NOCASE',
    };

class Termin {
  final Wiersz r;
  final String statusKlucz;
  final int? dniDo;
  final String nazwaObiektu;
  Termin(this.r, this.statusKlucz, this.dniDo, this.nazwaObiektu);
  int get id => r['id'] as int;
  String get modul => r['module'] as String;
  int? get obiektId => r['object_id'] as int?;
  String get tytul => '${r['category']}${(r['title'] as String?)?.isNotEmpty == true ? ' – ${r['title']}' : ''}';
  bool get otwarty => r['status'] == 'open';
  bool get cykliczny => r['interval_value'] != null && r['interval_unit'] != null && (r['interval_value'] as int) > 0;
  String get ile => otwarty ? ileZostalo(dniDo) : 'wykonane ${formatDaty(r['done_date'])}';
  String get termin => r['due_date'] as String;
}

class Uslugi {
  final Baza b;
  Uslugi(this.b);

  // ---------- OBIEKTY ----------

  List<Wiersz> obiekty(String modul, {String szukaj = ''}) {
    final t = moduly[modul]!.tabela!;
    if (szukaj.trim().isEmpty) return b.lista('SELECT * FROM $t ORDER BY ${porzadek(modul)}');
    final pola = moduly[modul]!.pola.where((p) => p.typ != 'employee' && p.nazwa != 'private_notes').map((p) => p.nazwa);
    final war = pola.map((p) => "COALESCE($p,'') LIKE ?").join(' OR ');
    final q = '%${szukaj.trim()}%';
    return b.lista('SELECT * FROM $t WHERE $war ORDER BY ${porzadek(modul)}', List.filled(pola.length, q));
  }

  Wiersz? obiekt(String modul, int id) => b.jeden('SELECT * FROM ${moduly[modul]!.tabela} WHERE id=?', [id]);

  Map<int, Wiersz> mapaObiektow(String modul) => {for (final r in obiekty(modul)) r['id'] as int: r};

  /// Sprawdza i zapisuje obiekt. Zwraca (id, błędy).
  (int?, List<String>) zapiszObiekt(String modul, int? id, Map<String, String> dane) {
    final m = moduly[modul]!;
    final bledy = <String>[];
    final w = <String, Object?>{};
    for (final p in m.pola) {
      var v = (dane[p.nazwa] ?? '').trim();
      if (p.wielkieLitery) v = v.toUpperCase();
      if (p.wymagane && v.isEmpty) bledy.add('Pole „${p.etykieta}” jest wymagane.');
      if (v.length > 2000) bledy.add('Pole „${p.etykieta}” jest za długie.');
      Object? wart = v.isEmpty ? null : v;
      if (p.typ == 'date' && v.isNotEmpty && parsujDate(v) == null) bledy.add('Pole „${p.etykieta}”: nieprawidłowa data.');
      if (p.typ == 'number' && v.isNotEmpty) {
        final n = int.tryParse(v);
        if (n == null || n < 1900 || n > 2100) bledy.add('Pole „${p.etykieta}”: podaj rok, np. 2020.');
        wart = n;
      }
      if (p.typ == 'employee') wart = int.tryParse(v);
      if (p.typ == 'email' && v.isNotEmpty && !RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$').hasMatch(v)) {
        bledy.add('Pole „${p.etykieta}”: nieprawidłowy adres e-mail.');
      }
      if (p.typ == 'tel' && v.isNotEmpty && normalizujTelefon(v).replaceAll('+', '').length < 9) {
        bledy.add('Pole „${p.etykieta}”: nieprawidłowy numer telefonu.');
      }
      if (p.unikalne && v.isNotEmpty) {
        final inny = b.jeden('SELECT id FROM ${m.tabela} WHERE ${p.nazwa}=? AND id<>?', [v, id ?? 0]);
        if (inny != null) bledy.add('${p.etykieta} „$v” jest już w programie.');
      }
      w[p.nazwa] = wart;
    }
    if (modul == 'vehicles') w['name'] = w['name'] ?? '';
    if (bledy.isNotEmpty) return (null, bledy);
    w['updated_at'] = teraz();
    if (id == null) {
      w['created_at'] = teraz();
      return (b.wstaw(m.tabela!, w), const []);
    }
    b.zmien(m.tabela!, id, w);
    return (id, const []);
  }

  void usunObiekt(String modul, int id) {
    b.transakcja(() {
      b.wykonaj('DELETE FROM attachments WHERE module=? AND object_id=?', [modul, id]);
      b.wykonaj('DELETE FROM terms WHERE module=? AND object_id=?', [modul, id]);
      if (modulyHistorii.contains(modul)) {
        b.wykonaj('DELETE FROM defect_reports WHERE module=? AND object_id=?', [modul, id]);
        b.wykonaj('DELETE FROM service_history WHERE module=? AND object_id=?', [modul, id]);
      }
      b.wykonaj('DELETE FROM ${moduly[modul]!.tabela} WHERE id=?', [id]);
    });
  }

  // ---------- RODZAJE TERMINÓW ----------

  List<Wiersz> rodzaje(String modul) => b.lista('SELECT * FROM categories WHERE module=? ORDER BY sort, name', [modul]);

  String? zapiszRodzaj(String modul, int? id, String nazwa, int? co, String? jedn) {
    nazwa = nazwa.trim();
    if (nazwa.isEmpty) return 'Podaj nazwę rodzaju.';
    if (nazwa == rodzajTerminuUrlopu) return 'Ta nazwa jest zarezerwowana dla przypomnień o urlopach.';
    if (b.jeden('SELECT id FROM categories WHERE module=? AND name=? AND id<>?', [modul, nazwa, id ?? 0]) != null) {
      return 'Taki rodzaj już jest.';
    }
    if (co != null && (co < 1 || co > 1000)) return 'Okres musi być od 1 do 1000.';
    final w = {'module': modul, 'name': nazwa, 'interval_value': co, 'interval_unit': co == null ? null : jedn};
    if (id == null) {
      w['sort'] = 50;
      b.wstaw('categories', w);
    } else {
      b.transakcja(() {
        final stary = b.jeden('SELECT name FROM categories WHERE id=?', [id]);
        b.zmien('categories', id, w);
        if (stary != null) b.wykonaj('UPDATE terms SET category=? WHERE category_id=?', [nazwa, id]);
      });
    }
    return null;
  }

  String? usunRodzaj(int id) {
    final n = b.jeden('SELECT COUNT(*) n FROM terms WHERE category_id=?', [id])!['n'] as int;
    if (n > 0) return 'Rodzaj jest używany w $n terminach – najpierw zmień lub usuń te terminy.';
    b.wykonaj('DELETE FROM categories WHERE id=?', [id]);
    return null;
  }

  // ---------- TERMINY ----------

  List<Termin> wzbogac(List<Wiersz> rows, {Map<String, String>? ust}) {
    final s = ust ?? b.ustawienia();
    final dom = int.tryParse(s['remind_days'] ?? '') ?? 30, pil = int.tryParse(s['urgent_days'] ?? '') ?? 7;
    final mapy = <String, Map<int, Wiersz>>{};
    final dzis = dzisiaj();
    return [
      for (final r in rows)
        Termin(
          r,
          statusTerminu(
              status: r['status'] as String,
              dueDate: r['due_date'] as String,
              remindDays: r['remind_days'] as int?,
              domyslneDni: dom,
              pilneDni: pil,
              dzis: dzis),
          parsujDate(r['due_date'] as String?) == null ? null : roznicaDni(parsujDate(r['due_date'] as String)!, dzis),
          modulyZObiektami.contains(r['module'])
              ? nazwaObiektu(r['module'] as String,
                  (mapy[r['module'] as String] ??= mapaObiektow(r['module'] as String))[r['object_id']])
              : ((r['counterparty'] as String?)?.isNotEmpty == true ? r['counterparty'] as String : 'Firma'),
        )
    ];
  }

  List<Termin> terminyOtwarte() => wzbogac(b.lista("SELECT * FROM terms WHERE status='open' ORDER BY due_date, id"));

  List<Termin> terminyObiektu(String modul, int? id, {bool wykonane = false}) => wzbogac(b.lista(
      'SELECT * FROM terms WHERE module=? AND ${id == null ? 'object_id IS NULL' : 'object_id=?'} AND status=? '
      'ORDER BY due_date ${wykonane ? 'DESC' : 'ASC'}, id',
      [modul, ?id, wykonane ? 'done' : 'open']));

  Termin? termin(int id) {
    final r = b.jeden('SELECT * FROM terms WHERE id=?', [id]);
    return r == null ? null : wzbogac([r]).first;
  }

  (int?, List<String>) zapiszTermin(int? id, Map<String, Object?> d) {
    final bledy = <String>[];
    final modul = d['module'] as String;
    final kat = b.jeden('SELECT * FROM categories WHERE id=? AND module=?', [d['category_id'], modul]);
    if (kat == null) bledy.add('Wybierz rodzaj terminu.');
    if (parsujDate(d['due_date'] as String?) == null) bledy.add('Podaj datę terminu.');
    if (moduly[modul]!.maObiekty && d['object_id'] == null) bledy.add('Wybierz, czego dotyczy termin.');
    final co = d['interval_value'] as int?;
    if (co != null && (co < 1 || co > 1000)) bledy.add('Okres powtarzania musi być od 1 do 1000.');
    final rem = d['remind_days'] as int?;
    if (rem != null && (rem < 0 || rem > 3650)) bledy.add('Przypomnienie: od 0 do 3650 dni wcześniej.');
    if (bledy.isNotEmpty) return (null, bledy);
    final w = {
      ...d,
      'category': kat!['name'],
      'interval_unit': co == null ? null : (d['interval_unit'] ?? 'months'),
      'updated_at': teraz()
    };
    if (id == null) {
      w['status'] = 'open';
      w['created_at'] = teraz();
      return (b.wstaw('terms', w), const []);
    }
    b.zmien('terms', id, w);
    return (id, const []);
  }

  void usunTermin(int id) {
    b.transakcja(() {
      final h = b.jeden('SELECT id FROM service_history WHERE term_id=?', [id]);
      if (h != null) {
        // wpis w historii serwisowej zostaje razem z dokumentami
        b.wykonaj('UPDATE attachments SET history_id=?, term_id=NULL WHERE term_id=?', [h['id'], id]);
      }
      b.wykonaj('DELETE FROM attachments WHERE term_id=?', [id]);
      b.wykonaj('UPDATE leaves SET term_id=NULL WHERE term_id=?', [id]);
      b.wykonaj('DELETE FROM terms WHERE id=?', [id]);
    });
  }

  /// Data kolejnego terminu cyklicznego: sprawy firmy od daty terminu, reszta od dnia wykonania.
  DateTime? nastepnaData(Termin t, DateTime wykonano) {
    if (!t.cykliczny) return null;
    final base = t.modul == 'company' ? parsujDate(t.termin) : wykonano;
    return dodajOkres(base, t.r['interval_value'] as int?, t.r['interval_unit'] as String?);
  }

  /// Oznacza termin jako wykonany; opcjonalnie planuje kolejny i dodaje wpis do historii. Zwraca id nowego terminu.
  int? wykonany(int id, String data, String? notatka, {String? kolejny, Map<String, Object?>? historia}) {
    return b.transakcja(() {
      final t = b.jeden('SELECT * FROM terms WHERE id=?', [id])!;
      if (b.zmienione("UPDATE terms SET status='done', done_date=?, done_note=?, updated_at=? WHERE id=? AND status='open'",
              [data, notatka, teraz(), id]) ==
          0) {
        return null;
      }
      int? nowy;
      if (kolejny != null) {
        final kopia = {
          for (final k in [
            'module', 'object_id', 'category', 'category_id', 'title', 'interval_value', 'interval_unit', //
            'remind_days', 'counterparty', 'amount', 'document_number', 'notes'
          ])
            k: t[k]
        };
        kopia.addAll(
            {'due_date': kolejny, 'status': 'open', 'previous_id': id, 'created_at': teraz(), 'updated_at': teraz()});
        nowy = b.wstaw('terms', kopia);
      }
      if (historia != null) {
        b.wstaw('service_history', {
          ...historia,
          'module': t['module'],
          'object_id': t['object_id'],
          'term_id': id,
          'done_on': data,
          'created_at': teraz(),
          'updated_at': teraz()
        });
      }
      return nowy;
    });
  }

  // ---------- ZAŁĄCZNIKI ----------

  List<Wiersz> zalaczniki({required String modul, int? obiekt, int? termin, int? historia, int? usterka}) {
    var sql = 'SELECT id, module, object_id, term_id, history_id, defect_id, category, original_name, mime, size, '
        'uploaded_at FROM attachments WHERE module=?';
    final p = <Object?>[modul];
    if (termin != null) {
      sql += ' AND term_id=?';
      p.add(termin);
    } else if (historia != null) {
      sql += ' AND history_id=?';
      p.add(historia);
    } else if (usterka != null) {
      sql += ' AND defect_id=?';
      p.add(usterka);
    } else {
      sql += obiekt == null ? ' AND object_id IS NULL' : ' AND object_id=?';
      if (obiekt != null) p.add(obiekt);
      sql += ' AND term_id IS NULL AND history_id IS NULL AND defect_id IS NULL';
    }
    return b.lista('$sql ORDER BY uploaded_at DESC, id DESC', p);
  }

  /// Sprawdza plik (typ po zawartości, rozmiar) i zapisuje go w zaszyfrowanej bazie.
  int dodajZalacznik(String nazwa, Uint8List dane,
      {required String modul, int? obiekt, int? termin, int? historia, int? usterka, String? kategoria}) {
    final n = czystaNazwa(nazwa);
    final mime = sprawdzPlik(n, dane);
    return b.wstaw('attachments', {
      'module': modul,
      'object_id': obiekt,
      'term_id': termin,
      'history_id': historia,
      'defect_id': usterka,
      'category': kategoria,
      'original_name': n,
      'mime': mime,
      'size': dane.length,
      'data': dane,
      'uploaded_at': teraz(),
    });
  }

  (String, String, Uint8List)? daneZalacznika(int id) {
    final r = b.jeden('SELECT original_name, mime, data FROM attachments WHERE id=?', [id]);
    if (r == null) return null;
    return (r['original_name'] as String, r['mime'] as String? ?? 'application/octet-stream', r['data'] as Uint8List);
  }

  void usunZalacznik(int id) => b.wykonaj('DELETE FROM attachments WHERE id=?', [id]);

  // ---------- URLOPY ----------

  Map<int, LimitRoku> limity(int pracownik) => {
        for (final r in b.lista('SELECT * FROM leave_limits WHERE employee_id=?', [pracownik]))
          r['year'] as int: LimitRoku(r['year'] as int, r['days'] as int, r['on_demand'] as int, r['carry_over'] as int?)
      };

  List<(String, String)> dniUrlopow(int pracownik) => [
        for (final r in b.lista(
            'SELECT d.day, l.kind FROM leave_days d JOIN leaves l ON l.id=d.leave_id WHERE d.employee_id=?', [pracownik]))
          (r['day'] as String, r['kind'] as String)
      ];

  Licznik licznikUrlopow(int pracownik, int rok) => licznikUrlopu(rok, limity(pracownik), dniUrlopow(pracownik),
      najpierwZalegle: b.ustawienie('leave_carry_first', '1') == '1');

  void zapiszLimit(int pracownik, int rok, int dni, int naZadanie, int? zalegle) => b.wykonaj(
      'INSERT INTO leave_limits(employee_id,year,days,on_demand,carry_over) VALUES(?,?,?,?,?) '
      'ON CONFLICT(employee_id,year) DO UPDATE SET days=excluded.days, on_demand=excluded.on_demand, '
      'carry_over=excluded.carry_over',
      [pracownik, rok, dni, naZadanie, zalegle]);

  List<Wiersz> urlopy({int? pracownik, int? rok}) {
    var sql = 'SELECT l.*, e.first_name, e.last_name, group_concat(d.day) dni FROM leaves l '
        'JOIN employees e ON e.id=l.employee_id JOIN leave_days d ON d.leave_id=l.id WHERE 1=1';
    final p = <Object?>[];
    if (pracownik != null) {
      sql += ' AND l.employee_id=?';
      p.add(pracownik);
    }
    sql += ' GROUP BY l.id';
    final rows = b.lista(sql, p);
    final out = <Wiersz>[];
    for (final r in rows) {
      final dni = ((r['dni'] as String?) ?? '').split(',').where((e) => e.isNotEmpty).toList()..sort();
      if (rok != null && !dni.any((d) => d.startsWith('$rok'))) continue;
      out.add({...r, 'days': dni, 'when': opisDni(dni)});
    }
    out.sort((a, c) => ((a['days'] as List).first as String).compareTo((c['days'] as List).first as String));
    return out;
  }

  Wiersz? urlop(int id) {
    final r = b.jeden('SELECT * FROM leaves WHERE id=?', [id]);
    if (r == null) return null;
    return {
      ...r,
      'days': [for (final d in b.lista('SELECT day FROM leave_days WHERE leave_id=? ORDER BY day', [id])) d['day'] as String]
    };
  }

  /// Zapis urlopu: dni w kalendarzu i (opcjonalnie) przypomnienie jako zwykły termin. Zwraca błędy.
  List<String> zapiszUrlop(int? id, int pracownik, String rodzaj, List<String> dni, String? notatka,
      {bool przypomnij = false, int? dniPrzed}) {
    final bledy = <String>[];
    if (!rodzajeUrlopow.containsKey(rodzaj)) bledy.add('Wybierz rodzaj nieobecności.');
    dni = (dni.toSet().toList()..sort());
    if (dni.isEmpty) bledy.add('Zaznacz co najmniej jeden dzień.');
    if (dni.length > 366) bledy.add('Jeden wpis może mieć najwyżej 366 dni.');
    if (bledy.isNotEmpty) return bledy;
    return b.transakcja(() {
      final kolizja = b.lista(
          'SELECT day FROM leave_days WHERE employee_id=? AND leave_id<>? AND day IN (${List.filled(dni.length, '?').join(',')})',
          [pracownik, id ?? 0, ...dni]);
      if (kolizja.isNotEmpty) {
        return ['Pracownik ma już wpis w dniach: ${opisDni(kolizja.map((e) => e['day'] as String))}. '
            'Jeden dzień może mieć tylko jeden rodzaj nieobecności.'];
      }
      final stary = id == null ? null : b.jeden('SELECT * FROM leaves WHERE id=?', [id]);
      int lid;
      if (id == null) {
        lid = b.wstaw('leaves',
            {'employee_id': pracownik, 'kind': rodzaj, 'note': notatka, 'created_at': teraz(), 'updated_at': teraz()});
      } else {
        lid = id;
        b.zmien('leaves', id, {'employee_id': pracownik, 'kind': rodzaj, 'note': notatka, 'updated_at': teraz()});
        b.wykonaj('DELETE FROM leave_days WHERE leave_id=?', [id]);
      }
      for (final d in dni) {
        b.wykonaj('INSERT INTO leave_days(employee_id,day,leave_id) VALUES(?,?,?)', [pracownik, d, lid]);
      }
      _terminUrlopu(lid, pracownik, rodzaj, dni, przypomnij, dniPrzed, stary?['term_id'] as int?);
      return const <String>[];
    });
  }

  void _terminUrlopu(int lid, int pracownik, String rodzaj, List<String> dni, bool przypomnij, int? dniPrzed, int? staryTermin) {
    final today = iso(dzisiaj());
    final przyszle = dni.where((d) => d.compareTo(today) >= 0).toList();
    final stary = staryTermin == null ? null : b.jeden('SELECT * FROM terms WHERE id=?', [staryTermin]);
    if (przypomnij && przyszle.isEmpty && stary != null) return;
    if (!przypomnij || przyszle.isEmpty) {
      if (stary != null) {
        b.wykonaj('UPDATE leaves SET term_id=NULL WHERE id=?', [lid]);
        b.wykonaj('DELETE FROM terms WHERE id=?', [staryTermin]);
      }
      return;
    }
    var kat = b.jeden('SELECT id FROM categories WHERE module=? AND name=?', ['employees', rodzajTerminuUrlopu]);
    kat ??= {
      'id': b.wstaw('categories', {'module': 'employees', 'name': rodzajTerminuUrlopu, 'sort': 99})
    };
    final t = <String, Object?>{
      'category': rodzajTerminuUrlopu,
      'category_id': kat['id'],
      'title': '${rodzajeUrlopow[rodzaj]!.etykieta}: ${opisDni(dni)} (${slowoDni(dni.length)})',
      'due_date': dni.first.compareTo(today) >= 0 ? dni.first : przyszle.first,
      'object_id': pracownik,
      'remind_days': dniPrzed,
      'updated_at': teraz(),
    };
    if (stary != null) {
      if (stary['due_date'] != t['due_date']) t.addAll({'status': 'open', 'done_date': null, 'done_note': null});
      b.zmien('terms', staryTermin!, t);
    } else {
      t.addAll({'module': 'employees', 'status': 'open', 'created_at': teraz()});
      final tid = b.wstaw('terms', t);
      b.wykonaj('UPDATE leaves SET term_id=? WHERE id=?', [tid, lid]);
    }
  }

  void usunUrlop(int id) => b.transakcja(() {
        final r = b.jeden('SELECT term_id FROM leaves WHERE id=?', [id]);
        b.wykonaj('DELETE FROM leaves WHERE id=?', [id]);
        if (r?['term_id'] != null) b.wykonaj('DELETE FROM terms WHERE id=?', [r!['term_id']]);
      });

  /// Przypomnienie o urlopie, który już się zaczął, nie zostaje jako „po terminie”.
  void zamknijMinioneUrlopy() => b.wykonaj(
      "UPDATE terms SET status='done', done_date=due_date, updated_at=? WHERE status='open' AND due_date<? "
      'AND id IN (SELECT term_id FROM leaves WHERE term_id IS NOT NULL)',
      [teraz(), iso(dzisiaj())]);

  // ---------- HISTORIA SERWISOWA ----------

  Map<String, String> rodzajeWpisow(String modul) =>
      {for (final r in b.lista('SELECT key, name FROM history_kinds WHERE module=? ORDER BY sort, name', [modul])) r['key'] as String: r['name'] as String};

  List<Wiersz> historia(String modul, int obiekt) =>
      b.lista('SELECT * FROM service_history WHERE module=? AND object_id=? ORDER BY done_on DESC, id DESC', [modul, obiekt]);

  (int?, List<String>) zapiszWpis(int? id, Map<String, Object?> d) {
    final bledy = <String>[];
    if (parsujDate(d['done_on'] as String?) == null) bledy.add('Podaj datę.');
    if (!rodzajeWpisow(d['module'] as String).containsKey(d['kind'])) bledy.add('Wybierz rodzaj wpisu.');
    final m = d['meter'];
    if (m != null && (m as int) < 0) bledy.add('Licznik nie może być ujemny.');
    final c = d['cost'];
    if (c != null && (c as double) < 0) bledy.add('Koszt nie może być ujemny.');
    if (bledy.isNotEmpty) return (null, bledy);
    if (id == null) return (b.wstaw('service_history', {...d, 'created_at': teraz(), 'updated_at': teraz()}), const []);
    b.zmien('service_history', id, {...d, 'updated_at': teraz()});
    return (id, const []);
  }

  void usunWpis(int id) => b.transakcja(() {
        b.wykonaj('UPDATE defect_reports SET history_id=NULL WHERE history_id=?', [id]);
        b.wykonaj('DELETE FROM service_history WHERE id=?', [id]);
      });

  /// Ostrzeżenie, gdy licznik cofa się względem sąsiednich wpisów.
  String? ostrzezenieLicznika(String modul, int obiekt, int? id, String data, int? m) {
    if (m == null) return null;
    final unit = licznik[modul]!.$2;
    final prev = b.jeden(
        'SELECT meter, done_on FROM service_history WHERE module=? AND object_id=? AND id<>? AND meter IS NOT NULL '
        'AND done_on<=? ORDER BY meter DESC LIMIT 1',
        [modul, obiekt, id ?? 0, data]);
    if (prev != null && m < (prev['meter'] as int)) {
      return 'Licznik ($m $unit) jest niższy niż we wpisie z ${formatDaty(prev['done_on'])} (${prev['meter']} $unit).';
    }
    final nxt = b.jeden(
        'SELECT meter, done_on FROM service_history WHERE module=? AND object_id=? AND id<>? AND meter IS NOT NULL '
        'AND done_on>? ORDER BY meter LIMIT 1',
        [modul, obiekt, id ?? 0, data]);
    if (nxt != null && m > (nxt['meter'] as int)) {
      return 'Licznik ($m $unit) jest wyższy niż we wpisie z ${formatDaty(nxt['done_on'])} (${nxt['meter']} $unit).';
    }
    return null;
  }

  // ---------- USTERKI ----------

  List<Wiersz> usterki({String? modul, int? obiekt, String? status}) {
    var sql = 'SELECT * FROM defect_reports WHERE 1=1';
    final p = <Object?>[];
    if (modul != null) {
      sql += ' AND module=?';
      p.add(modul);
    }
    if (obiekt != null) {
      sql += ' AND object_id=?';
      p.add(obiekt);
    }
    if (status != null) {
      sql += ' AND status=?';
      p.add(status);
    }
    return b.lista('$sql ORDER BY CASE status WHEN \'new\' THEN 0 WHEN \'accepted\' THEN 1 ELSE 2 END, created_at DESC', p);
  }

  int dodajUsterke(String modul, int obiekt, String opis, int? m) => b.wstaw('defect_reports', {
        'module': modul,
        'object_id': obiekt,
        'description': opis.trim(),
        'meter': m,
        'status': 'new',
        'created_at': teraz(),
        'updated_at': teraz()
      });

  /// Zmiana statusu; „Załatwione” może od razu dodać wpis „Naprawa” do historii serwisowej.
  void statusUsterki(int id, String status, String? odpowiedz, {bool doHistorii = false, double? koszt}) {
    b.transakcja(() {
      final r = b.jeden('SELECT * FROM defect_reports WHERE id=?', [id])!;
      int? hid = r['history_id'] as int?;
      if (status == 'done' && doHistorii && hid == null) {
        final kinds = rodzajeWpisow(r['module'] as String);
        hid = b.wstaw('service_history', {
          'module': r['module'],
          'object_id': r['object_id'],
          'done_on': iso(dzisiaj()),
          'kind': kinds.containsKey('naprawa') ? 'naprawa' : 'inne',
          'meter': r['meter'],
          'description': [r['description'], if (odpowiedz?.isNotEmpty == true) odpowiedz].join(' – '),
          'cost': koszt,
          'created_at': teraz(),
          'updated_at': teraz(),
        });
      }
      b.zmien('defect_reports', id, {'status': status, 'answer': odpowiedz, 'history_id': hid, 'updated_at': teraz()});
    });
  }

  void usunUsterke(int id) => b.wykonaj('DELETE FROM defect_reports WHERE id=?', [id]);

  // ---------- WYSZUKIWANIE ----------

  List<(String, String, String, int?)> szukaj(String fraza) {
    // (moduł, rodzaj „obiekt”/„termin”, opis, id)
    final q = fraza.trim();
    if (q.length < 2) return const [];
    final out = <(String, String, String, int?)>[];
    for (final m in modulyZObiektami) {
      for (final r in obiekty(m, szukaj: q)) {
        out.add((m, 'obiekt', nazwaObiektu(m, r), r['id'] as int));
      }
    }
    final like = '%$q%';
    final rows = b.lista(
        "SELECT * FROM terms WHERE category LIKE ? OR COALESCE(title,'') LIKE ? OR COALESCE(notes,'') LIKE ? "
        "OR COALESCE(counterparty,'') LIKE ? OR COALESCE(document_number,'') LIKE ? ORDER BY status DESC, due_date LIMIT 200",
        List.filled(5, like));
    for (final t in wzbogac(rows)) {
      out.add((t.modul, 'termin', '${t.tytul} – ${t.nazwaObiektu} (${formatDaty(t.termin)})', t.id));
    }
    return out;
  }
}
