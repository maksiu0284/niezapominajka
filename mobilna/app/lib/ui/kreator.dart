// Pierwsze uruchomienie: nazwa działalności, PIN, hasło kopii. Bez konta i e-maila.

import 'package:material_ui/material_ui.dart';

import '../dane/powiadomienia.dart';
import '../dane/sejf.dart';
import 'kopia.dart';
import 'motyw.dart';
import 'wspolne.dart';

String? ocenHasloKopii(String h) {
  if (h.length < 10) return 'Hasło kopii musi mieć co najmniej 10 znaków.';
  if (RegExp(r'^(.)\1+$').hasMatch(h)) return 'Hasło kopii jest zbyt proste.';
  return null;
}

class Kreator extends StatefulWidget {
  const Kreator({super.key});
  @override
  State<Kreator> createState() => _KreatorState();
}

class _KreatorState extends State<Kreator> {
  final _firma = TextEditingController(), _osoba = TextEditingController();
  final _pin = TextEditingController(), _pin2 = TextEditingController();
  final _kopia = TextEditingController(), _kopia2 = TextEditingController();
  List<String> _bledy = [];
  bool _zapis = false;

  Future<void> _zacznij() async {
    final e = <String>[];
    if (_firma.text.trim().isEmpty) e.add('Podaj nazwę działalności.');
    final p = ocenPin(_pin.text);
    if (p != null) e.add(p);
    if (_pin.text != _pin2.text) e.add('PIN-y się różnią.');
    final k = ocenHasloKopii(_kopia.text);
    if (k != null) e.add(k);
    if (_kopia.text != _kopia2.text) e.add('Hasła kopii się różnią.');
    if (_kopia.text.isNotEmpty && _kopia.text == _pin.text) e.add('Hasło kopii musi być inne niż PIN.');
    setState(() => _bledy = e);
    if (e.isNotEmpty) return;
    setState(() => _zapis = true);
    final s = context.stan;
    s.baza.ustaw('pin_numeric', RegExp(r'^\d+$').hasMatch(_pin.text) ? '1' : '0');
    await s.zakonczKreator(firma: _firma.text, wlasciciel: _osoba.text, pin: _pin.text, hasloKopii: _kopia.text);
    try {
      if (!const bool.fromEnvironment('NZK_TEST')) await Powiadomienia.popros();
      await s.zmianaTerminow();
    } catch (_) {}
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Witaj w Niezapominajce')),
      body: Formularz(dzieci: [
        Text('Wersja na telefon dla jednej osoby. Wszystkie dane zostają w tym telefonie, zaszyfrowane. '
            'Aplikacja nie łączy się z internetem.', style: TextStyle(color: context.kolory.tekst2)),
        Bledy(_bledy),
        TextField(controller: _firma, decoration: const InputDecoration(labelText: 'Nazwa działalności *')),
        TextField(
            controller: _osoba,
            decoration: const InputDecoration(labelText: 'Imię i nazwisko (podpis w wiadomościach)', helperText: 'Nieobowiązkowe.')),
        const Divider(),
        Text('PIN lub hasło aplikacji', style: Theme.of(context).textTheme.titleMedium),
        TextField(
            controller: _pin,
            obscureText: true,
            decoration: const InputDecoration(labelText: 'PIN (min. 6 cyfr) lub hasło (min. 8 znaków) *')),
        TextField(controller: _pin2, obscureText: true, decoration: const InputDecoration(labelText: 'Powtórz PIN *')),
        const Divider(),
        Text('Hasło kopii zapasowej', style: Theme.of(context).textTheme.titleMedium),
        Text('Szyfruje kopie (.nzk). Zapisz je w bezpiecznym miejscu – bez niego kopii nie da się odczytać, '
            'a zgubiony telefon bez kopii oznacza utratę danych.',
            style: TextStyle(color: context.kolory.tekst2)),
        TextField(controller: _kopia, obscureText: true, decoration: const InputDecoration(labelText: 'Hasło kopii (min. 10 znaków) *')),
        TextField(controller: _kopia2, obscureText: true, decoration: const InputDecoration(labelText: 'Powtórz hasło kopii *')),
        FilledButton(onPressed: _zapis ? null : _zacznij, child: Text(_zapis ? 'Przygotowuję…' : 'Zacznij')),
        const Divider(),
        OutlinedButton.icon(
          icon: const Icon(Icons.restore),
          label: const Text('Mam kopię z innego telefonu – przywróć'),
          onPressed: _zapis ? null : () => przywrocKopieDialog(context),
        ),
      ]),
    );
  }
}
