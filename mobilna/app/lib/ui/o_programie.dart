// O programie: wersja, licencja, autor, biblioteki.

import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../logika/konfiguracja.dart';
import 'motyw.dart';
import 'wspolne.dart';

class OProgramie extends StatelessWidget {
  const OProgramie({super.key});
  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('O programie')),
      body: Formularz(dzieci: [
        Center(child: ClipRRect(borderRadius: BorderRadius.circular(18), child: Image.asset('assets/ikona.png', width: 88))),
        Text('Niezapominajka na telefon $wersjaProgramu (wersja testowa)',
            textAlign: TextAlign.center, style: Theme.of(context).textTheme.titleMedium),
        Text('Przypominajka ważnych terminów – wersja dla jednej osoby. Dane są tylko w tym telefonie, zaszyfrowane. '
            'Aplikacja nie ma dostępu do internetu.',
            textAlign: TextAlign.center, style: TextStyle(color: context.kolory.tekst2)),
        const Divider(),
        Text('Twórca: $autor ($autorEmail)'),
        Text('Licencja: $licencja. Kod źródłowy jest dostępny publicznie.'),
        OutlinedButton.icon(
            icon: const Icon(Icons.open_in_new),
            label: const Text('Strona programu (otworzy przeglądarkę)'),
            onPressed: () {
              context.stan.zewnetrznaOd = DateTime.now();
              launchUrl(Uri.parse(stronaProgramu), mode: LaunchMode.externalApplication);
            }),
        const Divider(),
        Text('Biblioteki', style: Theme.of(context).textTheme.titleMedium),
        for (final (n, l) in biblioteki) Text('$n – $l'),
        TextButton(onPressed: () => showLicensePage(context: context, applicationName: 'Niezapominajka'), child: const Text('Pełne licencje')),
      ]),
    );
  }
}
