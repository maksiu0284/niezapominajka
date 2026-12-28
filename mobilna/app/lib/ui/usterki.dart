// Usterki pojazdów i maszyn: notatka o problemie, status i przeniesienie do historii serwisowej.

import 'package:material_ui/material_ui.dart';

import '../dane/uslugi.dart';
import '../logika/daty.dart';
import '../logika/konfiguracja.dart';
import 'motyw.dart';
import 'wspolne.dart';
import 'zalaczniki.dart';

String _statusKolor(String s) => switch (s) { 'new' => 'overdue', 'accepted' => 'urgent', 'done' => 'ok', _ => 'done' };

class KafelekUsterki extends StatelessWidget {
  final Wiersz r;
  final bool pokazObiekt;
  const KafelekUsterki(this.r, {super.key, this.pokazObiekt = false});
  @override
  Widget build(BuildContext context) {
    final (k, tlo) = context.kolory.statusy[_statusKolor(r['status'] as String)]!;
    final obj = pokazObiekt ? nazwaObiektu(r['module'] as String, context.u.obiekt(r['module'] as String, r['object_id'] as int)) : null;
    return Card(
      child: ListTile(
        title: Text(r['description'] as String, maxLines: 3, overflow: TextOverflow.ellipsis),
        subtitle: Text([?obj, formatDaty(r['created_at']), if (r['meter'] != null) '${r['meter']} ${licznik[r['module']]!.$2}'].join(' · ')),
        trailing: Container(
          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
          decoration: BoxDecoration(color: tlo, borderRadius: BorderRadius.circular(999)),
          child: Text(statusyUsterek[r['status']]!, style: TextStyle(color: k, fontWeight: FontWeight.w600, fontSize: 12)),
        ),
        onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => SzczegolyUsterki(r['id'] as int))),
      ),
    );
  }
}

class SekcjaUsterek extends StatelessWidget {
  final String modul;
  final int obiekt;
  const SekcjaUsterek(this.modul, this.obiekt, {super.key});
  @override
  Widget build(BuildContext context) {
    final s = StanScope.of(context);
    final lista = s.u.usterki(modul: modul, obiekt: obiekt);
    return Sekcja('Usterki', [
      if (lista.isEmpty) const Pusto('Brak zgłoszonych usterek.'),
      for (final r in lista.take(20)) KafelekUsterki(r),
      OutlinedButton.icon(
          icon: const Icon(Icons.report_problem_outlined),
          label: const Text('Zapisz usterkę'),
          onPressed: () => nowaUsterka(context, modul, obiekt)),
    ]);
  }
}

Future<void> nowaUsterka(BuildContext context, String modul, int obiekt) async {
  final opis = TextEditingController(), lic = TextEditingController();
  final ok = await showDialog<bool>(
    context: context,
    builder: (c) => AlertDialog(
      title: const Text('Nowa usterka'),
      content: SingleChildScrollView(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          TextField(controller: opis, minLines: 3, maxLines: 8, autofocus: true, decoration: const InputDecoration(labelText: 'Co się dzieje?')),
          const SizedBox(height: 8),
          TextField(
              controller: lic,
              keyboardType: TextInputType.number,
              decoration: InputDecoration(labelText: '${licznik[modul]!.$1} (${licznik[modul]!.$2})')),
        ]),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Anuluj')),
        FilledButton(onPressed: () => Navigator.pop(c, opis.text.trim().isNotEmpty), child: const Text('Zapisz')),
      ],
    ),
  );
  if (ok == true && context.mounted) {
    final id = context.u.dodajUsterke(modul, obiekt, opis.text, liczba(lic.text));
    context.stan.zmianaTerminow();
    Navigator.push(context, MaterialPageRoute(builder: (_) => SzczegolyUsterki(id)));
  }
}

class ListaUsterek extends StatefulWidget {
  const ListaUsterek({super.key});
  @override
  State<ListaUsterek> createState() => _ListaUsterekState();
}

