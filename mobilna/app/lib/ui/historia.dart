// Historia serwisowa pojazdów i maszyn.

import 'package:material_ui/material_ui.dart';

import '../dane/uslugi.dart';
import '../logika/daty.dart';
import '../logika/konfiguracja.dart';
import 'motyw.dart';
import 'wspolne.dart';
import 'zalaczniki.dart';

class SekcjaHistorii extends StatelessWidget {
  final String modul;
  final int obiekt;
  const SekcjaHistorii(this.modul, this.obiekt, {super.key});
  @override
  Widget build(BuildContext context) {
    final s = StanScope.of(context);
    final wpisy = s.u.historia(modul, obiekt);
    final rodzaje = s.u.rodzajeWpisow(modul);
    final rok = '${dzisiaj().year}';
    final kosztRok = wpisy.where((w) => (w['done_on'] as String).startsWith(rok)).fold<double>(0, (a, w) => a + ((w['cost'] as num?) ?? 0));
    final kosztRazem = wpisy.fold<double>(0, (a, w) => a + ((w['cost'] as num?) ?? 0));
    final zLicznikiem = wpisy.where((w) => w['meter'] != null).toList();
    return Sekcja('Historia serwisowa', [
      if (wpisy.isNotEmpty)
        Text(
            'Koszty $rok: ${kwotaTekst(kosztRok)} zł · razem: ${kwotaTekst(kosztRazem)} zł'
            '${zLicznikiem.isEmpty ? '' : ' · ostatni ${licznik[modul]!.$1.toLowerCase()}: ${zLicznikiem.first['meter']} ${licznik[modul]!.$2}'}',
            style: TextStyle(color: context.kolory.tekst2)),
      if (wpisy.isEmpty) const Pusto('Brak wpisów.'),
      for (final w in wpisy.take(30))
        Card(
          child: ListTile(
            title: Text('${formatDaty(w['done_on'])} · ${rodzaje[w['kind']] ?? rodzajeHistorii[w['kind']] ?? w['kind']}'),
            subtitle: Text([
              if ((w['description'] as String?)?.isNotEmpty == true) w['description'],
              if (w['meter'] != null) '${w['meter']} ${licznik[modul]!.$2}',
              if (w['cost'] != null) '${kwotaTekst(w['cost'])} zł',
              if ((w['contractor'] as String?)?.isNotEmpty == true) w['contractor'],
            ].join(' · ')),
            onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => FormularzWpisu(modul, obiekt, id: w['id'] as int))),
          ),
        ),
      if (wpisy.length > 30) Pusto('Pokazano 30 z ${wpisy.length} wpisów. Pełna historia jest w eksporcie.'),
      OutlinedButton.icon(
          icon: const Icon(Icons.add),
          label: const Text('Wpis w historii'),
          onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => FormularzWpisu(modul, obiekt)))),
    ]);
  }
}

class FormularzWpisu extends StatefulWidget {
  final String modul;
  final int obiekt;
  final int? id;
  const FormularzWpisu(this.modul, this.obiekt, {super.key, this.id});
  @override
  State<FormularzWpisu> createState() => _FormularzWpisuState();
}

class _FormularzWpisuState extends State<FormularzWpisu> {
  final _klucz = GlobalKey<FormState>();
  String? _data = iso(dzisiaj());
  String _rodzaj = 'serwis';
  String? _wynik;
  final _opis = TextEditingController(), _licznik = TextEditingController(), _wyk = TextEditingController();
  final _koszt = TextEditingController(), _fakt = TextEditingController();
  List<String> _bledy = [];
  Wiersz? _w;

  @override
  void initState() {
    super.initState();
    if (widget.id != null) {
      _w = context.u.b.jeden('SELECT * FROM service_history WHERE id=?', [widget.id]);
      final w = _w;
      if (w != null) {
        _data = w['done_on'] as String;
        _rodzaj = w['kind'] as String;
        _wynik = w['result'] as String?;
        _opis.text = (w['description'] as String?) ?? '';
        _licznik.text = '${w['meter'] ?? ''}';
        _wyk.text = (w['contractor'] as String?) ?? '';
        _koszt.text = kwotaTekst(w['cost']);
        _fakt.text = (w['invoice'] as String?) ?? '';
      }
    }
  }

