// Ekran główny: pulpit, moduły, menu.

import 'package:material_ui/material_ui.dart';

import '../dane/natywne.dart';
import '../dane/powiadomienia.dart';
import '../dane/uslugi.dart';
import '../logika/konfiguracja.dart';
import 'eksport.dart';
import 'karta.dart';
import 'kopia.dart';
import 'o_programie.dart';
import 'szukaj.dart';
import 'termin.dart';
import 'urlopy.dart';
import 'usterki.dart';
import 'ustawienia.dart';
import 'wspolne.dart';

class Glowny extends StatefulWidget {
  const Glowny({super.key});
  @override
  State<Glowny> createState() => _GlownyState();
}

class _GlownyState extends State<Glowny> {
  int _i = 0;
  static const _moduly = ['employees', 'vehicles', 'machines', 'company'];

  @override
  Widget build(BuildContext context) {
    StanScope.of(context); // odśwież po zmianach danych
    final szeroki = MediaQuery.sizeOf(context).width >= 840;
    final cele = [
      (Icons.dashboard_outlined, 'Pulpit'),
      (ikonyModulow['employees']!, 'Pracownicy'),
      (ikonyModulow['vehicles']!, 'Pojazdy'),
      (ikonyModulow['machines']!, 'Maszyny'),
      (ikonyModulow['company']!, 'Firma'),
    ];
    final tresc = _i == 0 ? const Pulpit() : ListaModulu(_moduly[_i - 1], key: ValueKey(_i));
    return Scaffold(
      appBar: AppBar(
        title: Text(_i == 0 ? 'Niezapominajka' : moduly[_moduly[_i - 1]]!.etykieta),
        actions: [
          IconButton(
              tooltip: 'Szukaj',
              icon: const Icon(Icons.search),
              onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const Szukaj()))),
          IconButton(tooltip: 'Zablokuj', icon: const Icon(Icons.lock_outline), onPressed: () => context.stan.zablokuj()),
        ],
      ),
      drawer: const Menu(),
      body: szeroki
          ? Row(children: [
              NavigationRail(
                selectedIndex: _i,
                labelType: NavigationRailLabelType.all,
                onDestinationSelected: (i) => setState(() => _i = i),
                destinations: [for (final (ik, t) in cele) NavigationRailDestination(icon: Icon(ik), label: Text(t))],
              ),
              Expanded(child: tresc),
            ])
          : tresc,
      bottomNavigationBar: szeroki
          ? null
          : NavigationBar(
              selectedIndex: _i,
              labelBehavior: NavigationDestinationLabelBehavior.alwaysShow,
              onDestinationSelected: (i) => setState(() => _i = i),
              destinations: [for (final (ik, t) in cele) NavigationDestination(icon: Icon(ik), label: t)],
            ),
      floatingActionButton: _i == 0
          ? FloatingActionButton.extended(
              onPressed: () => nowyTerminWybor(context), icon: const Icon(Icons.add), label: const Text('Termin'))
          : FloatingActionButton.extended(
              onPressed: () => _dodaj(context, _moduly[_i - 1]),
              icon: const Icon(Icons.add),
              label: Text(_moduly[_i - 1] == 'company' ? 'Termin' : 'Dodaj')),
    );
  }

  void _dodaj(BuildContext context, String m) {
    if (m == 'company') {
      Navigator.push(context, MaterialPageRoute(builder: (_) => const FormularzTerminu(modul: 'company')));
    } else {
      Navigator.push(context, MaterialPageRoute(builder: (_) => FormularzObiektu(modul: m)));
    }
  }
}

