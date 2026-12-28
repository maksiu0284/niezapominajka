// Zaszyfrowana baza telefonu (SQLite3 Multiple Ciphers, ChaCha20-Poly1305).
// Klucz bazy pochodzi z Android Keystore / iOS Keychain i nigdy nie jest zapisywany jawnie.

import 'dart:io';
import 'dart:typed_data';

import 'package:sqlite3/sqlite3.dart';

import '../logika/konfiguracja.dart';
import 'schemat.dart';

String teraz() {
  final t = DateTime.now();
  String d(int v) => v.toString().padLeft(2, '0');
  return '${t.year}-${d(t.month)}-${d(t.day)} ${d(t.hour)}:${d(t.minute)}:${d(t.second)}';
}

String hex(Uint8List b) => b.map((e) => e.toRadixString(16).padLeft(2, '0')).join();

class NowszaBaza implements Exception {
  @override
  String toString() => 'Dane pochodzą z nowszej wersji aplikacji. Aplikacja ich nie zmieniła. '
      'Zainstaluj nowszą wersję Niezapominajki.';
}

class BladSzyfrowania implements Exception {
  final String powod;
  BladSzyfrowania(this.powod);
  @override
  String toString() => 'Szyfrowanie bazy nie działa: $powod. Aplikacja nie zapisze danych bez szyfrowania.';
}

class Baza {
  final Database db;
  final String sciezka;
  Baza._(this.db, this.sciezka);

  static const nazwaPliku = 'niezapominajka.db';

  /// Otwiera (lub tworzy) bazę w [katalog]. Przed zmianą schematu robi lokalną kopię bezpieczeństwa.
  static Baza otworz(String katalog, Uint8List klucz, {String? katalogKopii}) {
    Directory(katalog).createSync(recursive: true);
    final sciezka = '$katalog/$nazwaPliku';
    final db = otworzPlik(sciezka, klucz);
    final b = Baza._(db, sciezka);
    try {
      b._przygotuj(katalogKopii ?? '$katalog/kopie-lokalne', klucz);
    } catch (_) {
      db.close();
      rethrow;
    }
    return b;
  }

  /// Otwiera plik bazy z kluczem i sprawdza, że to na pewno biblioteka szyfrująca (bez cichego
  /// przełączenia na systemowe SQLite).
  static Database otworzPlik(String sciezka, Uint8List klucz) {
    _sprawdzBiblioteke();
    final db = sqlite3.open(sciezka);
    try {
      db.execute("PRAGMA hexkey='${hex(klucz)}'");
      final c = db.select('PRAGMA cipher');
      if (c.isEmpty || c.first.values.first != 'chacha20') throw BladSzyfrowania('nieoczekiwany szyfr');
      db.select('SELECT count(*) FROM sqlite_master'); // zły klucz → SqliteException 26
      db.execute('PRAGMA foreign_keys = ON');
      db.execute('PRAGMA secure_delete = ON');
      db.execute('PRAGMA journal_mode = WAL');
      db.execute('PRAGMA synchronous = FULL');
      return db;
    } catch (_) {
      db.close();
      rethrow;
    }
  }

  static bool _bibliotekaOk = false;
  static void _sprawdzBiblioteke() {
    if (_bibliotekaOk) return;
    final m = sqlite3.openInMemory();
    try {
      m.select('SELECT sqlite3mc_version()');
      _bibliotekaOk = true;
    } on SqliteException {
      throw BladSzyfrowania('brak biblioteki SQLite3 Multiple Ciphers');
    } finally {
      m.close();
    }
  }

