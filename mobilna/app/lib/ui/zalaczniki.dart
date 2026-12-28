// Załączniki: zapisywane w zaszyfrowanej bazie. Zdjęcia aplikacja pokazuje sama; inne pliki otwiera
// przez plik tymczasowy usuwany przy blokadzie i przy starcie.

import 'dart:io';

import 'package:file_picker/file_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../dane/natywne.dart';
import '../logika/daty.dart';
import '../logika/konfiguracja.dart';
import '../logika/pliki.dart';
import 'wspolne.dart';

class SekcjaZalacznikow extends StatelessWidget {
  final String modul;
  final int? obiekt, termin, historia, usterka;
  final bool kategorie;
  final String tytul;
  const SekcjaZalacznikow(
      {super.key,
      required this.modul,
      this.obiekt,
      this.termin,
      this.historia,
      this.usterka,
      this.kategorie = false,
      this.tytul = 'Załączniki i zdjęcia'});

  @override
  Widget build(BuildContext context) {
    final s = StanScope.of(context);
    final lista = s.u.zalaczniki(modul: modul, obiekt: obiekt, termin: termin, historia: historia, usterka: usterka);
    return Sekcja(tytul, [
      if (lista.isEmpty) const Pusto('Brak plików.'),
      for (final a in lista)
        Card(
          child: ListTile(
            leading: Icon(zdjecia.contains(rozszerzenie(a['original_name'] as String))
                ? Icons.image_outlined
                : Icons.insert_drive_file_outlined),
            title: Text(a['original_name'] as String, overflow: TextOverflow.ellipsis, maxLines: 2),
            subtitle: Text([
              if (a['category'] != null) kategoriePlikow[a['category']] ?? '',
              rozmiarCzytelny(a['size'] as int? ?? 0),
              formatDaty(a['uploaded_at']),
            ].where((e) => e.isNotEmpty).join(' · ')),
            onTap: () => otworzZalacznik(context, a['id'] as int),
            trailing: PopupMenuButton<String>(
              onSelected: (v) async {
                if (v == 'zapisz') await zapiszZalacznik(context, a['id'] as int);
                if (v == 'usun' && context.mounted) {
                  if (await potwierdz(context, 'Usunąć plik?', '${a['original_name']}')) {
                    s.u.usunZalacznik(a['id'] as int);
                    s.zmianaTerminow();
                  }
                }
              },
              itemBuilder: (_) => const [
                PopupMenuItem(value: 'zapisz', child: Text('Zapisz kopię pliku…')),
                PopupMenuItem(value: 'usun', child: Text('Usuń')),
              ],
            ),
          ),
        ),
      Wrap(spacing: 8, children: [
        OutlinedButton.icon(
            onPressed: () => _dodaj(context, FileType.any), icon: const Icon(Icons.attach_file), label: const Text('Dodaj plik')),
        OutlinedButton.icon(
            onPressed: () => _dodaj(context, FileType.image), icon: const Icon(Icons.photo_outlined), label: const Text('Zdjęcie')),
      ]),
    ]);
  }

  Future<void> _dodaj(BuildContext context, FileType typ) async {
    final s = context.stan;
    String? kat;
    if (kategorie) {
      kat = await showDialog<String>(
          context: context,
          builder: (c) => SimpleDialog(title: const Text('Rodzaj dokumentu'), children: [
                for (final e in kategoriePlikow.entries)
                  SimpleDialogOption(onPressed: () => Navigator.pop(c, e.key), child: Text(e.value)),
              ]));
      if (kat == null) return;
    }
    s.zewnetrznaOd = DateTime.now();
    final pliki = await FilePicker.pickFiles(type: typ);
    if (pliki.isEmpty || !context.mounted) return;
    final bledy = <String>[];
    var dodane = 0;
    try {
      for (final p in pliki) {
        try {
          final dane = await p.xFile.readAsBytes();
          s.u.dodajZalacznik(p.name, dane,
              modul: modul, obiekt: obiekt, termin: termin, historia: historia, usterka: usterka, kategoria: kat);
          dodane++;
        } on PlikOdrzucony catch (e) {
          bledy.add(e.komunikat);
        }
      }
    } finally {
      await s.wyczyscTymczasowe(); // kopie plików zrobione przez systemowy wybór plików
    }
    s.zmianaTerminow();
    if (context.mounted) {
      komunikat(context, [if (dodane > 0) 'Dodano plików: $dodane.', ...bledy].join('\n'));
    }
  }
}

Future<void> otworzZalacznik(BuildContext context, int id) async {
  final s = context.stan;
  final d = s.u.daneZalacznika(id);
  if (d == null) return;
  final (nazwa, mime, dane) = d;
  final ext = rozszerzenie(nazwa);
  if (zdjecia.contains(ext) && zgodnaZawartosc(ext, dane)) {
    await Navigator.push(
        context,
        MaterialPageRoute(
            builder: (_) => Scaffold(
                  appBar: AppBar(title: Text(nazwa)),
                  body: InteractiveViewer(maxScale: 8, child: Center(child: Image.memory(dane, fit: BoxFit.contain))),
                )));
    return;
  }
  if (!context.mounted) return;
  final ok = await potwierdz(
      context,
      'Otworzyć w innej aplikacji?',
      'Plik „$nazwa” zostanie przekazany do aplikacji wybranej w telefonie (np. przeglądarki PDF). '
          'Kopia robocza zostanie usunięta przy zablokowaniu Niezapominajki.',
      tak: 'Otwórz');
  if (!ok) return;
  final dir = Directory('${s.katalogTymczasowy}/otwarte')..createSync(recursive: true);
  final f = File('${dir.path}/${czystaNazwa(nazwa)}');
  await f.writeAsBytes(dane, flush: true);
  s.zewnetrznaOd = DateTime.now();
  final otwarto = await Natywne.otworzPlik(f.path, mime);
  if (!otwarto && context.mounted) {
    komunikat(context, 'Brak aplikacji do otwarcia tego pliku. Użyj „Zapisz kopię pliku”.');
  }
}

Future<void> zapiszZalacznik(BuildContext context, int id) async {
  final s = context.stan;
  final d = s.u.daneZalacznika(id);
  if (d == null) return;
  s.zewnetrznaOd = DateTime.now();
  final uri = await FilePicker.saveFile(fileName: d.$1, bytes: d.$3, mimeType: d.$2);
  if (uri != null && context.mounted) komunikat(context, 'Zapisano kopię pliku.');
}

