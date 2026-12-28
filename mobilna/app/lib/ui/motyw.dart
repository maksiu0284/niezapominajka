// Wygląd zgodny z programem na komputer (app/static/css/app.css): kolory, zaokrąglenia, tryb ciemny.

import 'package:material_ui/material_ui.dart';

class Kolory extends ThemeExtension<Kolory> {
  final Color tlo, powierzchnia, powierzchnia2, ramka, tekst2, wyciszony;
  final Map<String, (Color, Color)> moduly; // (kolor, tło)
  final Map<String, (Color, Color)> statusy;
  const Kolory(
      {required this.tlo,
      required this.powierzchnia,
      required this.powierzchnia2,
      required this.ramka,
      required this.tekst2,
      required this.wyciszony,
      required this.moduly,
      required this.statusy});

  static const jasne = Kolory(
    tlo: Color(0xFFF2F5FA),
    powierzchnia: Color(0xFFFFFFFF),
    powierzchnia2: Color(0xFFF6F8FC),
    ramka: Color(0xFFD9E0EB),
    tekst2: Color(0xFF3E4A63),
    wyciszony: Color(0xFF65708A),
    moduly: {
      'employees': (Color(0xFF4F7D5C), Color(0xFFE1EBDF)),
      'vehicles': (Color(0xFF446A9A), Color(0xFFDFE6F0)),
      'machines': (Color(0xFFA9762F), Color(0xFFF1E6D2)),
      'company': (Color(0xFF81517B), Color(0xFFEEE1EB)),
    },
    statusy: {
      'overdue': (Color(0xFFB0443A), Color(0xFFF5DFDA)),
      'urgent': (Color(0xFFC06A23), Color(0xFFF7E5D2)),
      'soon': (Color(0xFFA48422), Color(0xFFF3EBCF)),
      'ok': (Color(0xFF4F7D5C), Color(0xFFE1EBDF)),
      'done': (Color(0xFF77848B), Color(0xFFE7E9E8)),
    },
  );

  static const ciemne = Kolory(
    tlo: Color(0xFF0F1626),
    powierzchnia: Color(0xFF162034),
    powierzchnia2: Color(0xFF1B2740),
    ramka: Color(0xFF2A3854),
    tekst2: Color(0xFFC1CBDD),
    wyciszony: Color(0xFF93A0B8),
    moduly: {
      'employees': (Color(0xFF8CC39B), Color(0xFF1E3328)),
      'vehicles': (Color(0xFF8DB1E6), Color(0xFF1D2D47)),
      'machines': (Color(0xFFE0AF68), Color(0xFF3A2E1B)),
      'company': (Color(0xFFD29BCB), Color(0xFF352439)),
    },
    statusy: {
      'overdue': (Color(0xFFF08A7E), Color(0xFF3D2125)),
      'urgent': (Color(0xFFF2A866), Color(0xFF3B2A1C)),
      'soon': (Color(0xFFE3C866), Color(0xFF353019)),
      'ok': (Color(0xFF8CC39B), Color(0xFF1E3328)),
      'done': (Color(0xFF93A0B8), Color(0xFF232D3E)),
    },
  );

  @override
  Kolory copyWith() => this;
  @override
  Kolory lerp(ThemeExtension<Kolory>? other, double t) => t < .5 ? this : (other as Kolory? ?? this);
}

ThemeData _motyw(Brightness jasnosc) {
  final ciemny = jasnosc == Brightness.dark;
  final k = ciemny ? Kolory.ciemne : Kolory.jasne;
  final primary = ciemny ? const Color(0xFF7FB0F5) : const Color(0xFF1F3B70);
  final scheme = ColorScheme.fromSeed(
    seedColor: const Color(0xFF4C8DE0),
    brightness: jasnosc,
    primary: primary,
    onPrimary: ciemny ? const Color(0xFF0D1526) : const Color(0xFFF4F7FD),
    secondary: ciemny ? const Color(0xFF7FB0F5) : const Color(0xFF4C8DE0),
    surface: k.powierzchnia,
    onSurface: ciemny ? const Color(0xFFE6ECF7) : const Color(0xFF18233A),
    error: ciemny ? const Color(0xFFF08A7E) : const Color(0xFFB0443A),
    outline: k.ramka,
  );
  final r = BorderRadius.circular(12);
  return ThemeData(
    useMaterial3: true,
    colorScheme: scheme,
    scaffoldBackgroundColor: k.tlo,
    extensions: [k],
    appBarTheme: AppBarTheme(
        backgroundColor: k.tlo, foregroundColor: scheme.onSurface, elevation: 0, scrolledUnderElevation: 1, centerTitle: false),
    cardTheme: CardThemeData(
        color: k.powierzchnia,
        elevation: 0,
        margin: const EdgeInsets.symmetric(vertical: 6),
        shape: RoundedRectangleBorder(borderRadius: r, side: BorderSide(color: k.ramka))),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: ciemny ? const Color(0xFF111A2C) : Colors.white,
      border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
      enabledBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(10), borderSide: BorderSide(color: k.ramka)),
      isDense: true,
    ),
    filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(minimumSize: const Size(48, 48), shape: RoundedRectangleBorder(borderRadius: r))),
    outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(minimumSize: const Size(48, 48), shape: RoundedRectangleBorder(borderRadius: r))),
    navigationBarTheme: NavigationBarThemeData(backgroundColor: k.powierzchnia, indicatorColor: scheme.primaryContainer),
    listTileTheme: const ListTileThemeData(contentPadding: EdgeInsets.symmetric(horizontal: 12)),
  );
}

final ThemeData motywJasny = _motyw(Brightness.light);
final ThemeData motywCiemny = _motyw(Brightness.dark);

extension KoloryKontekstu on BuildContext {
  Kolory get kolory => Theme.of(this).extension<Kolory>()!;
}
