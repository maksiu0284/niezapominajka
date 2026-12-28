// Terminy: formularz, szczegóły, wykonanie (z kolejnym terminem i wpisem do historii), SMS i e-mail.

import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:url_launcher/url_launcher.dart';

import '../dane/uslugi.dart';
import '../logika/daty.dart';
import '../logika/konfiguracja.dart';
import '../logika/pliki.dart' show podpowiedzHistorii;
import 'karta.dart';
import 'motyw.dart';
import 'wspolne.dart';

/// Pulpit → „Termin”: wybór modułu i obiektu.
Future<void> nowyTerminWybor(BuildContext context) async {
  final u = context.u;
  final m = await showDialog<String>(
    context: context,
    builder: (c) => SimpleDialog(title: const Text('Czego dotyczy termin?'), children: [
      for (final e in moduly.entries)
        SimpleDialogOption(
          onPressed: () => Navigator.pop(c, e.key),
          child: Row(children: [IkonaModulu(e.key, rozmiar: 32), const SizedBox(width: 12), Text(e.value.etykieta)]),
        ),
    ]),
  );
  if (m == null || !context.mounted) return;
  int? obiekt;
  if (moduly[m]!.maObiekty) {
    final lista = u.obiekty(m);
    if (lista.isEmpty) {
      komunikat(context, 'Najpierw dodaj: ${moduly[m]!.pojedynczo.toLowerCase()}.');
      Navigator.push(context, MaterialPageRoute(builder: (_) => FormularzObiektu(modul: m)));
      return;
    }
    obiekt = await showDialog<int>(
      context: context,
      builder: (c) => SimpleDialog(title: Text(moduly[m]!.pojedynczo), children: [
        for (final r in lista)
          SimpleDialogOption(onPressed: () => Navigator.pop(c, r['id'] as int), child: Text(nazwaObiektu(m, r))),
      ]),
    );
    if (obiekt == null) return;
  }
  if (context.mounted) {
    Navigator.push(context, MaterialPageRoute(builder: (_) => FormularzTerminu(modul: m, obiekt: obiekt)));
  }
}

class FormularzTerminu extends StatefulWidget {
  final String modul;
  final int? obiekt;
  final int? id;
  const FormularzTerminu({super.key, required this.modul, this.obiekt, this.id});
  @override
  State<FormularzTerminu> createState() => _FormularzTerminuState();
}

class _FormularzTerminuState extends State<FormularzTerminu> {
  final _klucz = GlobalKey<FormState>();
  int? _kat;
  String? _data;
  bool _cykl = false;
  String _jedn = 'months';
  final _co = TextEditingController(), _przyp = TextEditingController(), _tytul = TextEditingController();
  final _kontr = TextEditingController(), _kwota = TextEditingController(), _dok = TextEditingController();
  final _uwagi = TextEditingController();
  List<String> _bledy = [];
  Wiersz? _stary;

  @override
  void initState() {
    super.initState();
    if (widget.id != null) {
      final t = context.u.b.jeden('SELECT * FROM terms WHERE id=?', [widget.id]);
      _stary = t;
      if (t != null) {
        _kat = t['category_id'] as int?;
        _data = t['due_date'] as String?;
        _cykl = t['interval_value'] != null;
        _co.text = '${t['interval_value'] ?? ''}';
        _jedn = (t['interval_unit'] as String?) ?? 'months';
        _przyp.text = '${t['remind_days'] ?? ''}';
        _tytul.text = (t['title'] as String?) ?? '';
        _kontr.text = (t['counterparty'] as String?) ?? '';
        _kwota.text = kwotaTekst(t['amount']);
        _dok.text = (t['document_number'] as String?) ?? '';
        _uwagi.text = (t['notes'] as String?) ?? '';
      }
    }
  }

  void _rodzaj(int? id, List<Wiersz> rodzaje) {
    setState(() {
      _kat = id;
      final r = rodzaje.where((e) => e['id'] == id).firstOrNull;
      if (r != null && widget.id == null) {
        _cykl = r['interval_value'] != null;
        _co.text = '${r['interval_value'] ?? ''}';
        _jedn = (r['interval_unit'] as String?) ?? 'months';
      }
    });
  }

