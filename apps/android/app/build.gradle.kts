// build.gradle.kts -- This file is part of tiny_container.
//
// Copyright (C) 2026 Caten Hu
//
// Tiny Container is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published
// by the Free Software Foundation, either version 3 of the License,
// or any later version.
//
// Tiny Container is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty
// of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
// See the GNU General Public License for more details.
//
// You should have received a copy of the GNU General Public License
// along with this program.  If not, see http://www.gnu.org/licenses/.

import groovy.json.JsonSlurper

plugins {
    alias(libs.plugins.android.application)
}

// CI prepares this metadata once; local builds use the exact same version calculator.
val versionEnvironment = listOf("OMARCHY_ANDROID_VERSION_CODE", "OMARCHY_ANDROID_VERSION_NAME", "OMARCHY_ANDROID_SOURCE_SHA")
    .map { providers.environmentVariable(it).orNull }
val androidBuildVersion: Map<*, *> = if (versionEnvironment.all { it != null }) {
    mapOf("versionCode" to versionEnvironment[0], "versionName" to versionEnvironment[1], "sourceSha" to versionEnvironment[2])
} else {
    check(versionEnvironment.all { it == null }) { "Incomplete Android version metadata" }
    JsonSlurper().parseText(providers.exec {
        workingDir(rootProject.projectDir)
        commandLine("python3", rootProject.file("../../scripts/android-build.py").absolutePath, "version")
    }.standardOutput.asText.get()) as Map<*, *>
}
val androidSigningMode = providers.environmentVariable("OMARCHY_ANDROID_SIGNING_MODE").orElse("temporary-local").get()
check(androidSigningMode in setOf("stable-test", "temporary-pr", "temporary-local")) { "Unknown Android signing mode" }
val androidVersionCode = androidBuildVersion["versionCode"].toString().toInt()
check(androidVersionCode in 2..2_100_000_000) { "Android versionCode is outside supported bounds" }
val androidVersionName = androidBuildVersion["versionName"].toString()

// A previous all-in-one build can leave an ignored rootfs in src/main/assets.
// Check source sets before resource merging, including normal Android Studio builds.
val checkInstallerInputs by tasks.registering(Exec::class) {
    commandLine("python3", rootProject.file("../../scripts/android-build.py"), "check-installer-inputs")
}
tasks.named("preBuild") { dependsOn(checkInstallerInputs) }

android {
    namespace = "com.fct.tc4"
    // Device acceptance tests must never target the installed production application.
    testBuildType = "acceptance"
    compileSdk = 37

    defaultConfig {
        applicationId = "com.omarchy.android"
        minSdk = 28
        targetSdk = 37
        versionCode = 106
        versionName = "1.0.6"
        // CI may supply prepared metadata; local defaults and verification must agree.
        if (versionEnvironment.all { it != null }) {
            versionCode = androidVersionCode
            versionName = androidVersionName
        } else {
            check(androidVersionCode == versionCode && androidVersionName == versionName) {
                "Android release defaults disagree with version.properties"
            }
        }
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        ndk {
            abiFilters.add("arm64-v8a")
        }
    }

    val stableTestSigning = if (androidSigningMode == "stable-test") {
        signingConfigs.create("stableTest") {
            storeFile = file(providers.environmentVariable("OMARCHY_ANDROID_KEYSTORE_PATH").get())
            storePassword = providers.environmentVariable("OMARCHY_ANDROID_TEST_KEYSTORE_PASSWORD").get()
            keyAlias = "omarchy-android-test"
            keyPassword = storePassword
            storeType = "PKCS12"
        }
    } else null

    buildTypes {
        getByName("debug") {
            if (stableTestSigning != null) signingConfig = stableTestSigning
        }
        create("acceptance") {
            initWith(getByName("debug"))
            applicationIdSuffix = ".acceptance"
            versionNameSuffix = ".acceptance"
            matchingFallbacks += listOf("debug")
        }
        release {
            isDebuggable = false
            isMinifyEnabled = false
            // Preserve upgrades from earlier stable-test debug APKs. Untrusted
            // builds keep the existing temporary debug-key signing behavior.
            signingConfig = stableTestSigning ?: signingConfigs.getByName("debug")
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
    }
    buildFeatures {
        dataBinding = true // 此项目不使用dataBinding，这是为了AVNC依赖能正常工作
        viewBinding = true
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_11
        targetCompatibility = JavaVersion.VERSION_11
    }
    externalNativeBuild {
        cmake {
            path = file("src/main/cpp/CMakeLists.txt")
        }
    }
    packaging {
        jniLibs {
            useLegacyPackaging = true
            // Preserve the exact native triplet validated against its source receipt.
            keepDebugSymbols += setOf(
                "**/libproot-omarchy-readonly.so",
                "**/libproot-omarchy-loader-aarch64.so",
                "**/libproot-omarchy-loader-arm.so"
            )
        }
    }
}

dependencies {
    implementation(libs.terminal.lib)
    implementation(libs.androidx.activity.ktx)
    implementation(libs.androidx.appcompat)
    implementation(libs.androidx.constraintlayout)
    implementation(libs.androidx.core.animation)
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.lifecycle.runtime.ktx)
    implementation(libs.androidx.lifecycle.viewmodel.ktx)
    implementation(libs.androidx.fragment.ktx)
    implementation(libs.androidx.navigation.fragment.ktx)
    implementation(libs.material)
    implementation(libs.viewpagerindicator)
    implementation(libs.blurview)
    implementation(libs.snakeyaml)
    implementation(libs.coil)
    implementation(libs.coil.gif)
    implementation(libs.coil.svg)
    implementation(libs.avnc)
    implementation(libs.termux.x11)
    testImplementation(libs.junit)
    androidTestImplementation(libs.androidx.espresso.core)
    androidTestImplementation(libs.androidx.junit)
}
