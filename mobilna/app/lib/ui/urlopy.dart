// Urlopy i nieobecności: wpisy, limity, liczniki (zasady z wersji na komputer).

import 'package:material_ui/material_ui.dart';

import '../dane/uslugi.dart';
import '../logika/daty.dart';
import '../logika/konfiguracja.dart';
import '../logika/urlopy.dart';
import 'motyw.dart';
import 'wspolne.dart';

class Urlopy extends StatefulWidget {
  const Urlopy({super.key});
  @override
  State<Urlopy> createState() => _UrlopyState();
}

class _UrlopyState extends State<Urlopy> {
  int _rok = dzisiaj().year;

  @override
  Widget build(BuildContext context) {
    final s = StanScope.of(context);
    final prac = s.u.obiekty('employees');
    final wpisy = s.u.urlopy(rok: _rok);
    return Scaffold(
      appBar: AppBar(title: const Text('Urlopy')),
      floatingActionButton: prac.isEmpty
          ? null
          : FloatingActionButton.extended(
              onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const FormularzUrlopu())),
              icon: const Icon(Icons.add),
              label: const Text('Urlop')),
      body: Tresc(dzieci: [
        Row(children: [
          IconButton(onPressed: () => setState(() => _rok--), icon: const Icon(Icons.chevron_left), tooltip: 'Poprzedni rok'),
          Expanded(child: Text('$_rok', textAlign: TextAlign.center, style: Theme.of(context).textTheme.titleLarge)),
          IconButton(onPressed: () => setState(() => _rok++), icon: const Icon(Icons.chevron_right), tooltip: 'Następny rok'),
        ]),
        if (prac.isEmpty) const Pusto('Najpierw dodaj pracowników.'),
        Sekcja('Pozostało urlopu', [
          for (final p in prac) _Licznik(p, _rok),
        ]),
        Sekcja('Wpisy w roku $_rok', [
          if (wpisy.isEmpty) const Pusto('Brak wpisów.'),
          for (final w in wpisy) KafelekUrlopu(w, pokazPracownika: true),
        ]),
      ]),
    );
  }
}

class _Licznik extends StatelessWidget {
  final Wiersz p;
  final int rok;
  const _Licznik(this.p, this.rok);
  @override
  Widget build(BuildContext context) {
    final l = context.u.licznikUrlopow(p['id'] as int, rok);
    return Card(
      child: ListTile(
        title: Text(nazwaObiektu('employees', p)),
        subtitle: Text(opisLicznika(l)),
        trailing: IconButton(
            tooltip: 'Limit na rok $rok', icon: const Icon(Icons.tune), onPressed: () => limitDialog(context, p['id'] as int, rok)),
      ),
    );
  }
}

String opisLicznika(Licznik l) {
  if (!l.ustawiony && l.zalegle == 0) return 'Limit na ${l.rok} nie jest ustawiony.';
  final t = StringBuffer('Pozostało ${l.pozostalo} z ${l.razem} dni');
  if (l.zalegle > 0) t.write(' (w tym zaległe: ${l.zalegleZostalo} z ${l.zalegle})');
  t.write('. Wykorzystane: ${l.wykorzystane}, zaplanowane: ${l.zaplanowane}.');
  t.write(' Na żądanie: ${l.naZadanieWykorzystane}/${l.naZadanie}.');
  if (l.naZadaniePonad) t.write(' Przekroczono limit na żądanie!');
  if (l.pozostalo < 0) t.write(' Przekroczono roczny limit!');
  return t.toString();
}

class KafelekUrlopu extends StatelessWidget {
  final Wiersz w;
  final bool pokazPracownika;
  const KafelekUrlopu(this.w, {super.key, this.pokazPracownika = false});
  @override
  Widget build(BuildContext context) {
    final r = rodzajeUrlopow[w['kind']] ?? rodzajeUrlopow['inny']!;
    final dni = (w['days'] as List).length;
    return Card(
      child: ListTile(
        leading: CircleAvatar(
            backgroundColor: context.kolory.moduly['employees']!.$2,
            child: Text(r.kod, style: TextStyle(color: context.kolory.moduly['employees']!.$1, fontWeight: FontWeight.w700))),
        title: Text(pokazPracownika ? '${w['first_name']} ${w['last_name']} – ${r.etykieta}' : r.etykieta),
        subtitle: Text('${w['when']} (${slowoDni(dni)})${(w['note'] as String?)?.isNotEmpty == true ? '\n${w['note']}' : ''}'),
        onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => FormularzUrlopu(id: w['id'] as int))),
      ),
    );
  }
}