  Future<void> _zapisz() async {
    if (!_klucz.currentState!.validate()) return;
    final firma = widget.modul == 'company';
    final d = <String, Object?>{
      'module': widget.modul,
      'object_id': _stary?['object_id'] ?? widget.obiekt,
      'category_id': _kat,
      'title': _tytul.text.trim().isEmpty ? null : _tytul.text.trim(),
      'due_date': _data,
      'interval_value': _cykl ? liczba(_co.text) : null,
      'interval_unit': _cykl ? _jedn : null,
      'remind_days': liczba(_przyp.text),
      'counterparty': firma && _kontr.text.trim().isNotEmpty ? _kontr.text.trim() : null,
      'amount': firma ? kwota(_kwota.text) : null,
      'document_number': _dok.text.trim().isEmpty ? null : _dok.text.trim(),
      'notes': _uwagi.text.trim().isEmpty ? null : _uwagi.text.trim(),
    };
    if (_cykl && liczba(_co.text) == null) {
      setState(() => _bledy = ['Podaj, co ile powtarzać termin.']);
      return;
    }
    final (id, bledy) = context.u.zapiszTermin(widget.id, d);
    if (bledy.isNotEmpty) {
      setState(() => _bledy = bledy);
      return;
    }
    await context.stan.zmianaTerminow();
    if (!mounted) return;
    if (widget.id == null) {
      Navigator.pushReplacement(context, MaterialPageRoute(builder: (_) => SzczegolyTerminu(id!)));
    } else {
      Navigator.pop(context);
    }
  }

  @override
  Widget build(BuildContext context) {
    final u = context.u;
    final rodzaje = u.rodzaje(widget.modul).where((r) => r['name'] != rodzajTerminuUrlopu || r['id'] == _kat).toList();
    final obiekt = widget.obiekt ?? _stary?['object_id'] as int?;
    final firma = widget.modul == 'company';
    final dom = u.b.ustawienie('remind_days', '30');
    return Scaffold(
      appBar: AppBar(title: Text(widget.id == null ? 'Nowy termin' : 'Edycja terminu')),
      body: Formularz(klucz: _klucz, dzieci: [
        if (obiekt != null)
          Text('${moduly[widget.modul]!.pojedynczo}: ${nazwaObiektu(widget.modul, u.obiekt(widget.modul, obiekt))}',
              style: TextStyle(color: context.kolory.tekst2)),
        Bledy(_bledy),
        DropdownButtonFormField<int>(
          initialValue: rodzaje.any((r) => r['id'] == _kat) ? _kat : null,
          isExpanded: true,
          decoration: const InputDecoration(labelText: 'Rodzaj *'),
          items: [
            for (final r in rodzaje)
              DropdownMenuItem(value: r['id'] as int, child: Text(r['name'] as String, overflow: TextOverflow.ellipsis)),
          ],
          validator: (v) => v == null ? 'Wybierz rodzaj.' : null,
          onChanged: (v) => _rodzaj(v, rodzaje),
        ),
        TextFormField(controller: _tytul, decoration: const InputDecoration(labelText: 'Opis (nieobowiązkowy)')),
        PoleDaty(etykieta: 'Termin', wartosc: _data, wymagane: true, zmiana: (v) => _data = v),
        SwitchListTile(
          value: _cykl,
          contentPadding: EdgeInsets.zero,
          title: const Text('Powtarza się'),
          subtitle: const Text('Po wykonaniu aplikacja zaproponuje kolejny termin.'),
          onChanged: (v) => setState(() => _cykl = v),
        ),
        if (_cykl)
          Row(children: [
            Expanded(
                child: TextFormField(
                    controller: _co,
                    keyboardType: TextInputType.number,
                    decoration: const InputDecoration(labelText: 'Co ile'))),
            const SizedBox(width: 8),
            Expanded(
              child: DropdownButtonFormField<String>(
                isExpanded: true,
                initialValue: _jedn,
                decoration: const InputDecoration(labelText: 'Jednostka'),
                items: [for (final e in jednostki.entries) DropdownMenuItem(value: e.key, child: Text(e.value))],
                onChanged: (v) => _jedn = v ?? 'months',
              ),
            ),
          ]),
        TextFormField(
            controller: _przyp,
            keyboardType: TextInputType.number,
            decoration: InputDecoration(labelText: 'Przypomnij dni wcześniej', helperText: 'Puste = $dom dni (ustawienia).')),
        if (firma) ...[
          TextFormField(controller: _kontr, decoration: const InputDecoration(labelText: 'Kontrahent / urząd')),
          TextFormField(
              controller: _kwota,
              keyboardType: const TextInputType.numberWithOptions(decimal: true),
              decoration: const InputDecoration(labelText: 'Kwota (zł)'),
              validator: (v) => (v ?? '').trim().isNotEmpty && kwota(v!) == null ? 'Nieprawidłowa kwota.' : null),
        ],
        TextFormField(controller: _dok, decoration: const InputDecoration(labelText: 'Numer dokumentu / polisy')),
        TextFormField(controller: _uwagi, minLines: 2, maxLines: null, decoration: const InputDecoration(labelText: 'Uwagi')),
        FilledButton(onPressed: _zapisz, child: const Text('Zapisz termin')),
      ]),
    );
  }
}

