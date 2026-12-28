// Eksport do CSV (średnik, UTF-8 z BOM) i do Excela (.xlsx) – z ochroną przed formułami jak na komputerze.

import 'dart:convert';
import 'dart:typed_data';

import 'package:archive/archive.dart';

const _formula = ['=', '+', '-', '@', '\t', '\r'];

Object csvBezpieczne(Object? v) {
  if (v == null) return '';
  if (v is String && _formula.any(v.startsWith)) return "'$v";
  return v;
}

String _pole(Object v) {
  final s = v.toString();
  if (s.contains(';') || s.contains('"') || s.contains('\n') || s.contains('\r')) {
    return '"${s.replaceAll('"', '""')}"';
  }
  return s;
}

Uint8List doCsv(List<String> naglowki, List<List<Object?>> wiersze) {
  final b = StringBuffer('\ufeff');
  b.write('${naglowki.map((h) => _pole(csvBezpieczne(h))).join(';')}\r\n');
  for (final r in wiersze) {
    b.write('${r.map((v) => _pole(csvBezpieczne(v))).join(';')}\r\n');
  }
  return Uint8List.fromList(utf8.encode(b.toString()));
}

String _xml(String s) => s
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll(RegExp(r'[\x00-\x08\x0b\x0c\x0e-\x1f]'), '');

String _kol(int i) {
  var s = '';
  i++;
  while (i > 0) {
    final m = (i - 1) % 26;
    s = String.fromCharCode(65 + m) + s;
    i = (i - 1) ~/ 26;
  }
  return s;
}

/// Plik Excela z jednym lub kilkoma arkuszami. Teksty zawsze jako tekst (bez formuł).
Uint8List doXlsx(List<(String, List<String>, List<List<Object?>>)> arkusze) {
  final a = Archive();
  void plik(String n, String t) => a.addFile(ArchiveFile.bytes(n, utf8.encode(t)));
  final nazwy = <String>[];
  for (final (t, _, _) in arkusze) {
    var n = t.replaceAll(RegExp(r'[\[\]:*?/\\]'), ' ');
    if (n.length > 31) n = n.substring(0, 31);
    nazwy.add(n);
  }
  plik('[Content_Types].xml',
      '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
      '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
      '<Default Extension="xml" ContentType="application/xml"/>'
      '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
      '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
      '${[for (var i = 0; i < arkusze.length; i++) '<Override PartName="/xl/worksheets/sheet${i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'].join()}'
      '</Types>');
  plik('_rels/.rels',
      '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
      '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>');
  plik('xl/workbook.xml',
      '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
      '${[for (var i = 0; i < nazwy.length; i++) '<sheet name="${_xml(nazwy[i])}" sheetId="${i + 1}" r:id="rId${i + 1}"/>'].join()}'
      '</sheets></workbook>');
  plik('xl/_rels/workbook.xml.rels',
      '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
      '${[for (var i = 0; i < nazwy.length; i++) '<Relationship Id="rId${i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet${i + 1}.xml"/>'].join()}'
      '<Relationship Id="rId${nazwy.length + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
      '</Relationships>');
  plik('xl/styles.xml',
      '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
      '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font></fonts>'
      '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
      '<fill><patternFill patternType="solid"><fgColor rgb="FF2F4A55"/></patternFill></fill></fills>'
      '<borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs>'
      '<cellXfs count="2"><xf/><xf fontId="1" fillId="2" applyFont="1" applyFill="1"/></cellXfs></styleSheet>');
  for (var i = 0; i < arkusze.length; i++) {
    final (_, nag, wiersze) = arkusze[i];
    final s = StringBuffer(
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
        '<cols>');
    for (var c = 0; c < nag.length; c++) {
      var w = nag[c].length;
      for (final r in wiersze.take(500)) {
        final l = (c < r.length ? r[c]?.toString() ?? '' : '').length;
        if (l > w) w = l;
      }
      s.write('<col min="${c + 1}" max="${c + 1}" width="${(w + 2).clamp(6, 60)}" customWidth="1"/>');
    }
    s.write('</cols><sheetData>');
    void wiersz(int nr, List<Object?> r, {bool naglowek = false}) {
      s.write('<row r="$nr">');
      for (var c = 0; c < r.length; c++) {
        final v = r[c];
        final ref = '${_kol(c)}$nr';
        final st = naglowek ? ' s="1"' : '';
        if (v == null) {
          s.write('<c r="$ref"$st/>');
        } else if (v is num) {
          s.write('<c r="$ref"$st><v>$v</v></c>');
        } else {
          s.write('<c r="$ref" t="inlineStr"$st><is><t xml:space="preserve">${_xml(v.toString())}</t></is></c>');
        }
      }
      s.write('</row>');
    }

    wiersz(1, nag, naglowek: true);
    for (var r = 0; r < wiersze.length; r++) {
      wiersz(r + 2, wiersze[r]);
    }
    s.write('</sheetData></worksheet>');
    plik('xl/worksheets/sheet${i + 1}.xml', s.toString());
  }
  return Uint8List.fromList(ZipEncoder().encode(a));
}