class _ListaUsterekState extends State<ListaUsterek> {
  String? _status;
  @override
  Widget build(BuildContext context) {
    final s = StanScope.of(context);
    final lista = s.u.usterki(status: _status);
    return Scaffold(
      appBar: AppBar(title: const Text('Usterki')),
      body: Tresc(dzieci: [
        Wrap(spacing: 8, runSpacing: 8, children: [
          ChoiceChip(label: const Text('Wszystkie'), selected: _status == null, onSelected: (_) => setState(() => _status = null)),
          for (final e in statusyUsterek.entries)
            ChoiceChip(label: Text(e.value), selected: _status == e.key, onSelected: (_) => setState(() => _status = e.key)),
        ]),
        const SizedBox(height: 8),
        if (lista.isEmpty) const Pusto('Brak usterek. Usterkę zapisujesz w karcie pojazdu lub maszyny.'),
        for (final r in lista) KafelekUsterki(r, pokazObiekt: true),
      ]),
    );
  }
}

class SzczegolyUsterki extends StatefulWidget {
  final int id;
  const SzczegolyUsterki(this.id, {super.key});
  @override
  State<SzczegolyUsterki> createState() => _SzczegolyUsterkiState();
}

class _SzczegolyUsterkiState extends State<SzczegolyUsterki> {
  final _odp = TextEditingController(), _koszt = TextEditingController();
  bool _doHistorii = true;
  bool _wczytane = false;

  @override
  Widget build(BuildContext context) {
    final s = StanScope.of(context);
    final r = s.u.b.jeden('SELECT * FROM defect_reports WHERE id=?', [widget.id]);
    if (r == null) return Scaffold(appBar: AppBar(), body: const Pusto('Usterka została usunięta.'));
    if (!_wczytane) {
      _odp.text = (r['answer'] as String?) ?? '';
      _wczytane = true;
    }
    final modul = r['module'] as String;
    Future<void> zmien(String st) async {
      s.u.statusUsterki(widget.id, st, _odp.text.trim().isEmpty ? null : _odp.text.trim(),
          doHistorii: st == 'done' && _doHistorii, koszt: kwota(_koszt.text));
      await s.zmianaTerminow();
      if (context.mounted) komunikat(context, 'Status: ${statusyUsterek[st]!.toLowerCase()}.');
    }

    return Scaffold(
      appBar: AppBar(title: const Text('Usterka'), actions: [
        IconButton(
            tooltip: 'Usuń',
            icon: const Icon(Icons.delete_outline),
            onPressed: () async {
              if (await potwierdz(context, 'Usunąć usterkę?', r['description'] as String)) {
                s.u.usunUsterke(widget.id);
                await s.zmianaTerminow();
                if (context.mounted) Navigator.pop(context);
              }
            }),
      ]),
      body: Formularz(dzieci: [
        Text(nazwaObiektu(modul, s.u.obiekt(modul, r['object_id'] as int)), style: TextStyle(color: context.kolory.wyciszony)),
        SelectableText(r['description'] as String, style: Theme.of(context).textTheme.titleMedium),
        Text('Zapisano ${formatDaty(r['created_at'])}${r['meter'] != null ? ' · ${r['meter']} ${licznik[modul]!.$2}' : ''} · '
            'status: ${statusyUsterek[r['status']]}${r['history_id'] != null ? ' · jest wpis w historii' : ''}'),
        TextField(controller: _odp, minLines: 2, maxLines: null, decoration: const InputDecoration(labelText: 'Co zrobiono / odpowiedź')),
        if (r['status'] != 'done' && r['history_id'] == null) ...[
          SwitchListTile(
              value: _doHistorii,
              contentPadding: EdgeInsets.zero,
              title: const Text('Przy „Załatwione” dodaj naprawę do historii serwisowej'),
              onChanged: (v) => setState(() => _doHistorii = v)),
          if (_doHistorii)
            TextField(
                controller: _koszt,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                decoration: const InputDecoration(labelText: 'Koszt naprawy (zł)')),
        ],
        Wrap(spacing: 8, runSpacing: 8, children: [
          for (final st in ['accepted', 'done', 'rejected'])
            if (r['status'] != st) OutlinedButton(onPressed: () => zmien(st), child: Text(statusyUsterek[st]!)),
        ]),
        SekcjaZalacznikow(modul: modul, obiekt: r['object_id'] as int, usterka: widget.id, tytul: 'Zdjęcia i pliki usterki'),
      ]),
    );
  }
}