class Menu extends StatelessWidget {
  const Menu({super.key});
  @override
  Widget build(BuildContext context) {
    void idz(Widget w) {
      Navigator.pop(context);
      Navigator.push(context, MaterialPageRoute(builder: (_) => w));
    }

    final s = context.stan;
    return Drawer(
      child: SafeArea(
        child: ListView(children: [
          ListTile(
            leading: ClipRRect(borderRadius: BorderRadius.circular(8), child: Image.asset('assets/ikona.png', width: 36)),
            title: const Text('Niezapominajka'),
            subtitle: Text(s.baza.ustawienie('company_name')),
          ),
          const Divider(),
          ListTile(leading: const Icon(Icons.beach_access_outlined), title: const Text('Urlopy'), onTap: () => idz(const Urlopy())),
          ListTile(leading: const Icon(Icons.build_circle_outlined), title: const Text('Usterki'), onTap: () => idz(const ListaUsterek())),
          ListTile(leading: const Icon(Icons.search), title: const Text('Szukaj'), onTap: () => idz(const Szukaj())),
          ListTile(leading: const Icon(Icons.file_download_outlined), title: const Text('Eksport'), onTap: () => idz(const Eksport())),
          ListTile(leading: const Icon(Icons.save_outlined), title: const Text('Kopia zapasowa'), onTap: () => idz(const KopiaEkran())),
          const Divider(),
          ListTile(leading: const Icon(Icons.settings_outlined), title: const Text('Ustawienia'), onTap: () => idz(const Ustawienia())),
          ListTile(leading: const Icon(Icons.info_outline), title: const Text('O programie'), onTap: () => idz(const OProgramie())),
          ListTile(
              leading: const Icon(Icons.lock_outline),
              title: const Text('Zablokuj'),
              onTap: () {
                Navigator.pop(context);
                s.zablokuj();
              }),
        ]),
      ),
    );
  }
}

class Pulpit extends StatefulWidget {
  const Pulpit({super.key});
  @override
  State<Pulpit> createState() => _PulpitState();
}

class _PulpitState extends State<Pulpit> {
  bool? _powiadomienia;
  bool _bateria = true;
  String _filtr = 'uwaga';

  @override
  void initState() {
    super.initState();
    _sprawdz();
  }

  Future<void> _sprawdz() async {
    bool? p;
    var b = true;
    try {
      p = await Powiadomienia.wlaczone();
      b = await Natywne.bezOszczedzania();
    } catch (_) {}
    if (mounted) {
      setState(() {
        _powiadomienia = p;
        _bateria = b;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = StanScope.of(context);
    final wszystkie = s.u.terminyOtwarte();
    final licz = {for (final k in ['overdue', 'urgent', 'soon', 'ok']) k: wszystkie.where((t) => t.statusKlucz == k).length};
    final lista = switch (_filtr) {
      'uwaga' => wszystkie.where((t) => t.statusKlucz != 'ok').toList(),
      'wszystkie' => wszystkie,
      _ => wszystkie.where((t) => t.statusKlucz == _filtr).toList(),
    };
    final usterki = s.u.usterki(status: 'new').length;
    return Tresc(odswiez: () async {
      await _sprawdz();
      await s.zmianaTerminow();
    }, dzieci: [
      if (_powiadomienia == false)
        Baner('Powiadomienia są wyłączone w ustawieniach telefonu – przypomnienia nie będą się pokazywać.',
            status: 'overdue',
            przycisk: 'Włącz',
            onTap: () async {
              final ok = await Powiadomienia.popros();
              if (!ok) await Powiadomienia.ustawieniaSystemu();
              _sprawdz();
            }),
      if (!_bateria)
        Baner('Oszczędzanie baterii może opóźniać przypomnienia. Zalecane: zezwól aplikacji działać bez ograniczeń.',
            przycisk: 'Ustawienia baterii', onTap: () async {
          s.zewnetrznaOd = DateTime.now();
          await Natywne.ustawieniaBaterii();
        }),
      if (s.przypomnijOKopii)
        Baner(
            s.dniOdKopii == null
                ? 'Nie masz jeszcze kopii zapasowej. Zgubiony telefon bez kopii oznacza utratę danych.'
                : 'Ostatnia kopia zapasowa ma ${s.dniOdKopii} dni. Zrób nową.',
            przycisk: 'Zrób kopię',
            onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const KopiaEkran()))),
      if (usterki > 0)
        Baner('Nowe usterki do obejrzenia: $usterki.',
            status: 'soon',
            przycisk: 'Pokaż',
            onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const ListaUsterek()))),
      const SizedBox(height: 4),
      Wrap(spacing: 8, runSpacing: 8, children: [
        for (final (k, t) in [
          ('uwaga', 'Wymagają uwagi (${licz['overdue']! + licz['urgent']! + licz['soon']!})'),
          ('overdue', 'Po terminie (${licz['overdue']})'),
          ('urgent', 'Pilne (${licz['urgent']})'),
          ('soon', 'Wkrótce (${licz['soon']})'),
          ('wszystkie', 'Wszystkie (${wszystkie.length})'),
        ])
          ChoiceChip(label: Text(t), selected: _filtr == k, onSelected: (_) => setState(() => _filtr = k)),
      ]),
      const SizedBox(height: 8),
      if (lista.isEmpty)
        Pusto(wszystkie.isEmpty
            ? 'Nie ma jeszcze terminów. Dodaj pracownika, pojazd lub maszynę albo termin firmy przyciskiem „Termin”.'
            : 'Nic w tej grupie.'),
      for (final t in lista)
        KafelekTerminu(t, onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => SzczegolyTerminu(t.id)))),
    ]);
  }
}