  void _przygotuj(String katalogKopii, Uint8List klucz) {
    final wersja = db.select('PRAGMA user_version').first.values.first as int;
    if (wersja > wersjaSchematu) throw NowszaBaza();
    final maDane = db.select("SELECT 1 FROM sqlite_master WHERE type='table' AND name='settings'").isNotEmpty;
    if (maDane && wersja < wersjaSchematu) {
      // Najpierw kopia (zaszyfrowana tym samym kluczem). Gdy się nie uda, baza nie jest zmieniana.
      Directory(katalogKopii).createSync(recursive: true);
      final stamp = teraz().replaceAll(RegExp(r'[^0-9]'), '');
      db.execute('VACUUM INTO ?', ['$katalogKopii/przed-schematem-$wersjaSchematu-$stamp.db']);
      _przytnijKopie(katalogKopii);
    }
    transakcja(() {
      db.execute(schemat);
      // Kolejne wersje schematu: if (wersja < 2) { ... }
      db.execute('PRAGMA user_version = $wersjaSchematu');
      for (final e in domyslneUstawienia.entries) {
        db.execute('INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)', [e.key, e.value]);
      }
      if (db.select('SELECT 1 FROM categories LIMIT 1').isEmpty) {
        var i = 0;
        for (final (m, n, iv, iu) in domyslneRodzaje) {
          db.execute('INSERT INTO categories(module,name,interval_value,interval_unit,sort) VALUES(?,?,?,?,?)',
              [m, n, iv, iu, i++]);
        }
      }
      for (final m in modulyHistorii) {
        var i = 0;
        for (final e in rodzajeHistorii.entries) {
          if (e.key != 'opony' || m == 'vehicles') {
            db.execute('INSERT OR IGNORE INTO history_kinds(module,key,name,sort) VALUES(?,?,?,?)', [m, e.key, e.value, i]);
          }
          i++;
        }
      }
    });
  }

  static void _przytnijKopie(String katalog, {int zostaw = 3}) {
    final pliki = Directory(katalog).listSync().whereType<File>().toList()
      ..sort((a, b) => b.path.compareTo(a.path));
    for (final f in pliki.skip(zostaw)) {
      try {
        f.deleteSync();
      } catch (_) {}
    }
  }

  void zamknij() => db.close();

  T transakcja<T>(T Function() f) {
    db.execute('BEGIN IMMEDIATE');
    try {
      final r = f();
      db.execute('COMMIT');
      return r;
    } catch (_) {
      db.execute('ROLLBACK');
      rethrow;
    }
  }

  List<Map<String, Object?>> lista(String sql, [List<Object?> p = const []]) =>
      [for (final r in db.select(sql, p)) Map<String, Object?>.from(r)];

  Map<String, Object?>? jeden(String sql, [List<Object?> p = const []]) {
    final r = db.select(sql, p);
    return r.isEmpty ? null : Map<String, Object?>.from(r.first);
  }

  int wykonaj(String sql, [List<Object?> p = const []]) {
    db.execute(sql, p);
    return db.lastInsertRowId;
  }

  int zmienione(String sql, [List<Object?> p = const []]) {
    db.execute(sql, p);
    return db.updatedRows;
  }

  int wstaw(String tabela, Map<String, Object?> wartosci) {
    final k = wartosci.keys.toList();
    db.execute('INSERT INTO $tabela(${k.join(',')}) VALUES(${List.filled(k.length, '?').join(',')})',
        [for (final x in k) wartosci[x]]);
    return db.lastInsertRowId;
  }

  void zmien(String tabela, int id, Map<String, Object?> wartosci) {
    final k = wartosci.keys.toList();
    db.execute('UPDATE $tabela SET ${k.map((e) => '$e=?').join(',')} WHERE id=?', [for (final x in k) wartosci[x], id]);
  }

  Map<String, String> ustawienia() =>
      {for (final r in db.select('SELECT key, value FROM settings')) r['key'] as String: (r['value'] as String?) ?? ''};

  String ustawienie(String k, [String d = '']) =>
      (db.select('SELECT value FROM settings WHERE key=?', [k]).firstOrNull?['value'] as String?) ?? d;

  void ustaw(String k, String v) =>
      db.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', [k, v]);

  /// Migawka bazy do kopii: plik zaszyfrowany nowym, losowym kluczem [kluczKopii]. Jawne dane nie trafiają na dysk.
  Uint8List migawka(String katalogTymczasowy, Uint8List kluczBazy, Uint8List kluczKopii) {
    Directory(katalogTymczasowy).createSync(recursive: true);
    final p = '$katalogTymczasowy/migawka-${DateTime.now().microsecondsSinceEpoch}.db';
    try {
      db.execute('VACUUM INTO ?', [p]);
      final m = otworzPlik(p, kluczBazy);
      try {
        m.execute('PRAGMA journal_mode = DELETE');
        m.execute("PRAGMA hexrekey='${hex(kluczKopii)}'");
      } finally {
        m.close();
      }
      return File(p).readAsBytesSync();
    } finally {
      for (final s in ['', '-wal', '-shm', '-journal']) {
        final f = File('$p$s');
        if (f.existsSync()) f.deleteSync();
      }
    }
  }
}
