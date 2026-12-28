// Niezapominajka na telefon – kod systemowy iPhone'a.
// Klucz bazy w pęku kluczy (Keychain) z dostępem „tylko to urządzenie”: nie trafia do iCloud ani do kopii
// przenoszonych na inny telefon. Biometria: osobny wpis chroniony Face ID / Touch ID, unieważniany po zmianie
// zapisanych twarzy lub odcisków (biometryCurrentSet).
import Flutter
import LocalAuthentication
import QuickLook
import Security
import UIKit

@main
@objc class AppDelegate: FlutterAppDelegate, FlutterImplicitEngineDelegate {
  override func application(
    _ application: UIApplication,
    didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?
  ) -> Bool {
    return super.application(application, didFinishLaunchingWithOptions: launchOptions)
  }

  func didInitializeImplicitFlutterEngine(_ engineBridge: FlutterImplicitEngineBridge) {
    GeneratedPluginRegistrant.register(with: engineBridge.pluginRegistry)
    if let r = engineBridge.pluginRegistry.registrar(forPlugin: "NiezapominajkaNatywne") {
      Natywne.zarejestruj(r.messenger())
    }
  }
}

final class Natywne: NSObject, QLPreviewControllerDataSource {
  static let shared = Natywne()
  static var kanal: FlutterMethodChannel?
  private let usluga = "io.github.maksiu0284.niezapominajka"
  private var podglad: URL?

  static func zarejestruj(_ m: FlutterBinaryMessenger) {
    let k = FlutterMethodChannel(name: "niezapominajka/natywne", binaryMessenger: m)
    k.setMethodCallHandler { call, result in shared.obsluz(call, result) }
    kanal = k
  }

  func obsluz(_ call: FlutterMethodCall, _ result: @escaping FlutterResult) {
    let a = call.arguments as? [String: Any] ?? [:]
    switch call.method {
    case "kluczBazy":
      if let k = czytaj("klucz_bazy") { result(FlutterStandardTypedData(bytes: k)); return }
      guard a["utworz"] as? Bool == true else { result(FlutterError(code: "brak", message: "brak klucza", details: nil)); return }
      var k = Data(count: 32)
      let s = k.withUnsafeMutableBytes { SecRandomCopyBytes(kSecRandomDefault, 32, $0.baseAddress!) }
      guard s == errSecSuccess, zapisz("klucz_bazy", k, kontrola: nil) else {
        result(FlutterError(code: "blad", message: "zapis klucza", details: nil)); return
      }
      result(FlutterStandardTypedData(bytes: k))
    case "maKluczBazy":
      result(czytaj("klucz_bazy") != nil)
    case "usunKlucze":
      usun("klucz_bazy"); usun("biometria"); result(nil)
    case "biometriaStan":
      let c = LAContext()
      var e: NSError?
      if c.canEvaluatePolicy(.deviceOwnerAuthenticationWithBiometrics, error: &e) { result("dostepna"); return }
      if let le = e as? LAError, le.code == .biometryNotEnrolled { result("niezapisana"); return }
      if let le = e as? LAError, le.code == .biometryNotAvailable { result("brak"); return }
      result("niedostepna")
    case "biometriaWlacz":
      guard let z = (a["znacznik"] as? FlutterStandardTypedData)?.data else { result(false); return }
      usun("biometria")
      guard let ac = SecAccessControlCreateWithFlags(nil, kSecAttrAccessibleWhenPasscodeSetThisDeviceOnly, .biometryCurrentSet, nil) else {
        result(false); return
      }
      result(zapisz("biometria", z, kontrola: ac))
    case "biometriaOdczyt":
      let ctx = LAContext()
      ctx.localizedReason = "Odblokuj Niezapominajkę"
      ctx.localizedCancelTitle = "Użyj PIN-u"
      DispatchQueue.global(qos: .userInitiated).async {
        var q = self.zapytanie("biometria")
        q[kSecReturnData as String] = true
        q[kSecMatchLimit as String] = kSecMatchLimitOne
        q[kSecUseAuthenticationContext as String] = ctx
        var out: AnyObject?
        let s = SecItemCopyMatching(q as CFDictionary, &out)
        DispatchQueue.main.async {
          switch s {
          case errSecSuccess: result(FlutterStandardTypedData(bytes: out as! Data))
          case errSecItemNotFound: result(FlutterError(code: "uniewazniony", message: "brak wpisu", details: nil))
          case errSecUserCanceled: result(FlutterError(code: "anulowano", message: nil, details: nil))
          default: result(FlutterError(code: "blad", message: "\(s)", details: nil))
          }
        }
      }
    case "biometriaWylacz":
      usun("biometria"); result(nil)
    case "wykluczZKopii":
      guard let p = a["sciezka"] as? String else { result(nil); return }
      var u = URL(fileURLWithPath: p, isDirectory: true)
      var v = URLResourceValues()
      v.isExcludedFromBackup = true
      try? u.setResourceValues(v)
      result(nil)
    case "otworzPlik":
      guard let p = a["sciezka"] as? String,
            let root = UIApplication.shared.connectedScenes.compactMap({ ($0 as? UIWindowScene)?.keyWindow }).first?.rootViewController
      else { result(false); return }
      podglad = URL(fileURLWithPath: p)
      let q = QLPreviewController()
      q.dataSource = self
      root.present(q, animated: true)
      result(true)
    case "bezOszczedzania":
      result(true)
    default:
      result(FlutterMethodNotImplemented)
    }
  }

  // QuickLook: podgląd wewnątrz aplikacji, bez przekazywania pliku innym aplikacjom.
  func numberOfPreviewItems(in controller: QLPreviewController) -> Int { podglad == nil ? 0 : 1 }
  func previewController(_ controller: QLPreviewController, previewItemAt index: Int) -> QLPreviewItem { podglad! as NSURL }

  private func zapytanie(_ konto: String) -> [String: Any] {
    [kSecClass as String: kSecClassGenericPassword,
     kSecAttrService as String: usluga,
     kSecAttrAccount as String: konto,
     kSecAttrSynchronizable as String: false]
  }

  private func czytaj(_ konto: String) -> Data? {
    var q = zapytanie(konto)
    q[kSecReturnData as String] = true
    q[kSecMatchLimit as String] = kSecMatchLimitOne
    var out: AnyObject?
    return SecItemCopyMatching(q as CFDictionary, &out) == errSecSuccess ? out as? Data : nil
  }

  private func zapisz(_ konto: String, _ d: Data, kontrola: SecAccessControl?) -> Bool {
    usun(konto)
    var q = zapytanie(konto)
    q[kSecValueData as String] = d
    if let k = kontrola {
      q[kSecAttrAccessControl as String] = k
    } else {
      q[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
    }
    return SecItemAdd(q as CFDictionary, nil) == errSecSuccess
  }

  private func usun(_ konto: String) {
    SecItemDelete(zapytanie(konto) as CFDictionary)
  }
}