class SzczegolyTerminu extends StatelessWidget {
  final int id;
  const SzczegolyTerminu(this.id, {super.key});

  @override
  Widget build(BuildContext context) {
    final s = StanScope.of(context);
    final t = s.u.termin(id);
    if (t == null) return Scaffold(appBar: AppBar(), body: const Pusto('Ten termin został usunięty.'));
    final r = t.r;
    Widget pole(String e, Object? v) => v == null || '$v'.isEmpty
        ? const SizedBox.shrink()
        : Padding(
            padding: const EdgeInsets.symmetric(vertical: 3),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(e, style: TextStyle(color: context.kolory.wyciszony, fontSize: 12)),
              SelectableText('$v'),
            ]),
          );
    final poprzedni = r['previous_id'] == null ? null : s.u.termin(r['previous_id'] as int);
    return Scaffold(
      appBar: AppBar(title: Text(t.r['category'] as String), actions: [
        if (t.otwarty)
          IconButton(
              tooltip: 'Edytuj',
              icon: const Icon(Icons.edit_outlined),
              onPressed: () =>
                  Navigator.push(context, MaterialPageRoute(builder: (_) => FormularzTerminu(modul: t.modul, id: t.id)))),
        IconButton(
          tooltip: 'Usuń',
          icon: const Icon(Icons.delete_outline),
          onPressed: () async {
            if (await potwierdz(context, 'Usunąć termin?', '${t.tytul} – ${t.nazwaObiektu}')) {
              s.u.usunTermin(t.id);
              await s.zmianaTerminow();
              if (context.mounted) Navigator.pop(context);
            }
          },
        ),
      ]),
      body: Tresc(dzieci: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(12),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Row(children: [
                IkonaModulu(t.modul),
                const SizedBox(width: 10),
                Expanded(child: Text(t.tytul, style: Theme.of(context).textTheme.titleMedium)),
              ]),
              const SizedBox(height: 8),
              Wrap(spacing: 8, crossAxisAlignment: WrapCrossAlignment.center, children: [
                ZnacznikStatusu(t.statusKlucz),
                Text('${formatDaty(t.termin)} · ${t.ile}'),
              ]),
              const Divider(),
              if (moduly[t.modul]!.maObiekty)
                InkWell(
                  onTap: t.obiektId == null
                      ? null
                      : () => Navigator.push(context, MaterialPageRoute(builder: (_) => KartaObiektu(t.modul, t.obiektId!))),
                  child: pole(moduly[t.modul]!.pojedynczo, t.nazwaObiektu),
                ),
              pole('Powtarzanie',
                  t.cykliczny ? 'co ${r['interval_value']} ${jednostki[r['interval_unit']] ?? ''}' : null),
              pole('Przypomnienie', r['remind_days'] == null ? null : '${r['remind_days']} dni wcześniej'),
              pole('Kontrahent / urząd', r['counterparty']),
              pole('Kwota', r['amount'] == null ? null : '${kwotaTekst(r['amount'])} zł'),
              pole('Numer dokumentu', r['document_number']),
              pole('Uwagi', r['notes']),
              if (!t.otwarty) ...[
                pole('Wykonano', formatDaty(r['done_date'])),
                pole('Notatka z wykonania', r['done_note']),
              ],
              if (poprzedni != null) pole('Poprzedni termin', '${formatDaty(poprzedni.termin)} (wykonany ${formatDaty(poprzedni.r['done_date'])})'),
            ]),
          ),
        ),
        if (t.otwarty) ...[
          const SizedBox(height: 8),
          FilledButton.icon(
              icon: const Icon(Icons.check),
              label: const Text('Oznacz jako wykonane'),
              onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => WykonanieTerminu(t.id)))),
          const SizedBox(height: 8),
          Wrap(spacing: 8, runSpacing: 8, children: [
            OutlinedButton.icon(
                icon: const Icon(Icons.sms_outlined), label: const Text('SMS'), onPressed: () => wiadomosc(context, t, sms: true)),
            OutlinedButton.icon(
                icon: const Icon(Icons.mail_outline), label: const Text('E-mail'), onPressed: () => wiadomosc(context, t, sms: false)),
          ]),
        ],
        SekcjaZalacznikow(modul: t.modul, obiekt: t.obiektId, termin: t.id, tytul: 'Dokumenty terminu'),
      ]),
    );
  }
}

