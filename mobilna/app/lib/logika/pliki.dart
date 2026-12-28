// Sprawdzanie załączników i importowanych plików – jak w wersji na komputer (app/files.py).
// Typ pliku wynika z rozszerzenia z listy dozwolonych i z pierwszych bajtów zawartości.

import 'dart:convert';
import 'dart:typed_data';

import 'konfiguracja.dart';

const Map<String, String> mimeWgRozszerzenia = {
  '.pdf': 'application/pdf',
  '.doc': 'application/msword',
  '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  '.xls': 'application/vnd.ms-excel',
  '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
  '.ppt': 'application/vnd.ms-powerpoint',
  '.pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
  '.odt': 'application/vnd.oasis.opendocument.text',
  '.ods': 'application/vnd.oasis.opendocument.spreadsheet',
  '.odp': 'application/vnd.oasis.opendocument.presentation',
  '.rtf': 'application/rtf',
  '.txt': 'text/plain',
  '.csv': 'text/csv',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.png': 'image/png',
  '.gif': 'image/gif',
  '.webp': 'image/webp',
  '.heic': 'image/heic',
  '.heif': 'image/heif',
};

const Set<String> zablokowane = {
  '.svg', '.svgz', '.htm', '.html', '.xhtml', '.xht', '.shtml', '.xml', '.xsl', '.js', '.mjs', //
  '.hta', '.php', '.swf', '.mht', '.mhtml', '.apk', '.exe', '.sh', '.bat'
};

/// Zdjęcia, które aplikacja pokazuje sama (bez innych aplikacji).
const Set<String> zdjecia = {'.jpg', '.jpeg', '.png', '.gif', '.webp'};

const Set<String> _heif = {'heic', 'heix', 'hevc', 'hevx', 'heim', 'heis', 'mif1', 'msf1', 'heif', 'avif'};

String rozszerzenie(String nazwa) {
  final n = nazwa.split(RegExp(r'[\\/]')).last;
  final i = n.lastIndexOf('.');
  return i <= 0 ? '' : n.substring(i).toLowerCase();
}

bool _zaczyna(Uint8List d, List<int> p, [int od = 0]) {
  if (d.length < od + p.length) return false;
  for (var i = 0; i < p.length; i++) {
    if (d[od + i] != p[i]) return false;
  }
  return true;
}

bool _tekst(Uint8List d) {
  final probka = d.length > 65536 ? d.sublist(0, 65536) : d;
  if (probka.contains(0)) return false;
  try {
    utf8.decode(probka);
    return true;
  } on FormatException {
    // cp1250: każdy bajt poza kilkoma niezdefiniowanymi jest poprawny
    const niezdefiniowane = {0x81, 0x83, 0x88, 0x90, 0x98};
    return !probka.any(niezdefiniowane.contains);
  }
}

bool zgodnaZawartosc(String ext, Uint8List d) {
  switch (ext) {
    case '.jpg':
    case '.jpeg':
      return _zaczyna(d, [0xff, 0xd8, 0xff]);
    case '.png':
      return _zaczyna(d, [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
    case '.gif':
      return _zaczyna(d, ascii.encode('GIF87a')) || _zaczyna(d, ascii.encode('GIF89a'));
    case '.webp':
      return _zaczyna(d, ascii.encode('RIFF')) && _zaczyna(d, ascii.encode('WEBP'), 8);
    case '.heic':
    case '.heif':
      return d.length >= 12 && _zaczyna(d, ascii.encode('ftyp'), 4) && _heif.contains(latin1.decode(d.sublist(8, 12)));
    case '.pdf':
      return _zaczyna(d, ascii.encode('%PDF-'));
    case '.docx':
    case '.xlsx':
    case '.pptx':
    case '.odt':
    case '.ods':
    case '.odp':
      return _zaczyna(d, [0x50, 0x4b, 0x03, 0x04]);
    case '.doc':
    case '.xls':
    case '.ppt':
      return _zaczyna(d, [0xd0, 0xcf, 0x11, 0xe0, 0xa1, 0xb1, 0x1a, 0xe1]);
    case '.rtf':
      return _zaczyna(d, ascii.encode('{\\rtf'));
    case '.txt':
    case '.csv':
      return _tekst(d);
  }
  return false;
}

class PlikOdrzucony implements Exception {
  final String komunikat;
  PlikOdrzucony(this.komunikat);
  @override
  String toString() => komunikat;
}

/// Zwraca typ MIME albo zgłasza [PlikOdrzucony] z komunikatem dla użytkownika.
String sprawdzPlik(String nazwa, Uint8List dane) {
  final ext = rozszerzenie(nazwa);
  if (dane.isEmpty) throw PlikOdrzucony('Plik $nazwa jest pusty.');
  if (dane.length > maxZalacznikMb * 1024 * 1024) {
    throw PlikOdrzucony('Plik $nazwa jest większy niż $maxZalacznikMb MB.');
  }
  if (zablokowane.contains(ext) || !mimeWgRozszerzenia.containsKey(ext)) {
    throw PlikOdrzucony('Niedozwolony typ pliku: $nazwa');
  }
  if (!zgodnaZawartosc(ext, dane)) {
    throw PlikOdrzucony('Zawartość pliku $nazwa nie pasuje do jego rozszerzenia ($ext). Plik odrzucono.');
  }
  return mimeWgRozszerzenia[ext]!;
}

/// Bezpieczna nazwa pliku: bez ścieżki i znaków sterujących.
String czystaNazwa(String nazwa) {
  var n = nazwa.split(RegExp(r'[\\/]')).last.replaceAll(RegExp(r'[\x00-\x1f<>:"|?*]'), '_').trim();
  if (n.length > 120) {
    final ext = rozszerzenie(n);
    n = n.substring(0, 120 - ext.length) + ext;
  }
  return n.isEmpty ? 'plik' : n;
}

// ---------- historia serwisowa: podpowiedź rodzaju wpisu (app/history.py) ----------

final RegExp _pomin = RegExp(r'ubezpiecz|leasing|(^|[^\p{L}\d_])rat[ay]($|[^\p{L}\d_])|(^|[^\p{L}\d_])oc($|[^\p{L}\d_])|'
    r'(^|[^\p{L}\d_])ac($|[^\p{L}\d_])|podat|opłat|polis|abonament|winiet', unicode: true);
final List<(String, RegExp)> _rodzaje = [
  ('udt', RegExp(r'(^|[^\p{L}\d_])udt($|[^\p{L}\d_])|dozor', unicode: true)),
  ('opony', RegExp(r'opon|(^|[^\p{L}\d_])kół($|[^\p{L}\d_])|(^|[^\p{L}\d_])koła($|[^\p{L}\d_])', unicode: true)),
  ('naprawa', RegExp(r'napraw|awari|remont|usterk')),
  ('serwis', RegExp(r'serwis|konserwac|(^|[^\p{L}\d_])olej', unicode: true)),
  ('przeglad', RegExp(r'przegląd|badani')),
];

/// (rodzaj wpisu, czy domyślnie zapisać do historii) na podstawie rodzaju sprawy w terminie.
(String, bool) podpowiedzHistorii(String? rodzaj, Iterable<String> dostepne) {
  final c = (rodzaj ?? '').toLowerCase();
  var kind = 'inne';
  for (final (k, rx) in _rodzaje) {
    if (dostepne.contains(k) && rx.hasMatch(c)) {
      kind = k;
      break;
    }
  }
  return (kind, !_pomin.hasMatch(c));
}
