import java.io.File

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
    id("org.jetbrains.kotlin.plugin.serialization")
    id("com.chaquo.python")
    id("io.github.takahirom.roborazzi")
}

fun findBuildPython(): String {
    System.getenv("CHAQUOPY_BUILD_PYTHON")?.takeIf { it.isNotBlank() }?.let { return it }
    val candidates = listOf(
        "/usr/bin/python3.13",
        "/usr/bin/python3.12",
        "/usr/bin/python3.11",
        "/usr/bin/python3.10",
    )
    return candidates.firstOrNull { File(it).canExecute() }
        ?: error("Set CHAQUOPY_BUILD_PYTHON to a Python 3.8-3.13 interpreter (see justfile).")
}

// Shared add-on source comes from the parent repository. Android-compatible
// generated Python/assets stay under build/.
val addonRepo = rootProject.layout.projectDirectory.dir("../addon")
val generatedAddon = layout.buildDirectory.dir("generated/aihints")

val syncAddonCore = tasks.register<Exec>("syncAddonCore") {
    group = "aihints"
    description = "Materialise shared AI-Hints core and renderer from parent addon/."
    workingDir = rootProject.projectDir
    val out = generatedAddon.get().asFile
    commandLine(
        findBuildPython(),
        rootProject.file("tools/materialize_core.py").absolutePath,
        "--addon", addonRepo.asFile.absolutePath,
        "--dest", File(out, "python/ai_hints_core").absolutePath,
        "--assets", File(out, "assets").absolutePath,
        "--manifest", File(out, "MANIFEST.json").absolutePath,
    )
    inputs.dir(addonRepo)
    inputs.file(rootProject.file("tools/materialize_core.py"))
    inputs.file(rootProject.file("tools/gen_schema.py"))
    outputs.dir(generatedAddon)
    doFirst {
        val addon = addonRepo.asFile
        if (!addon.isDirectory || !File(addon, "config.json").isFile) {
            throw GradleException(
                "Shared AI-Hints add-on source is missing at ${addon.absolutePath}."
            )
        }
    }
}

tasks.named("preBuild") { dependsOn(syncAddonCore) }

// The generated tree is also a source dir for Chaquopy and the asset merger, so
// those tasks need an explicit dependency (Gradle cannot infer it from srcDir).
tasks.matching { it.name.contains("PythonSources") || it.name.endsWith("Assets") }
    .configureEach { dependsOn(syncAddonCore) }

// Chaquopy writes assets/chaquopy/build.json in filesystem-walk order, which
// differs between build machines and breaks reproducible builds (F-Droid
// verifies our signed APK against its own rebuild). Sort its keys so the
// packaged file is byte-identical everywhere. Chaquopy generates the file in
// generate<Variant>PythonMiscAssets (after merge<Variant>Assets), so hook
// that task's end and, as a final guarantee, the start of
// compress<Variant>Assets, which is the last step before packaging.
fun sortChaquopyBuildJson() {
    val buildDir = layout.buildDirectory.get().asFile
    if (!buildDir.isDirectory) return
    val buildJsonFiles = buildDir.walkTopDown()
        .filter { it.isFile && it.name == "build.json" && it.parentFile.name == "chaquopy" }
        .toList()
    if (buildJsonFiles.isNotEmpty()) {
        project.exec {
            commandLine(
                findBuildPython(),
                rootProject.file("tools/sort_chaquopy_build_json.py").absolutePath,
                *buildJsonFiles.map { it.absolutePath }.toTypedArray(),
            )
        }
    }
}

tasks.matching { it.name.startsWith("generate") && it.name.endsWith("PythonMiscAssets") }
    .configureEach { doLast { sortChaquopyBuildJson() } }
tasks.matching { it.name.startsWith("compress") && it.name.endsWith("Assets") }
    .configureEach { doFirst { sortChaquopyBuildJson() } }

