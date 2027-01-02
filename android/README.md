# VetSense Android camera and offline photo prototype

This is an isolated Android project. The repository root remains the existing Python/SQLite/browser project. Android uses its own Room database and does not read, modify, or migrate the server database.

## Toolchain

- JDK 17 or newer (the project targets Java 17 bytecode)
- Gradle 8.13 through the committed Gradle Wrapper (`./gradlew`)
- Android SDK Platform 36 and Build Tools 36.0.0
- Kotlin Gradle plugin 2.2.21
- Android Gradle Plugin 8.11.1
- Compose BOM 2025.12.00
- CameraX 1.6.2 (stable; 1.7.0 is an RC line in the current Android release table)
- Room 2.8.5

These versions are pinned in Gradle files. The Gradle Wrapper scripts and wrapper JAR are included in this project. No separate system Gradle installation is required. On Ubuntu/WSL, configure the Android SDK once (for example, with Android Studio or the official command-line tools) and make `ANDROID_HOME` point to it. The project does not require an Android phone to compile or run local unit tests; a physical Android device is needed for meaningful camera testing.

## Build and run

After installing a JDK and Android SDK Platform 36 / Build Tools 36.0.0:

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
- Room-backed saved-case list and new-case flow. Cases and farmer-reported observations remain available after closing and reopening the app; no network operation is currently made.
- Multiple original JPEG photos in app-private `filesDir/case-photos/<case-id>/` storage. Room stores relative paths and metadata, not image BLOBs.
- Capture time, dimensions, byte count, SHA-256, quality state, species/type/age/symptom slots, provenance, sync state, review state, and training eligibility fields.
- GPS coordinates and associated GPS EXIF fields are removed before hashing. Orientation metadata is used to orient previews and dimensions; the photograph is retained in private storage after location metadata is removed.
- Captures enter a review state. Retaking removes only that pending capture; accepted photos remain associated with the case until explicitly removed.
- Separate, initially unchecked choices for case processing, photo upload, and future AI training. Saving choices records a timestamped case-level consent event; each accepted photo stores a separate upload/training consent snapshot. Choices reload after the app is closed and reopened. This prototype performs no upload or training.
- Each saved photograph displays its local contribution/review state. A local-only photo is explicitly labelled as not uploaded; no state is shown as server-acknowledged unless a future server acknowledgement supplies it.
- Abandoned capture files are cleaned up only when they are older than 24 hours and have no Room photo record; this avoids deleting a recent capture during a save/recovery window.
- Additive Room migrations `1 -> 2 -> 3 -> 4`; this 5D.1 increment does not require a schema change and there is no destructive fallback.

## Not implemented / verification limits

- Android synchronization and WorkManager upload are not implemented. Existing Python `/api/sync` accepts one optional photo as part of one case; it is not a multiple-child-photo endpoint. Repeated posting of multiple photos could conflict or duplicate cases. Android photos remain local and are never marked received or synchronized.
- Server-side consent, contribution storage, veterinary review API, training eligibility gate, withdrawal propagation, retention/deletion workflow, authentication, and HTTPS deployment are not implemented. Local consent withdrawals are recorded as negative case/photo events; they cannot notify a server because no Android sync endpoint exists.
- Farmer review history is read-only server snapshot groundwork. The app cannot mark an image veterinarian-verified or approved for training.
- No disease inference or diagnosis is performed. Image-quality checks are heuristic capture guidance, not clinical evidence.
- Build and unit-test commands are provided below. A successful APK build does not verify physical camera behavior. Real-device camera behavior and Android Room migration/instrumented tests must be run on an emulator or device before release.

Run the separate existing Python/browser suite from the repository root:

```bash
cd ~/Documents/drips-projects/vetsense
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests -v
```