class WykonanieTerminu extends StatefulWidget {
  final int id;
  const WykonanieTerminu(this.id, {super.key});
  @override
  State<WykonanieTerminu> createState() => _WykonanieTerminuState();
}

class _WykonanieTerminuState extends State<WykonanieTerminu> {
  final _klucz = GlobalKey<FormState>();
  String? _data = iso(dzisiaj());
  String? _kolejny;
  bool _planuj = false;
  bool _historia = false;
  String _rodzajWpisu = 'inne';
  final _notatka = TextEditingController(), _licznik = TextEditingController(), _koszt = TextEditingController();
  final _wykonawca = TextEditingController(), _faktura = TextEditingController();
  List<String> _bledy = [];
  late Termin t;

  @override
  void initState() {
    super.initState();
    t = context.u.termin(widget.id)!;
    final n = context.u.nastepnaData(t, dzisiaj());
    _planuj = n != null;
    _kolejny = n == null ? null : iso(n);
    if (modulyHistorii.contains(t.modul)) {
      final (k, chce) = podpowiedzHistorii(t.r['category'] as String?, context.u.rodzajeWpisow(t.modul).keys);
      _rodzajWpisu = k;
      _historia = chce;
      _wykonawca.text = (t.r['counterparty'] as String?) ?? '';
      _koszt.text = kwotaTekst(t.r['amount']);
    }
  }

  Future<void> _zapisz() async {
    if (!_klucz.currentState!.validate()) return;
    final e = <String>[];
    if (parsujDate(_data) == null) e.add('Podaj datę wykonania.');
    if (_planuj && parsujDate(_kolejny) == null) e.add('Podaj datę kolejnego terminu.');
    if (_historia && _licznik.text.trim().isNotEmpty && liczba(_licznik.text) == null) e.add('Licznik: podaj liczbę.');
    setState(() => _bledy = e);
    if (e.isNotEmpty) return;
    final u = context.u;
    final notatka = _notatka.text.trim().isEmpty ? null : _notatka.text.trim();
    u.wykonany(t.id, _data!, notatka,
        kolejny: _planuj ? _kolejny : null,
        historia: _historia
            ? {
                'kind': _rodzajWpisu,
                'meter': liczba(_licznik.text),
                'description': [t.r['title'] ?? (_rodzajWpisu == 'inne' ? t.r['category'] : null), notatka]
                    .whereType<String>()
                    .where((x) => x.isNotEmpty)
                    .join(' – '),
                'contractor': _wykonawca.text.trim().isEmpty ? null : _wykonawca.text.trim(),
                'cost': kwota(_koszt.text),
                'invoice': _faktura.text.trim().isEmpty ? null : _faktura.text.trim(),
              }
            : null);
    await context.stan.zmianaTerminow();
    if (mounted) {
      Navigator.pop(context);
      komunikat(context, _planuj ? 'Zapisano. Kolejny termin: ${formatDaty(_kolejny)}.' : 'Zapisano wykonanie.');
    }
  }

