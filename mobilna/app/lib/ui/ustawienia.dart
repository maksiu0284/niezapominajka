// Ustawienia: dane firmy, przypomnienia, blokada, biometria, szablony wiadomości, rodzaje terminów.

import 'package:material_ui/material_ui.dart';

import '../dane/natywne.dart';
import '../dane/powiadomienia.dart';
import '../dane/uslugi.dart';
import '../logika/konfiguracja.dart';
import 'blokada.dart';
import 'motyw.dart';
import 'wspolne.dart';

class Ustawienia extends StatefulWidget {
  const Ustawienia({super.key});
  @override
  State<Ustawienia> createState() => _UstawieniaState();
}

class _UstawieniaState extends State<Ustawienia> {
  late final Map<String, TextEditingController> _c;
  bool? _powiadomienia;
  bool _bateria = true;
  int _zaplanowane = 0;
  String _bio = 'brak';

  static const _pola = ['company_name', 'owner_name', 'remind_days', 'urgent_days', 'notify_repeat_days'];

  @override
  void initState() {
    super.initState();
    final b = context.stan.baza;
    _c = {for (final k in _pola) k: TextEditingController(text: b.ustawienie(k))};
    _stan();
  }

  Future<void> _stan() async {
    bool? p;
    var z = 0, b = true, bio = 'brak';
    try {
      p = await Powiadomienia.wlaczone();
      z = await Powiadomienia.zaplanowane();
      b = await Natywne.bezOszczedzania();
      bio = await Natywne.biometriaStan();
    } catch (_) {}
    if (mounted) {
      setState(() {
        _powiadomienia = p;
        _zaplanowane = z;
        _bateria = b;
        _bio = bio;
      });
    }
  }

  Future<void> _zapisz() async {
    final s = context.stan;
    final bledy = <String>[];
    int? n(String k, int min, int max) {
      final v = int.tryParse(_c[k]!.text.trim());
      if (v == null || v < min || v > max) {
        bledy.add('Nieprawidłowa wartość: ${_etykieta(k)} ($min–$max).');
        return null;
      }
      return v;
    }

    final r = n('remind_days', 1, 365), u = n('urgent_days', 0, 60), p = n('notify_repeat_days', 1, 60);
    if (_c['company_name']!.text.trim().isEmpty) bledy.add('Podaj nazwę działalności.');
    if (bledy.isNotEmpty) {
      komunikat(context, bledy.join('\n'));
      return;
    }
    s.baza.ustaw('company_name', _c['company_name']!.text.trim());
    s.baza.ustaw('owner_name', _c['owner_name']!.text.trim());
    s.baza.ustaw('remind_days', '$r');
    s.baza.ustaw('urgent_days', '$u');
    s.baza.ustaw('notify_repeat_days', '$p');
    await s.zmianaTerminow();
    await _stan();
    if (mounted) komunikat(context, 'Zapisano ustawienia.');
  }

  String _etykieta(String k) => switch (k) {
        'company_name' => 'Nazwa działalności',
        'owner_name' => 'Imię i nazwisko (podpis)',
        'remind_days' => 'Przypominaj dni przed terminem',
        'urgent_days' => '„Pilne” na dni przed terminem',
        'notify_repeat_days' => 'Po terminie przypominaj co dni',
        _ => k,
      };

  Future<void> _biometria(bool wlacz) async {
    final s = context.stan;
    if (!wlacz) {
      s.sejf.wylaczBiometrie();
      await Natywne.biometriaWylacz();
      setState(() {});
      return;
    }
    final z = s.sejf.nowyZnacznik();
    final ok = await Natywne.biometriaWlacz(z);
    if (!ok) {
      s.sejf.wylaczBiometrie();
      if (mounted) komunikat(context, 'Nie udało się włączyć biometrii.');
    }
    if (mounted) setState(() {});
  }

