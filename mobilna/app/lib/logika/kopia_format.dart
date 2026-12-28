// Format kopii „.nzk” – ten sam kontener co w wersji na komputer (app/kopie.py 1.2.0):
//   nagłówek: NZKOPIA + bajt wersji, sól (16 B), parametry scrypt (n, r, p), początek nonce (8 B),
//   dalej porcje AES-256-GCM po 1 MiB; nonce = początek + numer porcji, dane uwierzytelniane = nagłówek
//   + numer + znacznik ostatniej porcji (obcięcie pliku albo zamiana porcji są wykrywane).
// Wewnątrz jest ZIP. Kopia z telefonu zawiera manifest „Niezapominajka na telefon” i bazę telefonu
// (zaszyfrowaną dodatkowo osobnym, losowym kluczem zapisanym w manifeście). Wersja na komputer jej nie
// wczyta, a telefon nie wczyta kopii z serwera – tak ustalono w zadaniu (dane wielu kont).

import 'dart:convert';
import 'dart:math';
import 'dart:typed_data';

import 'package:archive/archive.dart';
import 'package:crypto/crypto.dart' as hash;
import 'package:pointycastle/export.dart';

final Uint8List magia = Uint8List.fromList([...ascii.encode('NZKOPIA'), 1]);
const int porcja = 1024 * 1024;
const List<int> scryptDomyslnie = [32768, 8, 1];
final int dlugoscNaglowka = magia.length + 16 + 12 + 8;

const String programKopii = 'Niezapominajka na telefon';
const String formatKopii = 'mobilna-1';
const String nazwaBazyWKopii = 'niezapominajka-telefon.db';

class BladKopii implements Exception {
  final String komunikat;
  BladKopii(this.komunikat);
  @override
  String toString() => komunikat;
}

final Random _los = Random.secure();

Uint8List losoweBajty(int n) => Uint8List.fromList(List<int>.generate(n, (_) => _los.nextInt(256)));

Uint8List _u32(int v) => Uint8List(4)..buffer.asByteData().setUint32(0, v);

/// Klucz kopii z hasła (scrypt). Wolne celowo – wywołuj w osobnym wątku (compute).
Uint8List wyprowadzKlucz(String haslo, Uint8List sol, [int n = 32768, int r = 8, int p = 1]) {
  final s = Scrypt()..init(ScryptParameters(n, r, p, 32, sol));
  return s.process(Uint8List.fromList(utf8.encode(haslo)));
}

Uint8List _naglowek(Uint8List sol, Uint8List nonce0, List<int> par) {
  final b = BytesBuilder()
    ..add(magia)
    ..add(sol)
    ..add(_u32(par[0]))
    ..add(_u32(par[1]))
    ..add(_u32(par[2]))
    ..add(nonce0);
  return b.toBytes();
}

Uint8List _aes(bool szyfruj, Uint8List klucz, Uint8List nonce, Uint8List aad, Uint8List dane) {
  final g = GCMBlockCipher(AESEngine())..init(szyfruj, AEADParameters(KeyParameter(klucz), 128, nonce, aad));
  return g.process(dane);
}

/// Szyfruje [dane] w formacie .nzk. [sol] musi być solą, z której wyprowadzono [klucz].
Uint8List zaszyfruj(Uint8List dane, Uint8List klucz, Uint8List sol, {List<int> par = scryptDomyslnie}) {
  final nonce0 = losoweBajty(8);
  final head = _naglowek(sol, nonce0, par);
  final out = BytesBuilder(copy: false)..add(head);
  var i = 0, done = 0;
  while (true) {
    final koniec = (done + porcja) < dane.length ? done + porcja : dane.length;
    final blok = Uint8List.sublistView(dane, done, koniec);
    done = koniec;
    final ostatnia = done >= dane.length;
    final aad = Uint8List.fromList([...head, ..._u32(i), ostatnia ? 1 : 0]);
    final ct = _aes(true, klucz, Uint8List.fromList([...nonce0, ..._u32(i)]), aad, blok);
    out
      ..add(_u32(ct.length))
      ..add(ct);
    i++;
    if (ostatnia) break;
  }
  return out.toBytes();
}

class Naglowek {
  final Uint8List bajty;
  final Uint8List sol;
  final int n, r, p;
  Naglowek(this.bajty, this.sol, this.n, this.r, this.p);
}

