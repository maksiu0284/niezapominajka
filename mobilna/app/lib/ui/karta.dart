// Karta pracownika / pojazdu / maszyny i formularz danych.

import 'package:material_ui/material_ui.dart';

import '../dane/uslugi.dart';
import '../logika/daty.dart';
import '../logika/konfiguracja.dart';
import 'historia.dart';
import 'motyw.dart';
import 'termin.dart';
import 'urlopy.dart';
import 'usterki.dart';
import 'wspolne.dart';
import 'zalaczniki.dart';

export 'zalaczniki.dart' show SekcjaZalacznikow;

class KartaObiektu extends StatefulWidget {
  final String modul;
  final int id;
  const KartaObiektu(this.modul, this.id, {super.key});
  @override
  State<KartaObiektu> createState() => _KartaObiektuState();
}

class _KartaObiektuState extends State<KartaObiektu> {
  bool _wykonane = false;

  @override
  Widget build(BuildContext context) {
    final s = StanScope.of(context);
    final m = moduly[widget.modul]!;
    final r = s.u.obiekt(widget.modul, widget.id);
    if (r == null) return Scaffold(appBar: AppBar(), body: const Pusto('Ten wpis został usunięty.'));
    final terminy = s.u.terminyObiektu(widget.modul, widget.id, wykonane: _wykonane);
    final prac = s.u.mapaObiektow('employees');
    return Scaffold(
      appBar: AppBar(title: Text(nazwaObiektu(widget.modul, r)), actions: [
        IconButton(
            tooltip: 'Edytuj',
            icon: const Icon(Icons.edit_outlined),
            onPressed: () => Navigator.push(
                context, MaterialPageRoute(builder: (_) => FormularzObiektu(modul: widget.modul, id: widget.id)))),
        IconButton(
            tooltip: 'Usuń',
            icon: const Icon(Icons.delete_outline),
            onPressed: () async {
              if (await potwierdz(context, 'Usunąć ${m.pojedynczo.toLowerCase()}?',
                  'Usunięte zostaną też wszystkie terminy, załączniki${modulyHistorii.contains(widget.modul) ? ', historia serwisowa i usterki' : widget.modul == 'employees' ? ' i urlopy' : ''}. Tego nie da się cofnąć.')) {
                s.u.usunObiekt(widget.modul, widget.id);
                await s.zmianaTerminow();
                if (context.mounted) Navigator.pop(context);
              }
            }),
      ]),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () => Navigator.push(
            context, MaterialPageRoute(builder: (_) => FormularzTerminu(modul: widget.modul, obiekt: widget.id))),
        icon: const Icon(Icons.add_alarm),
        label: const Text('Termin'),
      ),
      body: Tresc(dzieci: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(12),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Row(children: [
                IkonaModulu(widget.modul),
                const SizedBox(width: 10),
                Expanded(child: Text(m.pojedynczo, style: TextStyle(color: context.kolory.wyciszony))),
              ]),
              const SizedBox(height: 8),
              for (final p in m.pola)
                if (r[p.nazwa] != null && '${r[p.nazwa]}'.isNotEmpty)
                  Padding(
                    padding: const EdgeInsets.symmetric(vertical: 3),
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text(p.etykieta, style: TextStyle(color: context.kolory.wyciszony, fontSize: 12)),
                      SelectableText(switch (p.typ) {
                        'date' => formatDaty(r[p.nazwa]),
                        'employee' => nazwaObiektu('employees', prac[r[p.nazwa]]),
                        _ => '${r[p.nazwa]}',
                      }),
                    ]),
                  ),
            ]),
          ),
        ),
        Sekcja('Terminy', [
          SegmentedButton<bool>(
            segments: const [ButtonSegment(value: false, label: Text('Otwarte')), ButtonSegment(value: true, label: Text('Wykonane'))],
            selected: {_wykonane},
            onSelectionChanged: (v) => setState(() => _wykonane = v.first),
          ),
          const SizedBox(height: 6),
          if (terminy.isEmpty) Pusto(_wykonane ? 'Brak wykonanych terminów.' : 'Brak otwartych terminów.'),
          for (final t in terminy)
            KafelekTerminu(t,
                pokazObiekt: false,
                onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => SzczegolyTerminu(t.id)))),
        ]),
        if (widget.modul == 'employees') UrlopyPracownika(widget.id),
        if (modulyHistorii.contains(widget.modul)) ...[
          SekcjaHistorii(widget.modul, widget.id),
          SekcjaUsterek(widget.modul, widget.id),
        ],
        SekcjaZalacznikow(modul: widget.modul, obiekt: widget.id, kategorie: widget.modul == 'employees'),
      ]),
    );
  }
}