  @override
  Widget build(BuildContext context) {
    final rodzaje = context.u.rodzajeWpisow(t.modul);
    return Scaffold(
      appBar: AppBar(title: const Text('Wykonanie terminu')),
      body: Formularz(klucz: _klucz, dzieci: [
        Text('${t.tytul} – ${t.nazwaObiektu}', style: Theme.of(context).textTheme.titleMedium),
        Bledy(_bledy),
        PoleDaty(
            etykieta: 'Data wykonania',
            wartosc: _data,
            wymagane: true,
            zmiana: (v) {
              _data = v;
              final d = parsujDate(v);
              if (d != null && t.modul != 'company') {
                final n = context.u.nastepnaData(t, d);
                if (n != null) setState(() => _kolejny = iso(n));
              }
            }),
        TextFormField(controller: _notatka, minLines: 2, maxLines: null, decoration: const InputDecoration(labelText: 'Notatka')),
        SwitchListTile(
          value: _planuj,
          contentPadding: EdgeInsets.zero,
          title: const Text('Zaplanuj kolejny termin'),
          subtitle: Text(t.cykliczny
              ? (t.modul == 'company' ? 'Liczone od daty terminu.' : 'Liczone od dnia wykonania.')
              : 'Termin nie jest cykliczny – podaj datę ręcznie.'),
          onChanged: (v) => setState(() => _planuj = v),
        ),
        if (_planuj) PoleDaty(etykieta: 'Kolejny termin', wartosc: _kolejny, wymagane: true, zmiana: (v) => _kolejny = v),
        if (modulyHistorii.contains(t.modul)) ...[
          SwitchListTile(
            value: _historia,
            contentPadding: EdgeInsets.zero,
            title: const Text('Dodaj wpis do historii serwisowej'),
            onChanged: (v) => setState(() => _historia = v),
          ),
          if (_historia) ...[
            DropdownButtonFormField<String>(
                isExpanded: true,
              initialValue: rodzaje.containsKey(_rodzajWpisu) ? _rodzajWpisu : null,
              decoration: const InputDecoration(labelText: 'Rodzaj wpisu'),
              items: [for (final e in rodzaje.entries) DropdownMenuItem(value: e.key, child: Text(e.value))],
              onChanged: (v) => _rodzajWpisu = v ?? 'inne',
            ),
            TextFormField(
                controller: _licznik,
                keyboardType: TextInputType.number,
                decoration: InputDecoration(labelText: '${licznik[t.modul]!.$1} (${licznik[t.modul]!.$2})')),
            TextFormField(controller: _wykonawca, decoration: const InputDecoration(labelText: 'Wykonawca')),
            TextFormField(
                controller: _koszt,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                decoration: const InputDecoration(labelText: 'Koszt (zł)'),
                validator: (v) => (v ?? '').trim().isNotEmpty && kwota(v!) == null ? 'Nieprawidłowa kwota.' : null),
            TextFormField(controller: _faktura, decoration: const InputDecoration(labelText: 'Faktura / dokument')),
          ],
        ],
        FilledButton(onPressed: _zapisz, child: const Text('Zapisz')),
      ]),
    );
  }
}

