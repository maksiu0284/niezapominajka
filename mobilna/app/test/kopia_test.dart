import 'dart:io';
import 'dart:typed_data';
import 'package:flutter_test/flutter_test.dart';
import 'package:niezapominajka/logika/kopia_format.dart';

void main() {
  test('nzk: zapis i odczyt, wykrycie zmian', () {
    final sol = losoweBajty(16);
    final k = wyprowadzKlucz('Haslo-kopii-1', sol, 1024, 8, 1);
    final dane = Uint8List.fromList(List.generate(2 * porcja + 77, (i) => i % 251));
    final z = zaszyfruj(dane, k, sol, par: [1024, 8, 1]);
    expect(odszyfruj(z, k), dane);
    final ucieta = Uint8List.sublistView(z, 0, z.length - 100);
    expect(() => odszyfruj(ucieta, k), throwsA(isA<BladKopii>()));
    final zmieniona = Uint8List.fromList(z)..[dlugoscNaglowka + 50] ^= 1;
    expect(() => odszyfruj(zmieniona, k), throwsA(isA<BladKopii>()));
    expect(() => odszyfruj(z, wyprowadzKlucz('zle', sol, 1024, 8, 1)), throwsA(isA<BladKopii>()));
    File('/tmp/z_dart.nzk').writeAsBytesSync(zaszyfruj(Uint8List.fromList('ala ma kota'.codeUnits), wyprowadzKlucz('Haslo-kopii-1', sol), sol));
  });
  test('nzk z Pythona', () {
    final f = File('/tmp/z_py.nzk');
    if (!f.existsSync()) return;
    final b = f.readAsBytesSync();
    final h = czytajNaglowek(b);
    final k = wyprowadzKlucz('Haslo-kopii-1', h.sol, h.n, h.r, h.p);
    expect(String.fromCharCodes(odszyfruj(b, k)), 'dane z komputera');
  });
}
