import java.util.Properties

plugins {
    id("com.android.application")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
}

// Podpis wydania: dane klucza TYLKO ze zmiennych środowiska (sekrety GitHub) albo z pliku key.properties
// poza repozytorium. Bez nich powstaje wyłącznie wersja próbna (inny identyfikator aplikacji).
val podpis = Properties().apply {
    val f = rootProject.file("key.properties")
    if (f.exists()) f.inputStream().use { load(it) }
}
fun wartosc(nazwa: String, env: String): String? = System.getenv(env) ?: podpis.getProperty(nazwa)
val plikKlucza = wartosc("storeFile", "NZK_KEYSTORE")
val produkcja = plikKlucza != null && file(plikKlucza).exists() && System.getenv("NZK_PROBA") != "1"

android {
    namespace = "io.github.maksiu0284.niezapominajka"
    compileSdk = 37
    ndkVersion = flutter.ndkVersion

    compileOptions {
        isCoreLibraryDesugaringEnabled = true
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    defaultConfig {
        applicationId = "io.github.maksiu0284.niezapominajka"
        minSdk = 26
        targetSdk = flutter.targetSdkVersion
        versionCode = flutter.versionCode
        versionName = flutter.versionName
        multiDexEnabled = true
        resValue("string", "nazwa_aplikacji", "Niezapominajka")
    }

    signingConfigs {
        if (produkcja) {
            create("wydanie") {
                storeFile = file(plikKlucza!!)
                storePassword = wartosc("storePassword", "NZK_KEYSTORE_HASLO")
                keyAlias = wartosc("keyAlias", "NZK_KLUCZ_ALIAS")
                keyPassword = wartosc("keyPassword", "NZK_KLUCZ_HASLO")
            }
        } else if (plikKlucza != null && file(plikKlucza).exists()) {
            create("proba") {
                storeFile = file(plikKlucza)
                storePassword = wartosc("storePassword", "NZK_KEYSTORE_HASLO")
                keyAlias = wartosc("keyAlias", "NZK_KLUCZ_ALIAS")
                keyPassword = wartosc("keyPassword", "NZK_KLUCZ_HASLO")
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            if (produkcja) {
                signingConfig = signingConfigs.getByName("wydanie")
            } else {
                // Wersja próbna: osobny identyfikator i nazwa, żeby nie pomylić jej z wydaniem.
                applicationIdSuffix = ".proba"
                versionNameSuffix = "-proba"
                resValue("string", "nazwa_aplikacji", "Niezapominajka (próba)")
                signingConfig = signingConfigs.findByName("proba") ?: signingConfigs.getByName("debug")
            }
        }
        debug {
            applicationIdSuffix = ".debug"
            resValue("string", "nazwa_aplikacji", "Niezapominajka (debug)")
        }
    }

    buildFeatures {
        resValues = true
    }

    packaging {
        jniLibs { useLegacyPackaging = false }
    }
}

kotlin {
    compilerOptions {
        jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
    }
}

dependencies {
    coreLibraryDesugaring("com.android.tools:desugar_jdk_libs:2.1.5")
    implementation("androidx.biometric:biometric:1.4.0")
}

flutter {
    source = "../.."
}