/// Gotowa wiadomość z szablonu – zatwierdza i wysyła człowiek (aplikacja SMS lub poczty).
Future<void> wiadomosc(BuildContext context, Termin t, {required bool sms}) async {
  final s = context.stan;
  final u = s.u;
  final ust = u.b.ustawienia();
  final prac = u.obiekty('employees');
  Wiersz? odbiorca;
  if (t.modul == 'employees') {
    odbiorca = u.obiekt('employees', t.obiektId!);
  } else if (t.obiektId != null) {
    final o = u.obiekt(t.modul, t.obiektId!);
    final rid = o?['responsible_employee_id'] as int?;
    if (rid != null) odbiorca = u.obiekt('employees', rid);
  }
  final adres = TextEditingController(text: sms ? (odbiorca?['phone'] as String? ?? '') : (odbiorca?['email'] as String? ?? ''));
  final dane = {
    'osoba': odbiorca == null ? '' : '${odbiorca['first_name']}',
    'firma': ust['company_name'] ?? '',
    'sprawa': t.tytul,
    'obiekt': t.nazwaObiektu,
    'termin': formatDaty(t.termin),
    'ile': t.ile,
    'nadawca': ust['owner_name'] ?? '',
  };
  final temat = TextEditingController(text: wypelnijSzablon(ust['template_email_subject'] ?? szablonTematu, dane));
  final tresc = TextEditingController(
      text: wypelnijSzablon(sms ? (ust['template_sms'] ?? szablonSms) : (ust['template_email_body'] ?? szablonEmail), dane));
  await showModalBottomSheet(
    context: context,
    isScrollControlled: true,
    builder: (c) => Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(c).bottom),
      child: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(16),
          child: StatefulBuilder(
            builder: (c, set) => Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Text(sms ? 'SMS z szablonu' : 'E-mail z szablonu', style: Theme.of(c).textTheme.titleMedium),
              const SizedBox(height: 8),
              DropdownButtonFormField<int>(
                initialValue: odbiorca?['id'] as int?,
                isExpanded: true,
                decoration: const InputDecoration(labelText: 'Do kogo'),
                items: [
                  for (final p in prac)
                    DropdownMenuItem(value: p['id'] as int, child: Text(nazwaObiektu('employees', p), overflow: TextOverflow.ellipsis)),
                ],
                onChanged: (v) {
                  final p = prac.firstWhere((e) => e['id'] == v);
                  adres.text = (sms ? p['phone'] : p['email']) as String? ?? '';
                  dane['osoba'] = '${p['first_name']}';
                  tresc.text = wypelnijSzablon(
                      sms ? (ust['template_sms'] ?? szablonSms) : (ust['template_email_body'] ?? szablonEmail), dane);
                },
              ),
              const SizedBox(height: 8),
              TextField(
                  controller: adres,
                  keyboardType: sms ? TextInputType.phone : TextInputType.emailAddress,
                  decoration: InputDecoration(labelText: sms ? 'Numer telefonu' : 'Adres e-mail')),
              if (!sms) ...[
                const SizedBox(height: 8),
                TextField(controller: temat, decoration: const InputDecoration(labelText: 'Temat')),
              ],
              const SizedBox(height: 8),
              TextField(controller: tresc, minLines: 4, maxLines: 12, decoration: const InputDecoration(labelText: 'Treść')),
              const SizedBox(height: 8),
              Text('Wiadomość otworzy się w aplikacji ${sms ? 'SMS' : 'poczty'} – wyślesz ją sam.',
                  style: TextStyle(color: c.kolory.wyciszony)),
              const SizedBox(height: 8),
              Wrap(spacing: 8, runSpacing: 8, alignment: WrapAlignment.end, children: [
                OutlinedButton.icon(
                    icon: const Icon(Icons.copy),
                    label: const Text('Kopiuj'),
                    onPressed: () async {
                      await Clipboard.setData(ClipboardData(text: tresc.text));
                      if (c.mounted) komunikat(c, 'Skopiowano treść.');
                    }),
                FilledButton.icon(
                  icon: Icon(sms ? Icons.sms_outlined : Icons.mail_outline),
                  label: Text(sms ? 'Otwórz SMS' : 'Otwórz e-mail'),
                  onPressed: () async {
                    final e = Uri.encodeComponent;
                    final uri = sms
                        ? Uri.parse('sms:${e(normalizujTelefon(adres.text)).replaceAll('%2B', '+')}?body=${e(tresc.text)}')
                        : Uri.parse('mailto:${e(adres.text.trim()).replaceAll('%40', '@')}?subject=${e(temat.text)}&body=${e(tresc.text)}');
                    s.zewnetrznaOd = DateTime.now();
                    final ok = await launchUrl(uri, mode: LaunchMode.externalApplication);
                    if (!ok && c.mounted) komunikat(c, 'Brak aplikacji ${sms ? 'SMS' : 'poczty'} w telefonie.');
                    if (ok && c.mounted) Navigator.pop(c);
                  },
                ),
              ]),
            ]),
          ),
        ),
      ),
    ),
  );
}