android {
    namespace = "dev.aihints.companion"
    compileSdk = 34
    buildToolsVersion = "34.0.0"

    // Chaquopy requires ndk.abiFilters on every variant (incompatible with AGP
    // splits.abi). Pass -PabiFilters=arm64-v8a or -PabiFilters=x86_64 to build
    // separate per-CPU release APKs; debug builds default to both ABIs.
    val requestedAbis = providers.gradleProperty("abiFilters").orNull
        ?.split(",")
        ?.map { it.trim() }
        ?.filter { it.isNotEmpty() }
        ?.takeIf { it.isNotEmpty() }
        ?: listOf("arm64-v8a", "x86_64")

    defaultConfig {
        applicationId = "dev.aihints.companion"
        minSdk = 24
        targetSdk = 34
        versionCode = providers.gradleProperty("companionVersionCode").orNull?.toInt() ?: 19
        versionName = providers.gradleProperty("companionVersionName").orNull ?: "1.1.12"

        ndk {
            abiFilters += requestedAbis
        }
    }

    signingConfigs {
        val ciKeystorePath = System.getenv("ANDROID_KEYSTORE_FILE")
        if (!ciKeystorePath.isNullOrBlank()) {
            create("ci") {
                storeFile = file(ciKeystorePath)
                storePassword = System.getenv("ANDROID_KEYSTORE_PASSWORD")
                keyAlias = System.getenv("ANDROID_KEY_ALIAS")
                keyPassword = System.getenv("ANDROID_KEY_PASSWORD")
            }
        }
    }

    buildTypes {
        debug {
            // Keep CI debug artifacts update-compatible across workflow runs.
            if (signingConfigs.findByName("ci") != null) {
                signingConfig = signingConfigs.getByName("ci")
            }
        }
        release {
            // R8 code & resource shrinking strips unused classes (including
            // unused icons from material-icons-extended) from release APKs.
            isMinifyEnabled = true
            isShrinkResources = true
            // No AGP dependency metadata in the signing block: F-Droid's
            // reproducible-build check rejects it.
            dependenciesInfo {
                includeInApk = false
                includeInBundle = false
            }
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            if (signingConfigs.findByName("ci") != null) {
                signingConfig = signingConfigs.getByName("ci")
            }
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }

    sourceSets.getByName("main") {
        assets.srcDir(generatedAddon.map { it.dir("assets") })
    }

    testOptions {
        unitTests {
            isIncludeAndroidResources = true
        }
    }

    packaging {
        resources.excludes += setOf("/META-INF/{AL2.0,LGPL2.1}")
    }
}

chaquopy {
    defaultConfig {
        version = "3.11"
        buildPython(findBuildPython())
        pyc {
            src = false
        }
    }
    sourceSets {
        getByName("main") {
            srcDir(generatedAddon.map { it.dir("python") })
        }
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.7")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.8.7")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.8.7")
    implementation("androidx.activity:activity-compose:1.9.3")
    implementation("androidx.navigation:navigation-compose:2.8.4")
    implementation("androidx.work:work-runtime-ktx:2.9.1")

    implementation(platform("androidx.compose:compose-bom:2024.10.01"))
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-extended")
    debugImplementation("androidx.compose.ui:ui-tooling")
    debugImplementation("androidx.compose.ui:ui-test-manifest")

    testImplementation("junit:junit:4.13.2")
    testImplementation("org.robolectric:robolectric:4.14.1")
    testImplementation("androidx.compose.ui:ui-test-junit4")
    testImplementation("androidx.test:core:1.6.1")
    testImplementation("androidx.test.ext:junit:1.2.1")
    testImplementation("io.github.takahirom.roborazzi:roborazzi:1.38.0")

    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.9.0")
    implementation("org.jetbrains.kotlinx:kotlinx-serialization-json:1.7.3")

    implementation("org.nanohttpd:nanohttpd:2.3.1")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
}
