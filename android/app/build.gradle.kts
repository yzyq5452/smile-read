plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

val syncWebAssets = tasks.register<Sync>("syncWebAssets") {
    val repoRoot = rootProject.projectDir.parentFile
    into(layout.projectDirectory.dir("src/main/assets"))
    from(repoRoot) {
        include("index.html")
        include("starread_data/**")
        exclude("starread_data/audio/**")
    }
}

tasks.named("preBuild") {
    dependsOn(syncWebAssets)
}

android {
    namespace = "com.smileread.app"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.smileread.app"
        minSdk = 24
        targetSdk = 35
        versionCode = 1
        versionName = "1.0.0"
    }

    val ksPath = System.getenv("SMILEREAD_KEYSTORE_PATH")
    val ksPassword = System.getenv("SMILEREAD_KEYSTORE_PASSWORD")
    val ksAlias = System.getenv("SMILEREAD_KEY_ALIAS")
    val ksKeyPassword = System.getenv("SMILEREAD_KEY_PASSWORD")
    val hasReleaseSigning = !ksPath.isNullOrBlank() &&
        !ksPassword.isNullOrBlank() &&
        !ksAlias.isNullOrBlank() &&
        !ksKeyPassword.isNullOrBlank() &&
        file(ksPath).exists()

    signingConfigs {
        if (hasReleaseSigning) {
            create("release") {
                storeFile = file(ksPath!!)
                storePassword = ksPassword
                keyAlias = ksAlias
                keyPassword = ksKeyPassword
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
            if (hasReleaseSigning) {
                signingConfig = signingConfigs.getByName("release")
            }
        }
        debug {
            isMinifyEnabled = false
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }

    androidResources {
        noCompress += listOf("js", "css", "json", "webp", "woff2")
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("androidx.activity:activity-ktx:1.9.3")
    implementation("androidx.webkit:webkit:1.12.1")
}