  @override
  Widget build(BuildContext context) {
    final s = StanScope.of(context);
    final b = s.baza;
    return Scaffold(
      appBar: AppBar(title: const Text('Ustawienia')),
      body: Formularz(dzieci: [
        Text('Działalność i przypomnienia', style: Theme.of(context).textTheme.titleMedium),
        for (final k in _pola)
          TextField(
            controller: _c[k],
            keyboardType: k.endsWith('days') ? TextInputType.number : TextInputType.text,
            decoration: InputDecoration(labelText: _etykieta(k)),
          ),
        DropdownButtonFormField<String>(
                isExpanded: true,
          initialValue: b.ustawienie('notify_hour', '8'),
          decoration: const InputDecoration(labelText: 'Godzina powiadomień'),
          items: [for (var h = 5; h <= 21; h++) DropdownMenuItem(value: '$h', child: Text('$h:00'))],
          onChanged: (v) => b.ustaw('notify_hour', v ?? '8'),
        ),
        SwitchListTile(
          value: b.ustawienie('leave_carry_first', '1') == '1',
          contentPadding: EdgeInsets.zero,
          title: const Text('Urlop odejmuj najpierw z dni zaległych'),
          onChanged: (v) => setState(() => b.ustaw('leave_carry_first', v ? '1' : '0')),
        ),
        FilledButton(onPressed: _zapisz, child: const Text('Zapisz')),
        const Divider(),
        Text('Powiadomienia', style: Theme.of(context).textTheme.titleMedium),
        if (_powiadomienia == false)
          Baner('Powiadomienia są wyłączone w ustawieniach telefonu.', status: 'overdue', przycisk: 'Włącz', onTap: () async {
            final ok = await Powiadomienia.popros();
            if (!ok) {
              s.zewnetrznaOd = DateTime.now();
              await Powiadomienia.ustawieniaSystemu();
            }
            _stan();
          })
        else if (_powiadomienia == true)
          Baner('Powiadomienia działają. Zaplanowane na najbliższe 60 dni: $_zaplanowane.', status: 'ok'),
        if (!_bateria)
          Baner('Telefon może opóźniać powiadomienia, żeby oszczędzać baterię.', przycisk: 'Ustawienia baterii', onTap: () async {
            s.zewnetrznaOd = DateTime.now();
            await Natywne.ustawieniaBaterii();
          }),
        Text('Treść powiadomień nie zawiera nazwisk ani szczegółów – widać tylko liczbę spraw. Szczegóły są w aplikacji po odblokowaniu.',
            style: TextStyle(color: context.kolory.tekst2)),
        OutlinedButton(
            onPressed: () async {
              await Powiadomienia.probne();
              if (context.mounted) komunikat(context, 'Próbne powiadomienie pojawi się za kilka sekund.');
            },
            child: const Text('Sprawdź powiadomienie')),
        const Divider(),
        Text('Blokada', style: Theme.of(context).textTheme.titleMedium),
        DropdownButtonFormField<String>(
                isExpanded: true,
          initialValue: b.ustawienie('lock_minutes', '3'),
          decoration: const InputDecoration(labelText: 'Zablokuj po bezczynności'),
          items: const [
            DropdownMenuItem(value: '1', child: Text('1 minuta')),
            DropdownMenuItem(value: '3', child: Text('3 minuty')),
            DropdownMenuItem(value: '5', child: Text('5 minut')),
            DropdownMenuItem(value: '10', child: Text('10 minut')),
          ],
          onChanged: (v) => b.ustaw('lock_minutes', v ?? '3'),
        ),
        Text('Aplikacja blokuje się też zawsze po wyjściu z niej.', style: TextStyle(color: context.kolory.tekst2)),
        if (_bio == 'dostepna' || _bio == 'niezapisana' || s.sejf.biometriaWlaczona)
          SwitchListTile(
            value: s.sejf.biometriaWlaczona,
            contentPadding: EdgeInsets.zero,
            title: const Text('Odblokowanie odciskiem palca lub twarzą'),
            subtitle: Text(_bio == 'niezapisana'
                ? 'Najpierw dodaj odcisk palca lub twarz w ustawieniach telefonu.'
                : 'Po zmianie odcisków lub twarzy w telefonie trzeba będzie wpisać PIN i włączyć ponownie.'),
            onChanged: _bio == 'niezapisana' && !s.sejf.biometriaWlaczona ? null : _biometria,
          ),
        OutlinedButton(
            onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const NowyPin())),
            child: const Text('Zmień PIN')),
        const Divider(),
        Text('Pozostałe', style: Theme.of(context).textTheme.titleMedium),
        ListTile(
            contentPadding: EdgeInsets.zero,
            leading: const Icon(Icons.category_outlined),
            title: const Text('Rodzaje terminów'),
            onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const RodzajeTerminow()))),
        ListTile(
            contentPadding: EdgeInsets.zero,
            leading: const Icon(Icons.message_outlined),
            title: const Text('Szablony SMS i e-mail'),
            onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const Szablony()))),
        const Divider(),
        OutlinedButton(
          style: OutlinedButton.styleFrom(foregroundColor: Theme.of(context).colorScheme.error),
          onPressed: () => wyczyscDialog(context),
          child: const Text('Wyczyść aplikację (usuń wszystkie dane)'),
        ),
      ]),
    );
  }
}

class Szablony extends StatefulWidget {
  const Szablony({super.key});
  @override
  State<Szablony> createState() => _SzablonyState();
}