class ListaModulu extends StatefulWidget {
  final String modul;
  const ListaModulu(this.modul, {super.key});
  @override
  State<ListaModulu> createState() => _ListaModuluState();
}

class _ListaModuluState extends State<ListaModulu> {
  String _q = '';
  bool _wykonane = false;

  @override
  Widget build(BuildContext context) {
    final s = StanScope.of(context);
    final m = moduly[widget.modul]!;
    if (!m.maObiekty) {
      final t = s.u.terminyObiektu('company', null, wykonane: _wykonane);
      return Tresc(dzieci: [
        SegmentedButton<bool>(
          segments: const [ButtonSegment(value: false, label: Text('Otwarte')), ButtonSegment(value: true, label: Text('Wykonane'))],
          selected: {_wykonane},
          onSelectionChanged: (v) => setState(() => _wykonane = v.first),
        ),
        const SizedBox(height: 8),
        if (t.isEmpty) const Pusto('Brak terminów firmy.'),
        for (final x in t)
          KafelekTerminu(x, onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => SzczegolyTerminu(x.id)))),
        const SizedBox(height: 8),
        OutlinedButton.icon(
            icon: const Icon(Icons.attach_file),
            label: const Text('Dokumenty firmy'),
            onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const DokumentyFirmy()))),
      ]);
    }
    final rows = s.u.obiekty(widget.modul, szukaj: _q);
    final otwarte = s.u.terminyOtwarte().where((t) => t.modul == widget.modul).toList();
    String najgorszy(int id) {
      const kolejnosc = ['overdue', 'urgent', 'soon', 'ok'];
      final st = otwarte.where((t) => t.obiektId == id).map((t) => t.statusKlucz).toList();
      for (final k in kolejnosc) {
        if (st.contains(k)) return k;
      }
      return '';
    }

    return Tresc(dzieci: [
      TextField(
        decoration: InputDecoration(prefixIcon: const Icon(Icons.search), hintText: 'Szukaj: ${m.etykieta.toLowerCase()}'),
        onChanged: (v) => setState(() => _q = v),
      ),
      const SizedBox(height: 8),
      if (rows.isEmpty) Pusto(_q.isEmpty ? 'Brak wpisów. Dodaj pierwszy przyciskiem „Dodaj”.' : 'Nic nie znaleziono.'),
      for (final r in rows) _kafelek(context, r, najgorszy(r['id'] as int)),
    ]);
  }

  Widget _kafelek(BuildContext context, Wiersz r, String status) {
    final m = moduly[widget.modul]!;
    final opis = m.polaListy.map((p) => r[p]?.toString() ?? '').where((e) => e.isNotEmpty).join(' · ');
    return Card(
      child: ListTile(
        leading: IkonaModulu(widget.modul),
        title: Text(nazwaObiektu(widget.modul, r)),
        subtitle: opis.isEmpty ? null : Text(opis),
        trailing: status.isEmpty || status == 'ok' ? null : ZnacznikStatusu(status),
        onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => KartaObiektu(widget.modul, r['id'] as int))),
      ),
    );
  }
}

class DokumentyFirmy extends StatelessWidget {
  const DokumentyFirmy({super.key});
  @override
  Widget build(BuildContext context) {
    StanScope.of(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Dokumenty firmy')),
      body: Tresc(dzieci: [const SekcjaZalacznikow(modul: 'company', obiekt: null)]),
    );
  }
}
