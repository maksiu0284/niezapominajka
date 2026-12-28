// Powiadomienia w telefonie – bez internetu. Plan jest odświeżany przy każdym otwarciu aplikacji
// i po każdej zmianie terminów; Android przywraca go po ponownym uruchomieniu telefonu.

import 'package:flutter/foundation.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:flutter_timezone/flutter_timezone.dart';
import 'package:timezone/data/latest.dart' as tzdane;
import 'package:timezone/timezone.dart' as tz;

import '../logika/daty.dart';
import '../logika/plan_powiadomien.dart';
import 'uslugi.dart';

class StanPowiadomien {
  final bool wlaczone;
  final bool bezOszczedzania;
  final int zaplanowane;
  const StanPowiadomien(this.wlaczone, this.bezOszczedzania, this.zaplanowane);
}

class Powiadomienia {
  static final _p = FlutterLocalNotificationsPlugin();
  static bool _gotowe = false;
  static const _kanal = 'terminy';

  static Future<void> start() async {
    if (_gotowe) return;
    tzdane.initializeTimeZones();
    await _ustawStrefe();
    const ust = InitializationSettings(
      android: AndroidInitializationSettings('@mipmap/ic_launcher'),
      iOS: DarwinInitializationSettings(
          requestAlertPermission: false, requestBadgePermission: false, requestSoundPermission: false),
    );
    await _p.initialize(settings: ust);
    _gotowe = true;
  }

  static Future<void> _ustawStrefe() async {
    try {
      final s = await FlutterTimezone.getLocalTimezone();
      tz.setLocalLocation(tz.getLocation(s.identifier));
    } catch (_) {
      tz.setLocalLocation(tz.getLocation('Europe/Warsaw'));
    }
  }

  static Future<bool> popros() async {
    await start();
    if (defaultTargetPlatform == TargetPlatform.android) {
      return await _p
              .resolvePlatformSpecificImplementation<AndroidFlutterLocalNotificationsPlugin>()
              ?.requestNotificationsPermission() ??
          false;
    }
    return await _p
            .resolvePlatformSpecificImplementation<IOSFlutterLocalNotificationsPlugin>()
            ?.requestPermissions(alert: true, badge: false, sound: true) ??
        false;
  }

  static Future<bool> wlaczone() async {
    await start();
    if (defaultTargetPlatform == TargetPlatform.android) {
      return await _p
              .resolvePlatformSpecificImplementation<AndroidFlutterLocalNotificationsPlugin>()
              ?.areNotificationsEnabled() ??
          false;
    }
    final o = await _p.resolvePlatformSpecificImplementation<IOSFlutterLocalNotificationsPlugin>()?.checkPermissions();
    return o?.isEnabled ?? false;
  }

  static Future<int> zaplanowane() async {
    await start();
    return (await _p.pendingNotificationRequests()).length;
  }

  static Future<void> ustawieniaSystemu() async {
    await start();
    await _p.openAppNotificationSettings();
  }

  static const _szczegoly = NotificationDetails(
    android: AndroidNotificationDetails(_kanal, 'Terminy',
        channelDescription: 'Przypomnienia o terminach. Treść bez nazwisk i szczegółów.',
        importance: Importance.high,
        priority: Priority.high,
        visibility: NotificationVisibility.private,
        category: AndroidNotificationCategory.reminder),
    iOS: DarwinNotificationDetails(presentAlert: true, presentSound: true),
  );

  /// Przelicza plan na najbliższe 60 dni (najwyżej 60 powiadomień – iPhone pozwala na 64).
  static Future<int> odswiez(Uslugi u) async {
    await start();
    await _ustawStrefe();
    final s = u.b.ustawienia();
    final godzina = (int.tryParse(s['notify_hour'] ?? '') ?? 8).clamp(0, 23);
    final terminy = [
      for (final t in u.terminyOtwarte())
        if (parsujDate(t.termin) != null) TerminDoPlanu(parsujDate(t.termin)!, t.r['remind_days'] as int?)
    ];
    final now = tz.TZDateTime.now(tz.local);
    var od = dzisiaj(now);
    if (now.hour >= godzina) od = od.add(const Duration(days: 1));
    final plan = planuj(terminy,
        od: od,
        domyslnie: int.tryParse(s['remind_days'] ?? '') ?? 30,
        pilne: int.tryParse(s['urgent_days'] ?? '') ?? 7,
        powtorz: int.tryParse(s['notify_repeat_days'] ?? '') ?? 7);
    await _p.cancelAllPendingNotifications();
    var i = 0;
    for (final p in plan) {
      final kiedy = tz.TZDateTime(tz.local, p.dzien.year, p.dzien.month, p.dzien.day, godzina);
      if (!kiedy.isAfter(now)) continue;
      await _p.zonedSchedule(
          id: 1000 + i++,
          scheduledDate: kiedy,
          notificationDetails: _szczegoly,
          androidScheduleMode: AndroidScheduleMode.inexactAllowWhileIdle,
          title: p.tytul,
          body: p.tresc);
    }
    return i;
  }

  /// Próbne powiadomienie za 5 sekund (ustawienia → „Sprawdź powiadomienie”).
  static Future<void> probne() async {
    await start();
    await _p.zonedSchedule(
        id: 1,
        scheduledDate: tz.TZDateTime.now(tz.local).add(const Duration(seconds: 5)),
        notificationDetails: _szczegoly,
        androidScheduleMode: AndroidScheduleMode.inexactAllowWhileIdle,
        title: 'Niezapominajka',
        body: 'Próbne powiadomienie. Tak będą wyglądać przypomnienia o terminach.');
  }

  static Future<void> anulujWszystkie() async {
    await start();
    await _p.cancelAll();
  }
}
