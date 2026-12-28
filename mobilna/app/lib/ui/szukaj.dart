// Wyszukiwanie w całej aplikacji.

import 'package:material_ui/material_ui.dart';

import '../logika/konfiguracja.dart';
import 'karta.dart';
import 'termin.dart';
import 'wspolne.dart';

class Szukaj extends StatefulWidget {
  const Szukaj({super.key});
  @override
  State<Szukaj> createState() => _SzukajState();
}

class _SzukajState extends State<Szukaj> {
  String _q = '';
  @override
  Widget build(BuildContext context) {
    final s = StanScope.of(context);
    final wyniki = s.u.szukaj(_q);
    return Scaffold(
      appBar: AppBar(
        title: TextField(
          autofocus: true,
          decoration: const InputDecoration(hintText: 'Nazwisko, rejestracja, rodzaj terminu…', filled: false, border: InputBorder.none),
          onChanged: (v) => setState(() => _q = v),
        ),
      ),
      body: Tresc(dzieci: [
        if (_q.trim().length >= 2 && wyniki.isEmpty) const Pusto('Nic nie znaleziono.'),
        if (_q.trim().length < 2) const Pusto('Wpisz co najmniej 2 znaki.'),
        for (final (m, rodzaj, opis, id) in wyniki)
          Card(
            child: ListTile(
              leading: IkonaModulu(m, rozmiar: 36),
              title: Text(opis),
              subtitle: Text(rodzaj == 'termin' ? 'Termin · ${moduly[m]!.etykieta}' : moduly[m]!.pojedynczo),
              onTap: () => Navigator.push(
                  context,
                  MaterialPageRoute(
                      builder: (_) => rodzaj == 'termin' ? SzczegolyTerminu(id!) : KartaObiektu(m, id!))),
            ),
          ),
      ]),
    );
  }
}