class FormularzObiektu extends StatefulWidget {
  final String modul;
  final int? id;
  const FormularzObiektu({super.key, required this.modul, this.id});
  @override
  State<FormularzObiektu> createState() => _FormularzObiektuState();
}

class _FormularzObiektuState extends State<FormularzObiektu> {
  final _klucz = GlobalKey<FormState>();
  final Map<String, TextEditingController> _c = {};
  final Map<String, String?> _w = {};
  List<String> _bledy = [];

  @override
  void initState() {
    super.initState();
    final r = widget.id == null ? null : context.u.obiekt(widget.modul, widget.id!);
    for (final p in moduly[widget.modul]!.pola) {
      final v = r?[p.nazwa]?.toString() ?? '';
      if (p.typ == 'date' || p.typ == 'employee') {
        _w[p.nazwa] = v.isEmpty ? null : v;
      } else {
        _c[p.nazwa] = TextEditingController(text: v);
      }
    }
  }

  @override
  void dispose() {
    for (final c in _c.values) {
      c.dispose();
    }
    super.dispose();
  }

  void _zapisz() {
    if (!_klucz.currentState!.validate()) return;
    final dane = {for (final e in _c.entries) e.key: e.value.text, for (final e in _w.entries) e.key: e.value ?? ''};
    final (id, bledy) = context.u.zapiszObiekt(widget.modul, widget.id, dane);
    if (bledy.isNotEmpty) {
      setState(() => _bledy = bledy);
      return;
    }
    context.stan.zmianaTerminow();
    if (widget.id == null) {
      Navigator.pushReplacement(context, MaterialPageRoute(builder: (_) => KartaObiektu(widget.modul, id!)));
    } else {
      Navigator.pop(context);
    }
  }

  @override
  Widget build(BuildContext context) {
    final m = moduly[widget.modul]!;
    final prac = context.u.obiekty('employees');
    return Scaffold(
      appBar: AppBar(title: Text(widget.id == null ? m.nowy : 'Edycja: ${m.pojedynczo.toLowerCase()}')),
      body: Formularz(klucz: _klucz, dzieci: [
        Bledy(_bledy),
        for (final p in m.pola)
          switch (p.typ) {
            'date' => PoleDaty(etykieta: p.etykieta, wartosc: _w[p.nazwa], zmiana: (v) => _w[p.nazwa] = v, wymagane: p.wymagane),
            'employee' => DropdownButtonFormField<String>(
                initialValue: prac.any((e) => '${e['id']}' == _w[p.nazwa]) ? _w[p.nazwa] : null,
                isExpanded: true,
                decoration: InputDecoration(labelText: p.etykieta),
                items: [
                  const DropdownMenuItem(value: '', child: Text('— brak —')),
                  for (final e in prac)
                    DropdownMenuItem(value: '${e['id']}', child: Text(nazwaObiektu('employees', e), overflow: TextOverflow.ellipsis)),
                ],
                onChanged: (v) => _w[p.nazwa] = (v ?? '').isEmpty ? null : v,
              ),
            _ => TextFormField(
                controller: _c[p.nazwa],
                maxLines: p.typ == 'textarea' ? null : 1,
                minLines: p.typ == 'textarea' ? 3 : 1,
                textCapitalization: p.wielkieLitery ? TextCapitalization.characters : TextCapitalization.sentences,
                keyboardType: switch (p.typ) {
                  'tel' => TextInputType.phone,
                  'email' => TextInputType.emailAddress,
                  'number' => TextInputType.number,
                  'textarea' => TextInputType.multiline,
                  _ => TextInputType.text,
                },
                decoration: InputDecoration(
                    labelText: p.etykieta + (p.wymagane ? ' *' : ''), helperText: p.podpowiedz.isEmpty ? null : p.podpowiedz),
                validator: (v) => p.wymagane && (v ?? '').trim().isEmpty ? 'To pole jest wymagane.' : null,
              ),
          },
        FilledButton(onPressed: _zapisz, child: const Text('Zapisz')),
      ]),
    );
  }
}
