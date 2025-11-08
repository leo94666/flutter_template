plugins {
    id("com.android.application")
    id("kotlin-android")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
}

// Read CHANNEL from environment for native injection; fallback to 'default' with validation
var envChannel: String = System.getenv("CHANNEL") ?: "default"
val channelRegex = Regex("^[a-z][a-z0-9_]*$")
if (!channelRegex.matches(envChannel)) {
    println("Invalid CHANNEL '$envChannel' in environment; falling back to 'default'")
    envChannel = "default"
}

android {
    namespace = "com.example.template"
    compileSdk = flutter.compileSdkVersion
    ndkVersion = flutter.ndkVersion

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_11
        targetCompatibility = JavaVersion.VERSION_11
    }

    kotlinOptions {
        jvmTarget = JavaVersion.VERSION_11.toString()
    }

    buildFeatures {
        buildConfig = true
    }

    defaultConfig {
        // TODO: Specify your own unique Application ID (https://developer.android.com/studio/build/application-id.html).
        applicationId = "com.example.template"
        // You can update the following values to match your application needs.
        // For more information, see: https://flutter.dev/to/review-gradle-config.
        minSdk = flutter.minSdkVersion
        targetSdk = flutter.targetSdkVersion
        versionCode = flutter.versionCode
        versionName = flutter.versionName

        // Inject channel into BuildConfig and manifest placeholders
        buildConfigField("String", "CHANNEL", "\"$envChannel\"")
        manifestPlaceholders["CHANNEL"] = envChannel
    }

    buildTypes {
        release {
            // Signing with the debug keys for now, so `flutter run --release` works.
            signingConfig = signingConfigs.getByName("debug")
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                file("proguard-rules.pro")
            )
        }
    }

    flavorDimensions += listOf("store")
    productFlavors {
        // Unified default flavor (formerly 'official')
        create("default") {
            dimension = "store"
            applicationIdSuffix = ".default"
            resValue("string", "app_name", "template (Default)")
        }}
}

flutter {
    source = "../.."
}

