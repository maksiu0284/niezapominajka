// Kopia zapasowa: tylko na polecenie, zaszyfrowana hasłem, zapisywana w miejscu wybranym przez użytkownika.

import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../logika/daty.dart';
import 'kreator.dart' show ocenHasloKopii;
import 'motyw.dart';
import 'wspolne.dart';

class KopiaEkran extends StatefulWidget {
  const KopiaEkran({super.key});
  @override
  State<KopiaEkran> createState() => _KopiaEkranState();
}

class _KopiaEkranState extends State<KopiaEkran> {
  bool _praca = false;

  Future<void> _utworz() async {
    final s = context.stan;
    setState(() => _praca = true);
    try {
      final plik = await s.utworzKopie();
      final t = DateTime.now();
      String d(int v) => v.toString().padLeft(2, '0');
      final nazwa = 'niezapominajka-telefon-${t.year}${d(t.month)}${d(t.day)}-${d(t.hour)}${d(t.minute)}.nzk';
      s.zewnetrznaOd = DateTime.now();
      final uri = await FilePicker.saveFile(fileName: nazwa, bytes: plik, mimeType: 'application/octet-stream');
      if (!mounted) return;
      if (uri != null) {
        s.kopiaZapisana();
        komunikat(context, 'Zapisano i sprawdzono kopię ($nazwa, ${rozmiarCzytelny(plik.length)}).');
      } else {
        komunikat(context, 'Nie zapisano kopii.');
      }
    } catch (e) {
      if (mounted) komunikat(context, 'Nie udało się utworzyć kopii: $e');
    } finally {
      if (mounted) setState(() => _praca = false);
    }
  }

  Future<void> _zmienHaslo() async {
    final a = TextEditingController(), b = TextEditingController();
    String? blad;
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => StatefulBuilder(
        builder: (c, set) => AlertDialog(
          title: const Text('Nowe hasło kopii'),
          content: SingleChildScrollView(
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              const Text('Nowe hasło dotyczy kolejnych kopii. Starsze kopie nadal otwiera poprzednie hasło.'),
              TextField(controller: a, obscureText: true, decoration: const InputDecoration(labelText: 'Nowe hasło (min. 10 znaków)')),
              TextField(controller: b, obscureText: true, decoration: const InputDecoration(labelText: 'Powtórz')),
              if (blad != null) Text(blad!, style: TextStyle(color: Theme.of(c).colorScheme.error)),
            ]),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Anuluj')),
            FilledButton(
                onPressed: () {
                  final e = ocenHasloKopii(a.text) ?? (a.text != b.text ? 'Hasła się różnią.' : null);
                  if (e != null) {
                    set(() => blad = e);
                  } else {
                    Navigator.pop(c, true);
                  }
                },
                child: const Text('Zapisz')),
          ],
        ),
      ),
    );
    if (ok == true && mounted) {
      setState(() => _praca = true);
      await context.stan.ustawHasloKopii(a.text);
      if (mounted) {
        setState(() => _praca = false);
        komunikat(context, 'Zmieniono hasło kopii. Utwórz teraz nową kopię.');
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = StanScope.of(context);
    final dni = s.dniOdKopii;
    return Scaffold(
      appBar: AppBar(title: const Text('Kopia zapasowa')),
      body: Formularz(dzieci: [
        if (dni == null)
          const Baner('Nie ma jeszcze żadnej kopii. Zgubiony lub zepsuty telefon bez kopii oznacza utratę danych.',
              status: 'overdue')
        else
          Baner('Ostatnia kopia: ${formatDaty(s.baza.ustawienie('backup_last'))} (${dni == 0 ? 'dziś' : '${slowoDni(dni)} temu'}).',
              status: s.przypomnijOKopii ? 'urgent' : 'ok'),
        Text('Kopia jest zaszyfrowana hasłem kopii (AES-256-GCM, klucz ze scrypt). Zapisz ją poza telefonem, '
            'np. na pendrive, w komputerze albo w chmurze – bez hasła nikt jej nie odczyta. '
            'Dane aplikacji nie trafiają do automatycznej kopii Google ani iCloud.',
            style: TextStyle(color: context.kolory.tekst2)),
        FilledButton.icon(
            onPressed: _praca ? null : _utworz,
            icon: const Icon(Icons.save_alt),
            label: Text(_praca ? 'Pracuję… (szyfrowanie trwa chwilę)' : 'Utwórz kopię i wybierz miejsce zapisu')),
        if (_praca) const LinearProgressIndicator(),
        OutlinedButton.icon(
            onPressed: _praca ? null : () => przywrocKopieDialog(context),
            icon: const Icon(Icons.restore),
            label: const Text('Przywróć z kopii')),
        OutlinedButton.icon(onPressed: _praca ? null : _zmienHaslo, icon: const Icon(Icons.key), label: const Text('Zmień hasło kopii')),
        DropdownButtonFormField<String>(
                isExpanded: true,
          initialValue: s.baza.ustawienie('backup_remind_days', '30'),
          decoration: const InputDecoration(labelText: 'Przypominaj o kopii'),
          items: const [
            DropdownMenuItem(value: '7', child: Text('co tydzień')),
            DropdownMenuItem(value: '14', child: Text('co 2 tygodnie')),
            DropdownMenuItem(value: '30', child: Text('co miesiąc')),
          ],
          onChanged: (v) {
            s.baza.ustaw('backup_remind_days', v ?? '30');
            setState(() {});
          },
        ),
      ]),
    );
  }
}

/// Wybór pliku .nzk, hasło, pełne sprawdzenie i przywrócenie.
Future<void> przywrocKopieDialog(BuildContext context) async {
  final s = context.stan;
  s.zewnetrznaOd = DateTime.now();
  final pliki = await FilePicker.pickFiles(type: FileType.any);
  if (pliki.isEmpty || !context.mounted) return;
  Uint8List dane;
  try {
    dane = await pliki.first.xFile.readAsBytes();
  } catch (e) {
    if (context.mounted) komunikat(context, 'Nie udało się odczytać pliku.');
    return;
  } finally {
    await s.wyczyscTymczasowe();
  }
  if (!context.mounted) return;
  final haslo = TextEditingController();
  final ok = await showDialog<bool>(
    context: context,
    builder: (c) => AlertDialog(
      title: const Text('Przywróć z kopii'),
      content: SingleChildScrollView(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          Text('Plik: ${pliki.first.name} (${rozmiarCzytelny(dane.length)}).\n\n'
              'Obecne dane w telefonie zostaną zastąpione danymi z kopii. Przed zamianą aplikacja sprawdzi cały plik '
              'i zachowa lokalną kopię obecnych danych.'),
          TextField(controller: haslo, obscureText: true, autofocus: true, decoration: const InputDecoration(labelText: 'Hasło kopii')),
        ]),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Anuluj')),
        FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Przywróć')),
      ],
    ),
  );
  if (ok != true || !context.mounted) return;
  showDialog(
      context: context,
      barrierDismissible: false,
      builder: (_) => const AlertDialog(
          content: Row(children: [CircularProgressIndicator(), SizedBox(width: 16), Expanded(child: Text('Sprawdzam i przywracam…'))])));
  String? blad;
  try {
    await s.przywroc(dane, haslo.text);
  } catch (e) {
    blad = e.toString();
  }
  if (!context.mounted) return;
  Navigator.of(context, rootNavigator: true).pop();
  if (blad != null) {
    komunikat(context, blad);
  } else {
    Navigator.of(context).popUntil((r) => r.isFirst);
  }
}
