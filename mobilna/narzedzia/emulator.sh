#!/bin/bash
# Uruchamiane w emulatorze przez GitHub Actions (katalog mobilna/app).
set -uo pipefail
R=raport-emulatora.txt
: > $R
adb shell getprop ro.build.version.sdk | sed 's/^/API: /' | tee -a $R
adb logcat -c
# 1) pełna ścieżka w aplikacji (kreator, szyfrowanie, kopia, blokada, wyczyszczenie)
flutter test integration_test --dart-define=NZK_TEST=true --reporter expanded 2>&1 | tee -a $R
WYNIK=${PIPESTATUS[0]}
# 2) logi systemowe nie mogą zawierać danych z testu
if adb logcat -d | grep -E "Fikcyjny-Testowy-Zxq|Tajny-Dokument-Zxq|Haslo-kopii-123|482915"; then
  echo "BŁĄD: dane z testu w logach systemu" | tee -a $R; WYNIK=1
else
  echo "Logi systemu: bez danych z testu" | tee -a $R
fi
# 3) gotowy APK (wydanie próbne): uprawnienia, porty, ruch sieciowy, kopia systemowa
APK=build/app/outputs/flutter-apk/app-release.apk
PKG=io.github.maksiu0284.niezapominajka.proba
adb install -r $APK | tee -a $R
adb shell monkey -p $PKG -c android.intent.category.LAUNCHER 1 > /dev/null
sleep 15
UID_APP=$(adb shell dumpsys package $PKG | grep -m1 -oE "userId=[0-9]+" | cut -d= -f2)
echo "UID aplikacji: $UID_APP" | tee -a $R
adb shell dumpsys package $PKG | grep -E "granted=true|flags=|pkgFlags" | tee -a $R
if adb shell dumpsys package $PKG | grep -E "android.permission.INTERNET"; then echo "BŁĄD: INTERNET" | tee -a $R; WYNIK=1; fi
if adb shell dumpsys package $PKG | grep -m1 "pkgFlags" | grep -q ALLOW_BACKUP; then echo "BŁĄD: ALLOW_BACKUP" | tee -a $R; WYNIK=1; fi
# gniazda sieciowe należące do aplikacji (kolumna uid w /proc/net/*)
GN=$(adb shell "cat /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6 2>/dev/null" | awk -v u="$UID_APP" '$8==u' | wc -l)
echo "Gniazda sieciowe aplikacji (otwarte porty i połączenia): $GN" | tee -a $R
[ "$GN" = "0" ] || WYNIK=1
# liczniki ruchu sieciowego aplikacji
adb shell dumpsys netstats detail 2>/dev/null | grep -A3 "uid=$UID_APP" | tee -a $R || true
adb shell "cat /proc/uid_stat/$UID_APP/tcp_snd /proc/uid_stat/$UID_APP/tcp_rcv" 2>/dev/null | tee -a $R || true
# restart telefonu: powiadomienia przywracane przez odbiornik BOOT_COMPLETED (tylko zgłoszenie stanu)
adb shell dumpsys alarm | grep -c "$PKG" | sed 's/^/Alarmy aplikacji: /' | tee -a $R
adb uninstall $PKG > /dev/null
echo "WYNIK: $WYNIK" | tee -a $R
exit $WYNIK
