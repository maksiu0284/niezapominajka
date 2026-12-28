// Blokada aplikacji: PIN lub hasło, rosnące opóźnienie po błędach, biometria związana z kluczem urządzenia.

import 'dart:convert';

import 'package:flutter/foundation.dart';

import '../logika/kopia_format.dart' show losoweBajty, sha256Hex;
import '../logika/kopia_format.dart' as kf;
import 'baza.dart';

const int bledyBezOpoznienia = 4;
const int maxOpoznienieS = 15 * 60;

Uint8List _skrotPinu(List<Object> a) {
  final pin = a[0] as String, sol = a[1] as Uint8List;
  return kf.wyprowadzKlucz(pin, sol, 16384, 8, 1);
}

bool _rowne(List<int> a, List<int> b) {
  if (a.length != b.length) return false;
  var r = 0;
  for (var i = 0; i < a.length; i++) {
    r |= a[i] ^ b[i];
  }
  return r == 0;
}

/// Ocena PIN-u/hasła; null = dobre.
String? ocenPin(String pin) {
  if (RegExp(r'^\d+$').hasMatch(pin)) {
    if (pin.length < 6) return 'PIN musi mieć co najmniej 6 cyfr.';
    if (RegExp(r'^(\d)\1+$').hasMatch(pin) || '01234567890'.contains(pin) || '09876543210'.contains(pin)) {
      return 'PIN jest zbyt prosty (powtórzone lub kolejne cyfry).';
    }
    return null;
  }
  if (pin.length < 8) return 'Hasło musi mieć co najmniej 8 znaków (albo użyj PIN-u z 6 cyfr).';
  return null;
}

class Sejf {
  final Baza b;
  Sejf(this.b);

  bool get maPin => b.ustawienie('pin_hash').isNotEmpty;

  Future<void> ustawPin(String pin) async {
    final sol = losoweBajty(16);
    final h = await compute(_skrotPinu, [pin, sol]);
    b.ustaw('pin_salt', base64.encode(sol));
    b.ustaw('pin_hash', base64.encode(h));
    b.ustaw('pin_fails', '0');
    b.ustaw('pin_next', '0');
  }

  /// Ile sekund trzeba jeszcze poczekać przed kolejną próbą.
  int czekaj() {
    final next = int.tryParse(b.ustawienie('pin_next', '0')) ?? 0;
    final s = ((next - DateTime.now().millisecondsSinceEpoch) / 1000).ceil();
    return s > 0 ? (s > maxOpoznienieS ? maxOpoznienieS : s) : 0;
  }

  int get bledy => int.tryParse(b.ustawienie('pin_fails', '0')) ?? 0;

  /// Sprawdza PIN. Zwraca true przy zgodności; błąd zwiększa licznik i opóźnienie (także po restarcie).
  Future<bool> sprawdz(String pin) async {
    if (czekaj() > 0) return false;
    final sol = base64.decode(b.ustawienie('pin_salt'));
    final wzor = base64.decode(b.ustawienie('pin_hash'));
    final h = await compute(_skrotPinu, [pin, Uint8List.fromList(sol)]);
    if (_rowne(h, wzor)) {
      b.ustaw('pin_fails', '0');
      b.ustaw('pin_next', '0');
      return true;
    }
    final n = bledy + 1;
    b.ustaw('pin_fails', '$n');
    if (n > bledyBezOpoznienia) {
      var s = 30 * (1 << ((n - bledyBezOpoznienia - 1).clamp(0, 10)));
      if (s > maxOpoznienieS) s = maxOpoznienieS;
      b.ustaw('pin_next', '${DateTime.now().millisecondsSinceEpoch + s * 1000}');
    }
    return false;
  }

  // ---------- biometria ----------
  bool get biometriaWlaczona => b.ustawienie('bio_hash').isNotEmpty;

  Uint8List nowyZnacznik() {
    final z = losoweBajty(32);
    b.ustaw('bio_hash', sha256Hex(z));
    return z;
  }

  bool znacznikZgodny(Uint8List z) => _rowne(utf8.encode(sha256Hex(z)), utf8.encode(b.ustawienie('bio_hash')));

  void wylaczBiometrie() => b.ustaw('bio_hash', '');
}