class UrlopyPracownika extends StatelessWidget {
  final int pracownik;
  const UrlopyPracownika(this.pracownik, {super.key});
  @override
  Widget build(BuildContext context) {
    final s = StanScope.of(context);
    final rok = dzisiaj().year;
    final l = s.u.licznikUrlopow(pracownik, rok);
    final wpisy = s.u.urlopy(pracownik: pracownik, rok: rok);
    return Sekcja('Urlopy $rok', [
      Text(opisLicznika(l), style: TextStyle(color: context.kolory.tekst2)),
      const SizedBox(height: 6),
      if (wpisy.isEmpty) const Pusto('Brak wpisów w tym roku.'),
      for (final w in wpisy) KafelekUrlopu(w),
      Wrap(spacing: 8, children: [
        OutlinedButton.icon(
            icon: const Icon(Icons.add),
            label: const Text('Urlop / nieobecność'),
            onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => FormularzUrlopu(pracownik: pracownik)))),
        OutlinedButton.icon(
            icon: const Icon(Icons.tune), label: Text('Limit $rok'), onPressed: () => limitDialog(context, pracownik, rok)),
      ]),
    ]);
  }
}

Future<void> limitDialog(BuildContext context, int pracownik, int rok) async {
  final u = context.u;
  final l = u.limity(pracownik)[rok];
  final dni = TextEditingController(text: '${l?.dni ?? ''}');
  final nz = TextEditingController(text: '${l?.naZadanie ?? urlopNaZadanieDomyslnie}');
  final zal = TextEditingController(text: l?.zalegle == null ? '' : '${l!.zalegle}');
  final auto = u.licznikUrlopow(pracownik, rok).zalegleAuto;
  String? blad;
  final ok = await showDialog<bool>(
    context: context,
    builder: (c) => StatefulBuilder(
      builder: (c, set) => AlertDialog(
        title: Text('Limit urlopu $rok'),
        content: SingleChildScrollView(
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            TextField(controller: dni, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Dni w roku (np. 20 lub 26)')),
            const SizedBox(height: 8),
            TextField(controller: nz, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'W tym na żądanie')),
            const SizedBox(height: 8),
            TextField(
                controller: zal,
                keyboardType: TextInputType.number,
                decoration: InputDecoration(labelText: 'Zaległe z lat poprzednich', helperText: 'Puste = liczone samo ($auto).')),
            if (blad != null) Text(blad!, style: TextStyle(color: Theme.of(c).colorScheme.error)),
          ]),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Anuluj')),
          FilledButton(
              onPressed: () {
                final d = liczba(dni.text), n = liczba(nz.text);
                final z = zal.text.trim().isEmpty ? null : liczba(zal.text);
                if (d == null || d < 0 || d > 366 || n == null || n < 0 || n > 366 || (zal.text.trim().isNotEmpty && (z == null || z < 0))) {
                  set(() => blad = 'Podaj liczby od 0 do 366.');
                  return;
                }
                Navigator.pop(c, true);
              },
              child: const Text('Zapisz')),
        ],
      ),
    ),
  );
  if (ok == true && context.mounted) {
    u.zapiszLimit(pracownik, rok, liczba(dni.text)!, liczba(nz.text)!, zal.text.trim().isEmpty ? null : liczba(zal.text));
    context.stan.zmianaTerminow();
  }
}

class FormularzUrlopu extends StatefulWidget {
  final int? id;
  final int? pracownik;
  const FormularzUrlopu({super.key, this.id, this.pracownik});
  @override
  State<FormularzUrlopu> createState() => _FormularzUrlopuState();
}

class _FormularzUrlopuState extends State<FormularzUrlopu> {
  int? _prac;
  String _rodzaj = 'wypoczynkowy';
  final Set<String> _dni = {};
  bool _robocze = true;
  bool _przypomnij = false;
  final _notatka = TextEditingController(), _ileDni = TextEditingController(text: '7');
  List<String> _bledy = [];

  @override
  void initState() {
    super.initState();
    _prac = widget.pracownik;
    if (widget.id != null) {
      final w = context.u.urlop(widget.id!);
      if (w != null) {
        _prac = w['employee_id'] as int;
        _rodzaj = w['kind'] as String;
        _dni.addAll((w['days'] as List).cast<String>());
        _notatka.text = (w['note'] as String?) ?? '';
        if (w['term_id'] != null) {
          final t = context.u.b.jeden('SELECT remind_days FROM terms WHERE id=?', [w['term_id']]);
          _przypomnij = t != null;
          _ileDni.text = '${t?['remind_days'] ?? 7}';
        }
      }
    }
  }