Naglowek czytajNaglowek(Uint8List plik) {
  if (plik.length < dlugoscNaglowka) {
    throw BladKopii('To nie jest kopia Niezapominajki (.nzk) albo jest uszkodzona.');
  }
  final head = Uint8List.sublistView(plik, 0, dlugoscNaglowka);
  for (var i = 0; i < magia.length; i++) {
    if (head[i] != magia[i]) throw BladKopii('To nie jest kopia Niezapominajki (.nzk) albo jest uszkodzona.');
  }
  final sol = Uint8List.fromList(head.sublist(magia.length, magia.length + 16));
  final bd = ByteData.sublistView(head, magia.length + 16, magia.length + 28);
  final n = bd.getUint32(0), r = bd.getUint32(4), p = bd.getUint32(8);
  if (!(n >= 1024 && n <= 1048576 && (n & (n - 1)) == 0 && r >= 1 && r <= 32 && p >= 1 && p <= 4)) {
    throw BladKopii('Kopia jest uszkodzona (nieprawidłowy nagłówek).');
  }
  return Naglowek(Uint8List.fromList(head), sol, n, r, p);
}

/// Odszyfrowanie całego pliku. Złe hasło i uszkodzenie dają ten sam komunikat.
Uint8List odszyfruj(Uint8List plik, Uint8List klucz) {
  final h = czytajNaglowek(plik);
  final nonce0 = Uint8List.sublistView(h.bajty, h.bajty.length - 8);
  final zly = BladKopii('Kopia jest uszkodzona albo hasło kopii jest nieprawidłowe.');
  final out = BytesBuilder(copy: false);
  var pos = dlugoscNaglowka, i = 0;
  var koniec = false;
  final bd = ByteData.sublistView(plik);
  while (pos < plik.length) {
    if (koniec || pos + 4 > plik.length) throw zly;
    final ln = bd.getUint32(pos);
    pos += 4;
    if (ln > porcja + 16 || ln < 16 || pos + ln > plik.length) throw zly;
    final ct = Uint8List.sublistView(plik, pos, pos + ln);
    pos += ln;
    Uint8List? blok;
    for (final last in [0, 1]) {
      try {
        blok = _aes(false, klucz, Uint8List.fromList([...nonce0, ..._u32(i)]),
            Uint8List.fromList([...h.bajty, ..._u32(i), last]), ct);
        koniec = last == 1;
        break;
      } on InvalidCipherTextException {
        blok = null;
      }
    }
    if (blok == null) throw zly;
    out.add(blok);
    i++;
  }
  if (!koniec) throw zly;
  return out.toBytes();
}

String sha256Hex(List<int> d) => hash.sha256.convert(d).toString();

/// ZIP z kopią telefonu: manifest + baza.
Uint8List spakuj(Map<String, Object?> manifest, Uint8List baza) {
  final a = Archive()
    ..addFile(ArchiveFile.bytes('manifest.json', utf8.encode(const JsonEncoder.withIndent(' ').convert(manifest))))
    ..addFile(ArchiveFile.bytes(nazwaBazyWKopii, baza));
  return Uint8List.fromList(ZipEncoder().encode(a));
}

/// Sprawdza ZIP z kopii i zwraca (manifest, baza). Odrzuca nadmiarowe i podejrzane wpisy.
(Map<String, dynamic>, Uint8List) rozpakuj(Uint8List zip, {int maxBaza = 4 * 1024 * 1024 * 1024}) {
  Archive a;
  try {
    a = ZipDecoder().decodeBytes(zip, verify: true);
  } catch (_) {
    throw BladKopii('Kopia jest uszkodzona (nieprawidłowe archiwum).');
  }
  final nazwy = a.files.map((f) => f.name).toList();
  if (nazwy.length != 2 || !nazwy.contains('manifest.json') || !nazwy.contains(nazwaBazyWKopii)) {
    throw BladKopii('To nie jest kopia Niezapominajki na telefon. Kopii z komputera lub serwera nie można '
        'wczytać na telefonie.');
  }
  Map<String, dynamic> man;
  try {
    final mf = a.findFile('manifest.json')!;
    if (mf.size > 65536) throw const FormatException();
    man = jsonDecode(utf8.decode(mf.content as List<int>)) as Map<String, dynamic>;
  } catch (_) {
    throw BladKopii('Kopia jest uszkodzona (manifest).');
  }
  if (man['program'] != programKopii || man['format'] != formatKopii) {
    throw BladKopii('To nie jest kopia Niezapominajki na telefon.');
  }
  final bf = a.findFile(nazwaBazyWKopii)!;
  if (bf.size > maxBaza) throw BladKopii('Kopia jest za duża.');
  final baza = Uint8List.fromList(bf.content as List<int>);
  if (sha256Hex(baza) != man['db_sha256']) throw BladKopii('Kopia jest uszkodzona (suma kontrolna bazy).');
  return (man, baza);
}
