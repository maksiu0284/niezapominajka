// Ekran blokady, nowy PIN i wyczyszczenie aplikacji (zapomniany PIN – bez ukrytego wejścia).

import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../dane/natywne.dart';
import '../dane/sejf.dart';
import 'motyw.dart';
import 'wspolne.dart';

class Blokada extends StatefulWidget {
  const Blokada({super.key});
  @override
  State<Blokada> createState() => _BlokadaState();
}

class _BlokadaState extends State<Blokada> {
  final _pin = TextEditingController();
  String? _blad;
  bool _sprawdzam = false;
  int _czekaj = 0;
  Timer? _t;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _odliczaj();
      if (context.stan.sejf.biometriaWlaczona && _czekaj == 0) _biometria();
    });
  }

  @override
  void dispose() {
    _t?.cancel();
    _pin.dispose();
    super.dispose();
  }

  void _odliczaj() {
    _t?.cancel();
    setState(() => _czekaj = context.stan.sejf.czekaj());
    if (_czekaj > 0) {
      _t = Timer.periodic(const Duration(seconds: 1), (_) {
        final c = context.stan.sejf.czekaj();
        setState(() => _czekaj = c);
        if (c == 0) _t?.cancel();
      });
    }
  }

  Future<void> _zatwierdz() async {
    if (_sprawdzam || _czekaj > 0 || _pin.text.isEmpty) return;
    setState(() => _sprawdzam = true);
    final s = context.stan;
    final ok = await s.sejf.sprawdz(_pin.text);
    if (!mounted) return;
    _pin.clear();
    setState(() => _sprawdzam = false);
    if (ok) {
      s.odblokuj();
    } else {
      setState(() => _blad = 'Nieprawidłowy PIN lub hasło (błędnych prób: ${s.sejf.bledy}).');
      _odliczaj();
    }
  }

  Future<void> _biometria() async {
    final s = context.stan;
    final (z, blad) = await Natywne.biometriaOdczyt();
    if (!mounted) return;
    if (z != null && s.sejf.znacznikZgodny(z)) {
      s.odblokuj();
    } else if (blad == 'uniewazniony') {
      s.sejf.wylaczBiometrie();
      await Natywne.biometriaWylacz();
      setState(() => _blad = 'W telefonie zmieniono odciski palców lub twarz. Odblokowanie biometrią zostało wyłączone – '
          'wpisz PIN i włącz je ponownie w ustawieniach.');
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = StanScope.of(context);
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 420),
              child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                Center(child: ClipRRect(borderRadius: BorderRadius.circular(18), child: Image.asset('assets/ikona.png', width: 80))),
                const SizedBox(height: 12),
                Text('Niezapominajka', textAlign: TextAlign.center, style: Theme.of(context).textTheme.headlineSmall),
                Text(s.baza.ustawienie('company_name'), textAlign: TextAlign.center, style: TextStyle(color: context.kolory.wyciszony)),
                const SizedBox(height: 24),
                TextField(
                  controller: _pin,
                  autofocus: !s.sejf.biometriaWlaczona,
                  obscureText: true,
                  enabled: _czekaj == 0 && !_sprawdzam,
                  keyboardType: s.baza.ustawienie('pin_numeric', '1') == '1' ? TextInputType.number : TextInputType.visiblePassword,
                  decoration: const InputDecoration(labelText: 'PIN lub hasło aplikacji'),
                  onSubmitted: (_) => _zatwierdz(),
                ),
                const SizedBox(height: 12),
                if (_czekaj > 0)
                  Baner('Zbyt wiele błędnych prób. Następna próba za $_czekaj s.', status: 'overdue')
                else if (_blad != null)
                  Baner(_blad!, status: 'overdue'),
                FilledButton(onPressed: _czekaj > 0 || _sprawdzam ? null : _zatwierdz, child: Text(_sprawdzam ? 'Sprawdzam…' : 'Odblokuj')),
                if (s.sejf.biometriaWlaczona) ...[
                  const SizedBox(height: 8),
                  OutlinedButton.icon(
                      onPressed: _czekaj > 0 ? null : _biometria,
                      icon: const Icon(Icons.fingerprint),
                      label: const Text('Odcisk palca lub twarz')),
                ],
                const SizedBox(height: 24),
                TextButton(onPressed: () => wyczyscDialog(context, zapomniany: true), child: const Text('Nie pamiętam PIN-u')),
              ]),
            ),
          ),
        ),
      ),
    );
  }
}

