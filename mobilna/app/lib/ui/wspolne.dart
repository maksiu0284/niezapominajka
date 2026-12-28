// Wspólne elementy ekranów.

import 'package:material_ui/material_ui.dart';

import '../dane/uslugi.dart';
import '../logika/daty.dart';
import '../logika/konfiguracja.dart';
import '../stan.dart';
import 'motyw.dart';

class StanScope extends InheritedNotifier<Stan> {
  const StanScope({super.key, required Stan stan, required super.child}) : super(notifier: stan);
  static Stan of(BuildContext c) => c.dependOnInheritedWidgetOfExactType<StanScope>()!.notifier!;
  static Stan read(BuildContext c) => c.getInheritedWidgetOfExactType<StanScope>()!.notifier!;
}

extension StanKontekstu on BuildContext {
  Stan get stan => StanScope.read(this);
  Uslugi get u => StanScope.read(this).u;
}

const Map<String, IconData> ikonyModulow = {
  'employees': Icons.people_alt_outlined,
  'vehicles': Icons.local_shipping_outlined,
  'machines': Icons.precision_manufacturing_outlined,
  'company': Icons.business_center_outlined,
};

class ZnacznikStatusu extends StatelessWidget {
  final String klucz;
  const ZnacznikStatusu(this.klucz, {super.key});
  @override
  Widget build(BuildContext context) {
    final (k, tlo) = context.kolory.statusy[klucz]!;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(color: tlo, borderRadius: BorderRadius.circular(999)),
      child: Text(etykietyStatusu[klucz]!, style: TextStyle(color: k, fontWeight: FontWeight.w600, fontSize: 12)),
    );
  }
}

class IkonaModulu extends StatelessWidget {
  final String modul;
  final double rozmiar;
  const IkonaModulu(this.modul, {super.key, this.rozmiar = 40});
  @override
  Widget build(BuildContext context) {
    final (k, tlo) = context.kolory.moduly[modul]!;
    return Container(
      width: rozmiar,
      height: rozmiar,
      decoration: BoxDecoration(color: tlo, borderRadius: BorderRadius.circular(10)),
      child: Icon(ikonyModulow[modul], color: k, size: rozmiar * .55),
    );
  }
}

class KafelekTerminu extends StatelessWidget {
  final Termin t;
  final VoidCallback? onTap;
  final bool pokazObiekt;
  const KafelekTerminu(this.t, {super.key, this.onTap, this.pokazObiekt = true});
  @override
  Widget build(BuildContext context) {
    final (k, _) = context.kolory.statusy[t.statusKlucz]!;
    return Card(
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Container(width: 4, height: 44, decoration: BoxDecoration(color: k, borderRadius: BorderRadius.circular(2))),
            const SizedBox(width: 10),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(t.tytul, style: const TextStyle(fontWeight: FontWeight.w600), softWrap: true),
                if (pokazObiekt)
                  Text('${moduly[t.modul]!.pojedynczo}: ${t.nazwaObiektu}',
                      style: TextStyle(color: context.kolory.wyciszony), softWrap: true),
                const SizedBox(height: 4),
                Wrap(spacing: 8, runSpacing: 4, crossAxisAlignment: WrapCrossAlignment.center, children: [
                  ZnacznikStatusu(t.statusKlucz),
                  Text('${formatDaty(t.termin)} · ${t.ile}', style: TextStyle(color: context.kolory.tekst2)),
                  if (t.cykliczny) Icon(Icons.repeat, size: 16, color: context.kolory.wyciszony),
                ]),
              ]),
            ),
          ]),
        ),
      ),
    );
  }
}

class Sekcja extends StatelessWidget {
  final String tytul;
  final List<Widget> dzieci;
  final Widget? akcja;
  const Sekcja(this.tytul, this.dzieci, {super.key, this.akcja});
  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(top: 16),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Row(children: [
          Expanded(child: Text(tytul, style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700))),
          ?akcja,
        ]),
        const SizedBox(height: 4),
        ...dzieci,
      ]),
    );
  }
}

class Pusto extends StatelessWidget {
  final String tekst;
  const Pusto(this.tekst, {super.key});
  @override
  Widget build(BuildContext context) => Padding(
      padding: const EdgeInsets.symmetric(vertical: 12),
      child: Text(tekst, style: TextStyle(color: context.kolory.wyciszony)));
}

class Bledy extends StatelessWidget {
  final List<String> bledy;
  const Bledy(this.bledy, {super.key});
  @override
  Widget build(BuildContext context) {
    if (bledy.isEmpty) return const SizedBox.shrink();
    final (k, tlo) = context.kolory.statusy['overdue']!;
    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(color: tlo, borderRadius: BorderRadius.circular(10)),
      child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [for (final b in bledy) Text(b, style: TextStyle(color: k, fontWeight: FontWeight.w600))]),
    );
  }
}

class Baner extends StatelessWidget {
  final String tekst;
  final String status;
  final String? przycisk;
  final VoidCallback? onTap;
  const Baner(this.tekst, {super.key, this.status = 'urgent', this.przycisk, this.onTap});
  @override
  Widget build(BuildContext context) {
    final (k, tlo) = context.kolory.statusy[status]!;
    return Container(
      margin: const EdgeInsets.only(bottom: 8),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(color: tlo, borderRadius: BorderRadius.circular(10)),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(tekst, style: TextStyle(color: k, fontWeight: FontWeight.w600)),
        if (przycisk != null)
          Align(
              alignment: Alignment.centerRight,
              child: TextButton(onPressed: onTap, child: Text(przycisk!))),
      ]),
    );
  }
}

