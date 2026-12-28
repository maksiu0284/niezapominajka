// Kod systemowy Androida (Kotlin) i iPhone'a (Swift): klucz bazy w Android Keystore / iOS Keychain,
// biometria związana z kluczem, otwieranie plików, stan oszczędzania baterii.


import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

class Natywne {
  static const _k = MethodChannel('niezapominajka/natywne');

  /// Klucz bazy (32 B). Tworzony przy pierwszym wywołaniu; chroniony kluczem urządzenia, nie trafia do kopii systemowej.
  static Future<Uint8List> kluczBazy({required bool utworz}) async {
    final r = await _k.invokeMethod<Uint8List>('kluczBazy', {'utworz': utworz});
    if (r == null || r.length != 32) throw StateError('Brak klucza bazy w tym urządzeniu.');
    return r;
  }

  static Future<bool> maKluczBazy() async => await _k.invokeMethod<bool>('maKluczBazy') ?? false;

  /// Usuwa klucz bazy i klucz biometrii (wyczyszczenie aplikacji).
  static Future<void> usunKlucze() => _k.invokeMethod('usunKlucze');

  /// „brak”, „niedostepna”, „niezapisana” albo „dostepna”.
  static Future<String> biometriaStan() async => await _k.invokeMethod<String>('biometriaStan') ?? 'brak';

  /// Zapisuje [znacznik] chroniony biometrią (unieważniany po dodaniu nowego odcisku lub twarzy).
  /// Zwraca true, gdy się udało.
  static Future<bool> biometriaWlacz(Uint8List znacznik) async =>
      await _k.invokeMethod<bool>('biometriaWlacz', {'znacznik': znacznik}) ?? false;

  /// Odczyt znacznika po potwierdzeniu biometrią. Wynik: (znacznik, null) albo (null, „anulowano” /
  /// „uniewazniony” / „blad”).
  static Future<(Uint8List?, String?)> biometriaOdczyt() async {
    try {
      final r = await _k.invokeMethod<Uint8List>('biometriaOdczyt');
      return (r, r == null ? 'blad' : null);
    } on PlatformException catch (e) {
      return (null, e.code);
    }
  }

  static Future<void> biometriaWylacz() => _k.invokeMethod('biometriaWylacz');

  /// Wyklucza katalog z kopii iCloud (iOS). Na Androidzie kopie wyłącza manifest.
  static Future<void> wykluczZKopii(String sciezka) async {
    if (defaultTargetPlatform == TargetPlatform.iOS) {
      await _k.invokeMethod('wykluczZKopii', {'sciezka': sciezka});
    }
  }

  /// Otwiera plik tymczasowy w innej aplikacji (Android) albo w podglądzie systemu (iOS).
  static Future<bool> otworzPlik(String sciezka, String mime) async =>
      await _k.invokeMethod<bool>('otworzPlik', {'sciezka': sciezka, 'mime': mime}) ?? false;

  /// Android: czy aplikacja jest zwolniona z oszczędzania baterii. iOS: zawsze true.
  static Future<bool> bezOszczedzania() async {
    if (defaultTargetPlatform != TargetPlatform.android) return true;
    return await _k.invokeMethod<bool>('bezOszczedzania') ?? true;
  }

  static Future<void> ustawieniaBaterii() => _k.invokeMethod('ustawieniaBaterii');

  static Future<void> ustawieniaPowiadomien() => _k.invokeMethod('ustawieniaPowiadomien');
}