class _SzablonyState extends State<Szablony> {
  static const _k = {'template_sms': 'SMS', 'template_email_subject': 'Temat e-maila', 'template_email_body': 'Treść e-maila'};
  static const _dom = {'template_sms': szablonSms, 'template_email_subject': szablonTematu, 'template_email_body': szablonEmail};
  late final Map<String, TextEditingController> _c = {
    for (final k in _k.keys) k: TextEditingController(text: context.stan.baza.ustawienie(k, _dom[k]!))
  };

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Szablony wiadomości')),
        body: Formularz(dzieci: [
          Text('Pola: {osoba} {firma} {sprawa} {obiekt} {termin} {ile} {nadawca}', style: TextStyle(color: context.kolory.tekst2)),
          for (final e in _k.entries)
            TextField(
                controller: _c[e.key],
                minLines: e.key == 'template_email_subject' ? 1 : 3,
                maxLines: null,
                decoration: InputDecoration(labelText: e.value)),
          FilledButton(
              onPressed: () {
                for (final k in _k.keys) {
                  context.stan.baza.ustaw(k, _c[k]!.text.trim().isEmpty ? _dom[k]! : _c[k]!.text);
                }
                Navigator.pop(context);
                komunikat(context, 'Zapisano szablony.');
              },
              child: const Text('Zapisz')),
          TextButton(
              onPressed: () => setState(() {
                    for (final k in _k.keys) {
                      _c[k]!.text = _dom[k]!;
                    }
                  }),
              child: const Text('Przywróć domyślne')),
        ]),
      );
}

class RodzajeTerminow extends StatefulWidget {
  const RodzajeTerminow({super.key});
  @override
  State<RodzajeTerminow> createState() => _RodzajeTerminowState();
}

class _RodzajeTerminowState extends State<RodzajeTerminow> {
  String _m = 'employees';

  Future<void> _edytuj(Wiersz? r) async {
    final n = TextEditingController(text: (r?['name'] as String?) ?? '');
    final co = TextEditingController(text: '${r?['interval_value'] ?? ''}');
    var j = (r?['interval_unit'] as String?) ?? 'months';
    String? blad;
    final u = context.u;
    await showDialog(
      context: context,
      builder: (c) => StatefulBuilder(
        builder: (c, set) => AlertDialog(
          title: Text(r == null ? 'Nowy rodzaj' : 'Rodzaj terminu'),
          content: SingleChildScrollView(
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              TextField(controller: n, decoration: const InputDecoration(labelText: 'Nazwa')),
              const SizedBox(height: 8),
              TextField(
                  controller: co,
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(labelText: 'Domyślnie powtarzaj co (puste = nie)')),
              const SizedBox(height: 8),
              DropdownButtonFormField<String>(
                isExpanded: true,
                initialValue: j,
                items: [for (final e in jednostki.entries) DropdownMenuItem(value: e.key, child: Text(e.value))],
                onChanged: (v) => j = v ?? 'months',
              ),
              if (blad != null) Text(blad!, style: TextStyle(color: Theme.of(c).colorScheme.error)),
            ]),
          ),
          actions: [
            if (r != null)
              TextButton(
                  onPressed: () {
                    final e = u.usunRodzaj(r['id'] as int);
                    if (e != null) {
                      set(() => blad = e);
                    } else {
                      Navigator.pop(c);
                    }
                  },
                  child: const Text('Usuń')),
            TextButton(onPressed: () => Navigator.pop(c), child: const Text('Anuluj')),
            FilledButton(
                onPressed: () {
                  final e = u.zapiszRodzaj(_m, r?['id'] as int?, n.text, liczba(co.text), j);
                  if (e != null) {
                    set(() => blad = e);
                  } else {
                    Navigator.pop(c);
                  }
                },
                child: const Text('Zapisz')),
          ],
        ),
      ),
    );
    setState(() {});
  }

  @override
  Widget build(BuildContext context) {
    final lista = context.u.rodzaje(_m).where((r) => r['name'] != rodzajTerminuUrlopu).toList();
    return Scaffold(
      appBar: AppBar(title: const Text('Rodzaje terminów')),
      floatingActionButton: FloatingActionButton(onPressed: () => _edytuj(null), tooltip: 'Dodaj', child: const Icon(Icons.add)),
      body: Tresc(dzieci: [
        Wrap(spacing: 8, runSpacing: 8, children: [
          for (final e in moduly.entries)
            ChoiceChip(label: Text(e.value.etykieta), selected: _m == e.key, onSelected: (_) => setState(() => _m = e.key)),
        ]),
        const SizedBox(height: 8),
        for (final r in lista)
          Card(
            child: ListTile(
              title: Text(r['name'] as String),
              subtitle: r['interval_value'] == null ? null : Text('co ${r['interval_value']} ${jednostki[r['interval_unit']]}'),
              onTap: () => _edytuj(r),
            ),
          ),
      ]),
    );
  }
}