/// Zapomniany PIN: jedyna droga to wyczyszczenie aplikacji i przywrócenie kopii zapasowej.
Future<void> wyczyscDialog(BuildContext context, {bool zapomniany = false}) async {
  final c = TextEditingController();
  final ok = await showDialog<bool>(
    context: context,
    builder: (d) => StatefulBuilder(
      builder: (d, set) => AlertDialog(
        title: Text(zapomniany ? 'Zapomniany PIN' : 'Wyczyść aplikację'),
        content: SingleChildScrollView(
          child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('${zapomniany ? 'Aplikacja nie ma ukrytego wejścia ani kodu odzyskiwania. ' : ''}'
                'Wyczyszczenie usuwa wszystkie dane z tego telefonu i klucz szyfrujący. Dane wrócą tylko z kopii zapasowej '
                '(.nzk) i jej hasła.\n\nAby potwierdzić, wpisz: WYCZYŚĆ'),
            const SizedBox(height: 8),
            TextField(controller: c, onChanged: (_) => set(() {}), decoration: const InputDecoration(labelText: 'Potwierdzenie')),
          ]),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(d, false), child: const Text('Anuluj')),
          FilledButton(
              style: FilledButton.styleFrom(backgroundColor: Theme.of(d).colorScheme.error),
              onPressed: c.text.trim().toUpperCase() == 'WYCZYŚĆ' ? () => Navigator.pop(d, true) : null,
              child: const Text('Wyczyść wszystko')),
        ],
      ),
    ),
  );
  if (ok == true && context.mounted) {
    await context.stan.wyczyscWszystko();
  }
}

class BladStartu extends StatelessWidget {
  final String tekst;
  const BladStartu(this.tekst, {super.key});
  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Niezapominajka')),
        body: Formularz(dzieci: [
          Baner(tekst, status: 'overdue'),
          OutlinedButton(onPressed: () => wyczyscDialog(context), child: const Text('Wyczyść aplikację')),
        ]),
      );
}

/// Ustawienie nowego PIN-u (po przywróceniu kopii albo zmiana w ustawieniach).
class NowyPin extends StatefulWidget {
  final bool poPrzywroceniu;
  const NowyPin({super.key, this.poPrzywroceniu = false});
  @override
  State<NowyPin> createState() => _NowyPinState();
}

class _NowyPinState extends State<NowyPin> {
  final _a = TextEditingController(), _b = TextEditingController();
  List<String> _bledy = [];
  bool _zapis = false;

  Future<void> _zapisz() async {
    final e = <String>[];
    final o = ocenPin(_a.text);
    if (o != null) e.add(o);
    if (_a.text != _b.text) e.add('PIN-y się różnią.');
    setState(() => _bledy = e);
    if (e.isNotEmpty) return;
    setState(() => _zapis = true);
    final s = context.stan;
    await s.sejf.ustawPin(_a.text);
    s.baza.ustaw('pin_numeric', RegExp(r'^\d+$').hasMatch(_a.text) ? '1' : '0');
    if (!mounted) return;
    if (widget.poPrzywroceniu) {
      s.odblokuj();
    } else {
      Navigator.pop(context);
      komunikat(context, 'Zmieniono PIN.');
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: Text(widget.poPrzywroceniu ? 'Ustaw PIN dla tego telefonu' : 'Zmień PIN')),
        body: Formularz(dzieci: [
          if (widget.poPrzywroceniu)
            const Baner('Dane przywrócono z kopii. PIN i biometria należą do telefonu, więc ustaw nowy PIN.', status: 'ok'),
          Bledy(_bledy),
          TextField(
              controller: _a,
              obscureText: true,
              decoration: const InputDecoration(labelText: 'Nowy PIN (min. 6 cyfr) lub hasło (min. 8 znaków)')),
          TextField(controller: _b, obscureText: true, decoration: const InputDecoration(labelText: 'Powtórz')),
          FilledButton(onPressed: _zapis ? null : _zapisz, child: const Text('Zapisz PIN')),
        ]),
      );
}
