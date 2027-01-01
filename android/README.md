# VetSense Android camera and offline photo prototype

This is an isolated Android project. The repository root remains the existing Python/SQLite/browser project. Android uses its own Room database and does not read, modify, or migrate the server database.

## Toolchain

- JDK 17
- Gradle 8.13
- Android SDK Platform 36 and Build Tools installed through Android Studio SDK Manager
- Kotlin Gradle plugin 2.2.21
- Android Gradle Plugin 8.11.1
- Compose BOM 2025.12.00
- CameraX 1.6.2 (stable; 1.7.0 is an RC line in the current Android release table)
- Room 2.8.5

These versions are pinned in Gradle files. The current WSL environment has no Java, Gradle, or Android SDK configured. No tools were installed.

The project currently has no Gradle wrapper scripts or wrapper JAR. After temporarily installing Gradle 8.13, generate the project wrapper once from this directory:

```bash
cd ~/Documents/drips-projects/vetsense/android
gradle wrapper --gradle-version 8.13 --distribution-type bin
```

Keep the generated `gradlew`, `gradlew.bat`, and `gradle/wrapper/` files with the project. Use `./gradlew` for later builds so the project selects Gradle 8.13 consistently.

## Build and run

After installing JDK 17, Gradle 8.13, and Android SDK Platform 36:

```bash
cd ~/Documents/drips-projects/vetsense/android
./gradlew :app:testDebugUnitTest
./gradlew :app:assembleDebug
```

Connect or start an Android emulator with API 26 or later, then install the debug APK:

```bash
./gradlew :app:installDebug
```

Run the instrumented Room and private-file tests on an emulator or device:

```bash
./gradlew :app:connectedDebugAndroidTest
```

## Implemented locally

- CameraX preview, tap-to-focus, zoom, optional torch, front/rear switching where available, and basic brightness/possible-blur guidance.
- Offline case shell and farmer-reported observations in Room. A case row is created on device before relying on network operations; no network operation is currently made.
- Multiple original JPEG photos in app-private `filesDir/case-photos/<case-id>/` storage. Room stores relative paths and metadata, not image BLOBs.
- Capture time, dimensions, byte count, SHA-256, quality state, species/type/age/symptom slots, provenance, sync state, review state, and training eligibility fields.
- GPS EXIF fields are removed before hashing. Orientation metadata is used to orient previews and dimensions; the original is retained.
- Captures enter a review state. Retaking removes only that pending capture; accepted photos remain associated with the case until explicitly removed.
- Separate, initially unchecked choices for case processing, photo upload, and future AI training. Choices are timestamped locally. This prototype performs no upload or training.
- Additive Room migrations `1 -> 2 -> 3 -> 4`; there is no destructive fallback.

## Not implemented / verification limits

- Android synchronization and WorkManager upload are not implemented. Existing Python `/api/sync` accepts one optional photo as part of one case; it is not a multiple-child-photo endpoint. Repeated posting of multiple photos could conflict or duplicate cases. Android photos remain local and are never marked received or synchronized.
- Server-side consent, contribution storage, veterinary review API, training eligibility gate, withdrawal propagation, retention/deletion workflow, authentication, and HTTPS deployment are not implemented. Local consent withdrawals are recorded as negative events.
- Farmer review history is read-only server snapshot groundwork. The app cannot mark an image veterinarian-verified or approved for training.
- No disease inference or diagnosis is performed. Image-quality checks are heuristic capture guidance, not clinical evidence.
- The Android sources have not been built in this WSL environment because Java/Gradle/Android SDK are absent. Real-device camera behavior and Android Room migration/instrumented tests remain unverified.

Run the separate existing Python/browser suite from the repository root:

```bash
cd ~/Documents/drips-projects/vetsense
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests -v
```
