// Niezapominajka na telefon – wersja dla jednej osoby, dane tylko w telefonie.
// Copyright (C) 2026 Maksymilian Staszewski. Licencja AGPL-3.0.

import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:cupertino_ui/cupertino_ui.dart' show GlobalCupertinoLocalizations;
import 'package:flutter_localizations/flutter_localizations.dart' show GlobalWidgetsLocalizations;

import 'stan.dart';
import 'ui/blokada.dart';
import 'ui/glowny.dart';
import 'ui/kreator.dart';
import 'ui/motyw.dart';
import 'ui/wspolne.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  final stan = Stan();
  runApp(Aplikacja(stan: stan));
  stan.start();
}

class Aplikacja extends StatefulWidget {
  final Stan stan;
  const Aplikacja({super.key, required this.stan});
  @override
  State<Aplikacja> createState() => _AplikacjaState();
}

class _AplikacjaState extends State<Aplikacja> with WidgetsBindingObserver {
  bool _zaslona = false;
  DateTime? _wyjscie;
  Timer? _bezczynnosc;
  final _nawigator = GlobalKey<NavigatorState>();

  Stan get s => widget.stan;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    s.addListener(_zmiana);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    s.removeListener(_zmiana);
    _bezczynnosc?.cancel();
    super.dispose();
  }

  bool _byloOdblokowane = false;
  void _zmiana() {
    if (_byloOdblokowane && !s.odblokowana) {
      // po zablokowaniu wracamy na ekran główny – nic z poprzednich ekranów nie zostaje pod blokadą
      _nawigator.currentState?.popUntil((r) => r.isFirst);
    }
    _byloOdblokowane = s.odblokowana;
    _ruch();
  }

  void _ruch() {
    _bezczynnosc?.cancel();
    if (!s.odblokowana || !s.gotowa) return;
    _bezczynnosc = Timer(Duration(minutes: s.minutyBlokady), () => s.zablokuj());
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState st) {
    switch (st) {
      case AppLifecycleState.inactive:
      case AppLifecycleState.hidden:
        setState(() => _zaslona = true); // zasłona na liście ostatnich aplikacji (iPhone)
      case AppLifecycleState.paused:
        setState(() => _zaslona = true);
        _wyjscie ??= DateTime.now();
      case AppLifecycleState.resumed:
        final w = _wyjscie;
        _wyjscie = null;
        final zewn = s.zewnetrznaOd;
        s.zewnetrznaOd = null;
        if (w != null && s.odblokowana) {
          // Wyjście z aplikacji blokuje ją; wyjątek: krótki wybór pliku lub wysłanie SMS z aplikacji (do 2 minut).
          final krotko = zewn != null && DateTime.now().difference(zewn) < const Duration(minutes: 2);
          if (!krotko) s.zablokuj();
        }
        if (s.gotowa && s.skonfigurowana) s.zmianaTerminow();
        setState(() => _zaslona = false);
        _ruch();
      case AppLifecycleState.detached:
        break;
    }
  }

  @override
  Widget build(BuildContext context) {
    return StanScope(
      stan: s,
      child: Listener(
        behavior: HitTestBehavior.translucent,
        onPointerDown: (_) => _ruch(),
        child: MaterialApp(
          navigatorKey: _nawigator,
          title: 'Niezapominajka',
          debugShowCheckedModeBanner: false,
          theme: motywJasny,
          darkTheme: motywCiemny,
          locale: const Locale('pl'),
          supportedLocales: const [Locale('pl')],
          localizationsDelegates: const [
            GlobalMaterialLocalizations.delegate,
            GlobalWidgetsLocalizations.delegate,
            GlobalCupertinoLocalizations.delegate,
          ],
          builder: (context, child) => Stack(children: [
            child!,
            if (s.gotowa && s.skonfigurowana && s.sejf.maPin && !s.odblokowana) const Positioned.fill(child: Blokada()),
            if (_zaslona) const Positioned.fill(child: Zaslona()),
          ]),
          home: const _Start(),
        ),
      ),
    );
  }
}

class _Start extends StatelessWidget {
  const _Start();
  @override
  Widget build(BuildContext context) {
    final s = StanScope.of(context);
    if (s.bladStartu != null) return BladStartu(s.bladStartu!);
    if (!s.gotowa) return const Scaffold(body: Center(child: CircularProgressIndicator()));
    if (!s.skonfigurowana) return const Kreator();
    if (!s.sejf.maPin) return const NowyPin(poPrzywroceniu: true);
    if (!s.odblokowana) return const Scaffold();
    return const Glowny();
  }
}

class Zaslona extends StatelessWidget {
  const Zaslona({super.key});
  @override
  Widget build(BuildContext context) {
    return ColoredBox(
      color: Theme.of(context).scaffoldBackgroundColor,
      child: Center(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          ClipRRect(borderRadius: BorderRadius.circular(20), child: Image.asset('assets/ikona.png', width: 96)),
          const SizedBox(height: 12),
          Text('Niezapominajka', style: Theme.of(context).textTheme.titleLarge),
        ]),
      ),
    );
  }
}