  Future<void> _dodajZakres() async {
    final z = await showDateRangePicker(
      context: context,
      firstDate: DateTime(2000),
      lastDate: DateTime(2100, 12, 31),
      initialEntryMode: DatePickerEntryMode.calendarOnly,
    );
    if (z == null) return;
    final dni = dniZakresu(DateTime.utc(z.start.year, z.start.month, z.start.day), DateTime.utc(z.end.year, z.end.month, z.end.day),
        tylkoRobocze: _robocze);
    setState(() => _dni.addAll(dni));
  }

  Future<void> _zapisz() async {
    if (_prac == null) {
      setState(() => _bledy = ['Wybierz pracownika.']);
      return;
    }
    final b = context.u.zapiszUrlop(widget.id, _prac!, _rodzaj, _dni.toList(), _notatka.text.trim().isEmpty ? null : _notatka.text.trim(),
        przypomnij: _przypomnij, dniPrzed: liczba(_ileDni.text));
    if (b.isNotEmpty) {
      setState(() => _bledy = b);
      return;
    }
    await context.stan.zmianaTerminow();
    if (mounted) Navigator.pop(context);
  }

  @override
  Widget build(BuildContext context) {
    final prac = context.u.obiekty('employees');
    final posort = _dni.toList()..sort();
    final sw = posort.isEmpty ? <String, String>{} : {for (final y in posort.map((d) => int.parse(d.substring(0, 4))).toSet()) ...swieta(y)};
    return Scaffold(
      appBar: AppBar(title: Text(widget.id == null ? 'Nowy urlop' : 'Urlop'), actions: [
        if (widget.id != null)
          IconButton(
              tooltip: 'Usuń',
              icon: const Icon(Icons.delete_outline),
              onPressed: () async {
                if (await potwierdz(context, 'Usunąć wpis?', 'Dni wrócą do puli urlopu.')) {
                  if (!context.mounted) return;
                  context.u.usunUrlop(widget.id!);
                  await context.stan.zmianaTerminow();
                  if (context.mounted) Navigator.pop(context);
                }
              }),
      ]),
      body: Formularz(dzieci: [
        Bledy(_bledy),
        DropdownButtonFormField<int>(
          initialValue: _prac,
          isExpanded: true,
          decoration: const InputDecoration(labelText: 'Pracownik *'),
          items: [for (final p in prac) DropdownMenuItem(value: p['id'] as int, child: Text(nazwaObiektu('employees', p)))],
          onChanged: (v) => setState(() => _prac = v),
        ),
        DropdownButtonFormField<String>(
          initialValue: _rodzaj,
          isExpanded: true,
          decoration: const InputDecoration(labelText: 'Rodzaj *'),
          items: [
            for (final e in rodzajeUrlopow.entries)
              DropdownMenuItem(value: e.key, child: Text('${e.value.etykieta}${e.value.limit ? '' : ' (poza limitem)'}')),
          ],
          onChanged: (v) => setState(() => _rodzaj = v ?? 'wypoczynkowy'),
        ),
        SwitchListTile(
            value: _robocze,
            contentPadding: EdgeInsets.zero,
            title: const Text('Pomijaj soboty, niedziele i święta'),
            onChanged: (v) => setState(() => _robocze = v)),
        OutlinedButton.icon(onPressed: _dodajZakres, icon: const Icon(Icons.date_range), label: const Text('Dodaj dni z kalendarza')),
        Text(posort.isEmpty ? 'Nie zaznaczono dni.' : 'Dni: ${posort.length} – ${opisDni(posort)}',
            style: TextStyle(color: context.kolory.tekst2)),
        Wrap(spacing: 6, runSpacing: 6, children: [
          for (final d in posort)
            InputChip(
              label: Text('${formatDaty(d).substring(0, 5)}${sw.containsKey(d) ? ' (święto)' : ''}'),
              onDeleted: () => setState(() => _dni.remove(d)),
            ),
        ]),
        TextField(controller: _notatka, decoration: const InputDecoration(labelText: 'Notatka')),
        SwitchListTile(
            value: _przypomnij,
            contentPadding: EdgeInsets.zero,
            title: const Text('Przypomnij przed urlopem'),
            onChanged: (v) => setState(() => _przypomnij = v)),
        if (_przypomnij)
          TextField(
              controller: _ileDni, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Ile dni wcześniej')),
        FilledButton(onPressed: _zapisz, child: const Text('Zapisz')),
      ]),
    );
  }
}