  void _zapisz() {
    if (!_klucz.currentState!.validate()) return;
    String? t(TextEditingController c) => c.text.trim().isEmpty ? null : c.text.trim();
    final d = <String, Object?>{
      'module': widget.modul,
      'object_id': widget.obiekt,
      'done_on': _data,
      'kind': _rodzaj,
      'meter': liczba(_licznik.text),
      'description': t(_opis),
      'contractor': t(_wyk),
      'cost': kwota(_koszt.text),
      'invoice': t(_fakt),
      'result': _wynik,
    };
    final (id, b) = context.u.zapiszWpis(widget.id, d);
    if (b.isNotEmpty) {
      setState(() => _bledy = b);
      return;
    }
    final ostrz = context.u.ostrzezenieLicznika(widget.modul, widget.obiekt, id, _data!, liczba(_licznik.text));
    context.stan.zmianaTerminow();
    Navigator.pop(context);
    komunikat(context, ostrz == null ? 'Zapisano wpis.' : 'Zapisano. Uwaga: $ostrz');
  }

  @override
  Widget build(BuildContext context) {
    final rodzaje = context.u.rodzajeWpisow(widget.modul);
    if (!rodzaje.containsKey(_rodzaj)) _rodzaj = rodzaje.keys.first;
    return Scaffold(
      appBar: AppBar(title: Text(widget.id == null ? 'Nowy wpis' : 'Wpis w historii'), actions: [
        if (widget.id != null)
          IconButton(
              tooltip: 'Usuń',
              icon: const Icon(Icons.delete_outline),
              onPressed: () async {
                if (await potwierdz(context, 'Usunąć wpis?', 'Usunięte zostaną też jego dokumenty.')) {
                  if (!context.mounted) return;
                  context.u.usunWpis(widget.id!);
                  context.stan.zmianaTerminow();
                  Navigator.pop(context);
                }
              }),
      ]),
      body: Formularz(klucz: _klucz, dzieci: [
        Bledy(_bledy),
        PoleDaty(etykieta: 'Data', wartosc: _data, wymagane: true, zmiana: (v) => _data = v),
        DropdownButtonFormField<String>(
                isExpanded: true,
          initialValue: _rodzaj,
          decoration: const InputDecoration(labelText: 'Rodzaj *'),
          items: [for (final e in rodzaje.entries) DropdownMenuItem(value: e.key, child: Text(e.value))],
          onChanged: (v) => _rodzaj = v ?? _rodzaj,
        ),
        TextFormField(controller: _opis, minLines: 2, maxLines: null, decoration: const InputDecoration(labelText: 'Opis')),
        TextFormField(
            controller: _licznik,
            keyboardType: TextInputType.number,
            decoration: InputDecoration(labelText: '${licznik[widget.modul]!.$1} (${licznik[widget.modul]!.$2})'),
            validator: (v) => (v ?? '').trim().isNotEmpty && liczba(v!) == null ? 'Podaj liczbę całkowitą.' : null),
        TextFormField(controller: _wyk, decoration: const InputDecoration(labelText: 'Wykonawca')),
        TextFormField(
            controller: _koszt,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            decoration: const InputDecoration(labelText: 'Koszt (zł)'),
            validator: (v) => (v ?? '').trim().isNotEmpty && kwota(v!) == null ? 'Nieprawidłowa kwota.' : null),
        TextFormField(controller: _fakt, decoration: const InputDecoration(labelText: 'Faktura / dokument')),
        DropdownButtonFormField<String>(
                isExpanded: true,
          initialValue: _wynik,
          decoration: const InputDecoration(labelText: 'Wynik (przeglądy, badania)'),
          items: [
            const DropdownMenuItem(value: null, child: Text('—')),
            for (final e in wynikiHistorii.entries) DropdownMenuItem(value: e.key, child: Text(e.value)),
          ],
          onChanged: (v) => _wynik = v,
        ),
        FilledButton(onPressed: _zapisz, child: const Text('Zapisz')),
        if (widget.id != null) SekcjaZalacznikow(modul: widget.modul, obiekt: widget.obiekt, historia: widget.id, tytul: 'Dokumenty wpisu'),
      ]),
    );
  }
}