/// Pole daty: wpisanie ręczne (DD.MM.RRRR) albo wybór z kalendarza.
class PoleDaty extends StatefulWidget {
  final String etykieta;
  final String? wartosc; // ISO
  final ValueChanged<String?> zmiana;
  final bool wymagane;
  const PoleDaty({super.key, required this.etykieta, required this.wartosc, required this.zmiana, this.wymagane = false});
  @override
  State<PoleDaty> createState() => _PoleDatyState();
}

class _PoleDatyState extends State<PoleDaty> {
  late final TextEditingController c = TextEditingController(text: _pl(widget.wartosc));

  String _pl(String? isoV) => parsujDate(isoV) == null ? '' : formatDaty(isoV);

  String? _iso(String t) {
    final m = RegExp(r'^(\d{1,2})[.\-/](\d{1,2})[.\-/](\d{4})$').firstMatch(t.trim());
    if (m == null) return parsujDate(t) == null ? null : iso(parsujDate(t)!);
    final s = '${m[3]}-${m[2]!.padLeft(2, '0')}-${m[1]!.padLeft(2, '0')}';
    return parsujDate(s) == null ? null : s;
  }

  @override
  void didUpdateWidget(PoleDaty old) {
    super.didUpdateWidget(old);
    if (old.wartosc != widget.wartosc && _iso(c.text) != widget.wartosc) c.text = _pl(widget.wartosc);
  }

  @override
  Widget build(BuildContext context) {
    return TextFormField(
      controller: c,
      keyboardType: TextInputType.datetime,
      decoration: InputDecoration(
        labelText: widget.etykieta + (widget.wymagane ? ' *' : ''),
        hintText: 'DD.MM.RRRR',
        suffixIcon: IconButton(
          tooltip: 'Wybierz z kalendarza',
          icon: const Icon(Icons.calendar_month_outlined),
          onPressed: () async {
            final start = parsujDate(widget.wartosc) ?? dzisiaj();
            final d = await showDatePicker(
                context: context,
                initialDate: DateTime(start.year, start.month, start.day),
                firstDate: DateTime(2000),
                lastDate: DateTime(2100, 12, 31));
            if (d != null) {
              final s = iso(DateTime.utc(d.year, d.month, d.day));
              c.text = _pl(s);
              widget.zmiana(s);
            }
          },
        ),
      ),
      onChanged: (t) => widget.zmiana(t.trim().isEmpty ? null : (_iso(t) ?? 'zla')),
      validator: (t) {
        if ((t ?? '').trim().isEmpty) return widget.wymagane ? 'Podaj datę.' : null;
        return _iso(t!) == null ? 'Nieprawidłowa data (DD.MM.RRRR).' : null;
      },
    );
  }
}

Future<bool> potwierdz(BuildContext context, String tytul, String tresc, {String tak = 'Usuń'}) async {
  final r = await showDialog<bool>(
    context: context,
    builder: (c) => AlertDialog(
      title: Text(tytul),
      content: SingleChildScrollView(child: Text(tresc)),
      actions: [
        TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Anuluj')),
        FilledButton(onPressed: () => Navigator.pop(c, true), child: Text(tak)),
      ],
    ),
  );
  return r ?? false;
}

void komunikat(BuildContext context, String t) =>
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(t), behavior: SnackBarBehavior.floating));

/// Przewijany formularz, który nie chowa się pod klawiaturą i nie wychodzi za ekran.
class Formularz extends StatelessWidget {
  final GlobalKey<FormState>? klucz;
  final List<Widget> dzieci;
  const Formularz({super.key, this.klucz, required this.dzieci});
  @override
  Widget build(BuildContext context) {
    return SafeArea(
      child: Form(
        key: klucz,
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 720),
            // Wszystkie pola budowane od razu (formularze są krótkie): walidacja i czytniki ekranu widzą całość.
            child: SingleChildScrollView(
              keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
              padding: const EdgeInsets.fromLTRB(16, 8, 16, 32),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [for (final d in dzieci) Padding(padding: const EdgeInsets.symmetric(vertical: 6), child: d)],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// Lista o ograniczonej szerokości (tablety w poziomie).
class Tresc extends StatelessWidget {
  final List<Widget> dzieci;
  final Future<void> Function()? odswiez;
  const Tresc({super.key, required this.dzieci, this.odswiez});
  @override
  Widget build(BuildContext context) {
    final lista = Center(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 820),
        child: ListView(padding: const EdgeInsets.fromLTRB(12, 4, 12, 96), children: dzieci),
      ),
    );
    return SafeArea(child: odswiez == null ? lista : RefreshIndicator(onRefresh: odswiez!, child: lista));
  }
}

String rozmiarCzytelny(int n) {
  if (n < 1024) return '$n B';
  if (n < 1024 * 1024) return '${(n / 1024).toStringAsFixed(1)} KB';
  return '${(n / 1024 / 1024).toStringAsFixed(1)} MB';
}

int? liczba(String s) => s.trim().isEmpty ? null : int.tryParse(s.trim());
double? kwota(String s) => s.trim().isEmpty ? null : double.tryParse(s.trim().replaceAll(' ', '').replaceAll(',', '.'));
String kwotaTekst(Object? v) => v == null ? '' : (v as num).toStringAsFixed(2).replaceAll('.', ',');
