// Niezapominajka na telefon – kod systemowy Androida.
// Klucz bazy: losowe 32 bajty zaszyfrowane kluczem AES z Android Keystore (klucz nie opuszcza urządzenia,
// nie trafia do kopii). Biometria: osobny klucz Keystore wymagający potwierdzenia biometrią
// i unieważniany po dodaniu nowego odcisku palca lub twarzy.
package io.github.maksiu0284.niezapominajka

import android.content.ActivityNotFoundException
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.PowerManager
import android.provider.Settings
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyPermanentlyInvalidatedException
import android.security.keystore.KeyProperties
import android.view.WindowManager
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricManager.Authenticators.BIOMETRIC_STRONG
import androidx.biometric.BiometricPrompt
import androidx.core.content.ContextCompat
import androidx.core.content.FileProvider
import io.flutter.embedding.android.FlutterFragmentActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import java.io.File
import java.security.KeyStore
import java.security.SecureRandom
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

class MainActivity : FlutterFragmentActivity() {
    private val aliasBazy = "niezapominajka_baza"
    private val aliasBio = "niezapominajka_biometria"

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // Blokada zrzutów ekranu i zasłonięty podgląd na liście ostatnich aplikacji.
        window.setFlags(WindowManager.LayoutParams.FLAG_SECURE, WindowManager.LayoutParams.FLAG_SECURE)
        if (Build.VERSION.SDK_INT >= 33) setRecentsScreenshotEnabled(false)
    }

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "niezapominajka/natywne").setMethodCallHandler { call, result ->
            try {
                when (call.method) {
                    "kluczBazy" -> result.success(kluczBazy(call.argument<Boolean>("utworz") == true))
                    "maKluczBazy" -> result.success(plikKlucza().exists() && keystore().containsAlias(aliasBazy))
                    "usunKlucze" -> {
                        usunKlucze(); result.success(null)
                    }
                    "biometriaStan" -> result.success(biometriaStan())
                    "biometriaWlacz" -> biometriaWlacz(call.argument<ByteArray>("znacznik")!!, result)
                    "biometriaOdczyt" -> biometriaOdczyt(result)
                    "biometriaWylacz" -> {
                        biometriaWylacz(); result.success(null)
                    }
                    "otworzPlik" -> result.success(otworzPlik(call.argument<String>("sciezka")!!, call.argument<String>("mime")!!))
                    "bezOszczedzania" -> {
                        val pm = getSystemService(POWER_SERVICE) as PowerManager
                        result.success(pm.isIgnoringBatteryOptimizations(packageName))
                    }
                    "ustawieniaBaterii" -> {
                        startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
                        result.success(null)
                    }
                    "ustawieniaPowiadomien" -> {
                        startActivity(Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, packageName))
                        result.success(null)
                    }
                    else -> result.notImplemented()
                }
            } catch (e: Exception) {
                result.error("blad", e.javaClass.simpleName, null)
            }
        }
    }

    private fun keystore(): KeyStore = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }

    // noBackupFilesDir: katalog wyłączony z każdej kopii systemowej.
    private fun plikKlucza() = File(noBackupFilesDir, "klucz_bazy.bin")
    private fun plikBio() = File(noBackupFilesDir, "biometria.bin")

    private fun kluczAes(alias: String, bio: Boolean): SecretKey {
        val ks = keystore()
        (ks.getKey(alias, null) as? SecretKey)?.let { return it }
        val b = KeyGenParameterSpec.Builder(alias, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setKeySize(256)
            .setRandomizedEncryptionRequired(true)
        if (bio) {
            b.setUserAuthenticationRequired(true)
            b.setInvalidatedByBiometricEnrollment(true)
            if (Build.VERSION.SDK_INT >= 30) b.setUserAuthenticationParameters(0, KeyProperties.AUTH_BIOMETRIC_STRONG)
        }
        val gen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        if (Build.VERSION.SDK_INT >= 28 && packageManager.hasSystemFeature("android.hardware.strongbox_keystore")) {
            try {
                b.setIsStrongBoxBacked(true)
                gen.init(b.build())
                return gen.generateKey()
            } catch (e: Exception) {
                b.setIsStrongBoxBacked(false)
            }
        }
        gen.init(b.build())
        return gen.generateKey()
    }

    private fun kluczBazy(utworz: Boolean): ByteArray {
        val f = plikKlucza()
        if (f.exists()) {
            val d = f.readBytes()
            val c = Cipher.getInstance("AES/GCM/NoPadding")
            c.init(Cipher.DECRYPT_MODE, kluczAes(aliasBazy, false), GCMParameterSpec(128, d, 0, 12))
            return c.doFinal(d, 12, d.size - 12)
        }
        if (!utworz) throw IllegalStateException("brak klucza")
        val k = ByteArray(32).also { SecureRandom().nextBytes(it) }
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.ENCRYPT_MODE, kluczAes(aliasBazy, false))
        val ct = c.doFinal(k)
        val tmp = File(noBackupFilesDir, "klucz_bazy.tmp")
        tmp.writeBytes(c.iv + ct)
        if (!tmp.renameTo(f)) throw IllegalStateException("zapis klucza")
        return k
    }

    private fun usunKlucze() {
        val ks = keystore()
        for (a in listOf(aliasBazy, aliasBio)) if (ks.containsAlias(a)) ks.deleteEntry(a)
        plikKlucza().delete()
        plikBio().delete()
    }

    private fun biometriaStan(): String =
        when (BiometricManager.from(this).canAuthenticate(BIOMETRIC_STRONG)) {
            BiometricManager.BIOMETRIC_SUCCESS -> "dostepna"
            BiometricManager.BIOMETRIC_ERROR_NONE_ENROLLED -> "niezapisana"
            BiometricManager.BIOMETRIC_ERROR_NO_HARDWARE -> "brak"
            else -> "niedostepna"
        }

    private fun prompt(tytul: String, cipher: Cipher, ok: (Cipher) -> Unit, blad: (String) -> Unit) {
        val info = BiometricPrompt.PromptInfo.Builder()
            .setTitle(tytul)
            .setSubtitle("Niezapominajka")
            .setNegativeButtonText("Użyj PIN-u")
            .setAllowedAuthenticators(BIOMETRIC_STRONG)
            .build()
        val p = BiometricPrompt(this, ContextCompat.getMainExecutor(this), object : BiometricPrompt.AuthenticationCallback() {
            override fun onAuthenticationSucceeded(r: BiometricPrompt.AuthenticationResult) {
                val c = r.cryptoObject?.cipher
                if (c == null) blad("blad") else ok(c)
            }
            override fun onAuthenticationError(code: Int, msg: CharSequence) = blad("anulowano")
        })
        p.authenticate(info, BiometricPrompt.CryptoObject(cipher))
    }

    private fun biometriaWlacz(znacznik: ByteArray, result: MethodChannel.Result) {
        biometriaWylacz()
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        try {
            c.init(Cipher.ENCRYPT_MODE, kluczAes(aliasBio, true))
        } catch (e: Exception) {
            result.success(false); return
        }
        prompt("Włącz odblokowanie biometrią", c, { ok ->
            try {
                val ct = ok.doFinal(znacznik)
                plikBio().writeBytes(ok.iv + ct)
                result.success(true)
            } catch (e: Exception) {
                result.success(false)
            }
        }, { result.success(false) })
    }

    private fun biometriaOdczyt(result: MethodChannel.Result) {
        val f = plikBio()
        if (!f.exists()) {
            result.error("uniewazniony", "brak", null); return
        }
        val d = f.readBytes()
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        try {
            c.init(Cipher.DECRYPT_MODE, kluczAes(aliasBio, true), GCMParameterSpec(128, d, 0, 12))
        } catch (e: KeyPermanentlyInvalidatedException) {
            biometriaWylacz(); result.error("uniewazniony", "zmiana biometrii", null); return
        } catch (e: Exception) {
            result.error("blad", e.javaClass.simpleName, null); return
        }
        prompt("Odblokuj Niezapominajkę", c, { ok ->
            try {
                result.success(ok.doFinal(d, 12, d.size - 12))
            } catch (e: Exception) {
                result.error("blad", "odczyt", null)
            }
        }, { k -> result.error(k, k, null) })
    }

    private fun biometriaWylacz() {
        val ks = keystore()
        if (ks.containsAlias(aliasBio)) ks.deleteEntry(aliasBio)
        plikBio().delete()
    }

    private fun otworzPlik(sciezka: String, mime: String): Boolean {
        val f = File(sciezka)
        val dozwolony = File(cacheDir, "nzk-tymczasowe/otwarte").canonicalPath
        if (!f.canonicalPath.startsWith(dozwolony + File.separator)) return false
        val uri: Uri = FileProvider.getUriForFile(this, "$packageName.pliki", f)
        val i = Intent(Intent.ACTION_VIEW).setDataAndType(uri, mime).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        return try {
            startActivity(Intent.createChooser(i, "Otwórz w aplikacji"))
            true
        } catch (e: ActivityNotFoundException) {
            false
        }
    }
}
