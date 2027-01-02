package org.vetsense.camera

import android.Manifest
import android.content.pm.PackageManager
import android.graphics.Bitmap
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.core.Camera
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.Checkbox
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.foundation.border
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.compose.foundation.layout.offset
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.room.Room
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.withContext
import org.vetsense.camera.quality.FrameAssessment
import org.vetsense.camera.quality.LightingState
import org.vetsense.camera.storage.CasePhoto
import org.vetsense.camera.storage.ConsentPurpose
import org.vetsense.camera.storage.PhotoConsentRecord
import org.vetsense.camera.storage.PhotoDatabase
import org.vetsense.camera.storage.LocalCase
import org.vetsense.camera.storage.PrivatePhotoStore
import org.vetsense.camera.storage.qualityStatus
import java.io.File
import java.util.UUID
import java.util.concurrent.Executors

private data class PendingPhoto(val photo: CasePhoto, val file: File)

@Composable
fun CameraScreen(caseId: String, onBack: () -> Unit) {
    val context = LocalContext.current
    val lifecycleOwner = LocalLifecycleOwner.current
    val scope = rememberCoroutineScope()
    val database = remember {
        Room.databaseBuilder(context.applicationContext, PhotoDatabase::class.java, "vetsense-camera.db")
            .addMigrations(PhotoDatabase.MIGRATION_1_2)
            .addMigrations(PhotoDatabase.MIGRATION_2_3)
            .addMigrations(PhotoDatabase.MIGRATION_3_4)
            .build()
    }
    val store = remember { PrivatePhotoStore(context.applicationContext) }
    val photos by database.casePhotoDao().observeForCase(caseId).collectAsState(initial = emptyList())
    val caseConsentHistory by database.casePhotoDao().observeConsentHistory(caseId).collectAsState(initial = emptyList())
    val localCase by database.localCaseDao().observe(caseId).collectAsState(initial = null)
    var symptomsDraft by remember(caseId) { mutableStateOf("") }
    val cameraExecutor = remember { Executors.newSingleThreadExecutor() }
    var hasPermission by remember {
        mutableStateOf(ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED)
    }
    var permissionDenied by remember { mutableStateOf(false) }
    var cameraAvailable by remember { mutableStateOf<Boolean?>(null) }
    var cameraRetryToken by remember { mutableIntStateOf(0) }
    var lensFacing by remember { mutableStateOf(CameraSelector.LENS_FACING_BACK) }
    var canSwitchLens by remember { mutableStateOf(false) }
    var camera by remember { mutableStateOf<Camera?>(null) }
    var currentCapture by remember { mutableStateOf<ImageCapture?>(null) }
    var focusPoint by remember { mutableStateOf<Pair<Float, Float>?>(null) }
    var focusSuccess by remember { mutableStateOf<Boolean?>(null) }
    var zoom by remember { mutableFloatStateOf(0f) }
    var frameAssessment by remember { mutableStateOf<FrameAssessment?>(null) }
    var pendingPhoto by remember { mutableStateOf<PendingPhoto?>(null) }
    var photoToDelete by remember { mutableStateOf<CasePhoto?>(null) }
    var photoForWithdrawal by remember { mutableStateOf<CasePhoto?>(null) }
    var storageMessage by remember { mutableStateOf<String?>(null) }
    var consentToCaseProcessing by remember { mutableStateOf(false) }
    var consentToPhotoUpload by remember { mutableStateOf(false) }
    var consentToTraining by remember { mutableStateOf(false) }
    var showConsentDialog by remember { mutableStateOf(false) }

    val permissionLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        hasPermission = granted
        permissionDenied = !granted
    }

    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) {
                hasPermission = ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
    }

    LaunchedEffect(hasPermission) {
        if (hasPermission) {
            cameraAvailable = null
            camera = null
            currentCapture = null
        }
    }

    LaunchedEffect(caseId) {
        val now = System.currentTimeMillis()
        database.localCaseDao().insertIfMissing(LocalCase(caseId, createdAtMillis = now, updatedAtMillis = now))
        // Captures interrupted before Room acceptance are not visible in the case list. Keep a
        // 24-hour recovery window, then remove only old files with no Room record.
        withContext(Dispatchers.IO) {
            store.cleanupOrphanedFiles(
                database.casePhotoDao().allLocalFileReferences().toSet(),
                System.currentTimeMillis() - 24L * 60L * 60L * 1000L,
            )
        }
        val savedChoices = database.casePhotoDao().observeConsentHistory(caseId).first()
        consentToCaseProcessing = latestCaseConsent(savedChoices, ConsentPurpose.CASE_PROCESSING)
        consentToPhotoUpload = latestCaseConsent(savedChoices, ConsentPurpose.PHOTO_UPLOAD)
        consentToTraining = latestCaseConsent(savedChoices, ConsentPurpose.FUTURE_AI_TRAINING)
    }

    LaunchedEffect(localCase?.caseId) {
        symptomsDraft = localCase?.farmerReportedSymptoms.orEmpty()
    }

    LaunchedEffect(caseId, symptomsDraft) {
        delay(300)
        database.localCaseDao().updateSymptoms(caseId, symptomsDraft, System.currentTimeMillis())
    }

    DisposableEffect(Unit) {
        onDispose {
            cameraExecutor.shutdown()
            database.close()
        }
    }

    Column(
        modifier = Modifier.fillMaxSize().background(MaterialTheme.colorScheme.surface).padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Text("Take a clear poultry photo", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
        OutlinedButton(onClick = onBack) { Text("My saved cases") }
        OutlinedTextField(
            value = symptomsDraft,
            onValueChange = { updated -> symptomsDraft = updated },
            label = { Text("What have you noticed? (optional)") },
            supportingText = { Text("Saved on this phone. Describe what you see; do not enter a confirmed diagnosis.") },
            modifier = Modifier.fillMaxWidth(),
            minLines = 1,
            maxLines = 3,
        )
        Text("Move closer to the affected area. Hold your phone steady and keep it in the frame.", style = MaterialTheme.typography.bodyMedium)
        Text("Optional permissions (saved only on this phone)", style = MaterialTheme.typography.labelLarge, fontWeight = FontWeight.SemiBold)
        OutlinedButton(onClick = { showConsentDialog = true }) { Text("Privacy and photo permissions") }
        Text("This prototype saves photos on this phone and does not upload them.", style = MaterialTheme.typography.bodySmall)

        BoxWithConstraints(modifier = Modifier.weight(1f).fillMaxWidth()) {
            val previewHeight = maxHeight
            if (pendingPhoto == null && hasPermission && cameraAvailable != false) {
                CameraPreview(
                    lifecycleOwner = lifecycleOwner,
                    lensFacing = lensFacing,
                    retryToken = cameraRetryToken,
                    executor = cameraExecutor,
                    onCamera = { activeCamera, activeCameraCapture, switchAvailable ->
                        camera = activeCamera
                        currentCapture = activeCameraCapture
                        cameraAvailable = true
                        canSwitchLens = switchAvailable
                    },
                    onUnavailable = {
                        camera = null
                        currentCapture = null
                        cameraAvailable = false
                    },
                    onAssessment = { frameAssessment = it },
                    onFocusTap = { xFraction, yFraction, accepted ->
                        focusPoint = xFraction to yFraction
                        focusSuccess = accepted
                    },
                    modifier = Modifier.fillMaxSize(),
                )
                // A simple framing guide, not an automatic crop or a disease locator.
                Box(
                    modifier = Modifier.align(Alignment.Center).fillMaxWidth(0.72f).height(previewHeight * 0.48f)
                        .border(2.dp, Color.White.copy(alpha = 0.9f), RoundedCornerShape(18.dp)),
                )
                focusPoint?.let { (x, y) ->
                    val color = if (focusSuccess == true) Color(0xff6ee7a0) else Color(0xffffdc72)
                    Box(
                        modifier = Modifier
                            .offset { IntOffset((maxWidth.toPx() * x).toInt() - 24.dp.roundToPx(), (previewHeight.toPx() * y).toInt() - 24.dp.roundToPx()) }
                            .size(48.dp).border(2.dp, color, CircleShape),
                    )
                }
                frameAssessment?.let { assessment ->
                    Text(
                        assessment.farmerMessage,
                        modifier = Modifier.align(Alignment.BottomCenter).fillMaxWidth().padding(10.dp)
                            .background(Color.Black.copy(alpha = 0.72f), RoundedCornerShape(10.dp)).padding(10.dp),
                        color = Color.White,
                    )
                }
            } else if (pendingPhoto != null) {
                PhotoReview(pendingPhoto!!, store, Modifier.fillMaxSize())
            } else {
                Column(
                    modifier = Modifier.fillMaxSize().background(MaterialTheme.colorScheme.surfaceVariant, RoundedCornerShape(16.dp)).padding(20.dp),
                    verticalArrangement = Arrangement.Center,
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    val message = when {
                        !hasPermission -> "VetSense needs camera access to take a photo. You can still keep this screen open and grant permission when ready."
                        cameraAvailable == false -> "VetSense could not start a usable camera. Check that another app is not using it."
                        else -> "Starting the camera…"
                    }
                    Text(message)
                    if (!hasPermission) {
                        Spacer(Modifier.height(12.dp))
                        Button(onClick = { permissionLauncher.launch(Manifest.permission.CAMERA) }) {
                            Text(if (permissionDenied) "Try camera permission again" else "Allow camera")
                        }
                        if (permissionDenied) Text("If permission was blocked, enable Camera for VetSense in Android Settings.", modifier = Modifier.padding(top = 8.dp))
                    } else if (cameraAvailable == false) {
                        Spacer(Modifier.height(12.dp))
                        Button(onClick = { cameraAvailable = null; cameraRetryToken++ }) { Text("Try camera again") }
                    }
                }
            }
        }

        frameAssessment?.let { assessment ->
            Text("Lighting: ${assessment.lighting.label()}", style = MaterialTheme.typography.labelLarge)
        }

        pendingPhoto?.let { pending ->
            Text("Review this photo. Accepting saves it with this case; retaking keeps earlier accepted photos.")
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.fillMaxWidth()) {
                OutlinedButton(
                    modifier = Modifier.weight(1f),
                    onClick = {
                        if (!store.delete(pending.file)) storageMessage = "Could not remove this retake. Your other photos are safe."
                        else {
                            pendingPhoto = null
                            storageMessage = null
                        }
                    },
                ) { Text("Retake") }
                Button(
                    modifier = Modifier.weight(1f),
                    onClick = {
                        scope.launch {
                            try {
                                val acceptedAt = System.currentTimeMillis()
                                // Snapshot the case-level photo permissions onto this photo so a
                                // future server can evaluate the exact choice in force at capture.
                                val records = buildList {
                                    add(PhotoConsentRecord(UUID.randomUUID().toString(), "PHOTO", pending.photo.photoId, ConsentPurpose.PHOTO_UPLOAD, consentToPhotoUpload, "camera-consent-prototype-v1", acceptedAt))
                                    add(PhotoConsentRecord(UUID.randomUUID().toString(), "PHOTO", pending.photo.photoId, ConsentPurpose.FUTURE_AI_TRAINING, consentToTraining, "camera-consent-prototype-v1", acceptedAt))
                                }
                                database.casePhotoDao().insertPhotoWithConsent(pending.photo, records)
                                pendingPhoto = null
                                storageMessage = "Photo saved on this phone with your separate permission choices. Nothing was uploaded."
                            } catch (error: Exception) {
                                storageMessage = "Photo is still on this phone, but could not be added to the case: ${error.message ?: "storage error"}"
                            }
                        }
                    },
                ) { Text("Accept photo") }
            }
        } ?: Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
            if (canSwitchLens) {
                OutlinedButton(onClick = {
                    lensFacing = if (lensFacing == CameraSelector.LENS_FACING_BACK) CameraSelector.LENS_FACING_FRONT else CameraSelector.LENS_FACING_BACK
                    camera = null
                }) { Text("Switch camera") }
            }
            if (camera?.cameraInfo?.hasFlashUnit() == true) {
                OutlinedButton(onClick = {
                    val enabled = camera?.cameraInfo?.torchState?.value == 0
                    camera?.cameraControl?.enableTorch(enabled)
                }) { Text("Torch") }
            }
            Button(
                modifier = Modifier.weight(1f).height(52.dp),
                enabled = hasPermission && cameraAvailable != false && camera != null,
                onClick = {
                    if (camera == null) return@Button
                    try {
                        val (photoId, file) = store.newCaptureFile(caseId)
                        val options = ImageCapture.OutputFileOptions.Builder(file).build()
                        val capture = currentCapture
                        if (capture == null) {
                            store.delete(file)
                            storageMessage = "The camera is still starting. Try again in a moment."
                            return@Button
                        }
                        capture.takePicture(options, cameraExecutor, object : ImageCapture.OnImageSavedCallback {
                            override fun onImageSaved(output: ImageCapture.OutputFileResults) {
                                scope.launch {
                                try {
                                    val metadata = withContext(Dispatchers.IO) { store.inspect(file) }
                                    val photo = CasePhoto(
                                        photoId = photoId,
                                        caseId = caseId,
                                        localFileReference = file.relativeTo(context.filesDir).path,
                                        capturedAtMillis = System.currentTimeMillis(),
                                        width = metadata.width,
                                        height = metadata.height,
                                        fileSizeBytes = metadata.fileSizeBytes,
                                        qualityStatus = qualityStatus(frameAssessment),
                                        sha256 = metadata.sha256,
                                    )
                                    pendingPhoto = PendingPhoto(photo, file)
                                    storageMessage = null
                                } catch (_: Exception) {
                                    store.delete(file)
                                    storageMessage = "VetSense could not read that photo. Please retake it."
                                }
                                }
                            }
                            override fun onError(exception: ImageCaptureException) {
                                store.delete(file)
                                ContextCompat.getMainExecutor(context).execute {
                                    storageMessage = "Photo was not saved. Check free space and try again."
                                }
                            }
                        })
                    } catch (error: Exception) {
                        storageMessage = "Photo storage is unavailable. Check free space and try again."
                    }
                },
            ) { Text("Take photo", style = MaterialTheme.typography.titleMedium) }
        }

        if (camera != null && pendingPhoto == null) {
            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
                Text("Zoom", style = MaterialTheme.typography.labelMedium)
                Slider(value = zoom, onValueChange = { value -> zoom = value; camera?.cameraControl?.setLinearZoom(value) }, modifier = Modifier.weight(1f))
            }
        }

        if (photos.isNotEmpty()) {
            Text("Saved photos (${photos.size})", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
            LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                items(photos, key = { it.photoId }) { photo ->
                    Card(onClick = { photoToDelete = photo }, border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline)) {
                        Column(Modifier.width(112.dp).padding(5.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                            PhotoThumbnail(photo, store)
                            Text("${photo.width} × ${photo.height}", style = MaterialTheme.typography.labelSmall)
                            Text(photo.syncState.displayText(), style = MaterialTheme.typography.labelSmall)
                            Text("Review: ${photo.reviewStatus.name.lowercase().replace('_', ' ')}", style = MaterialTheme.typography.labelSmall)
                            Row {
                                TextButton(onClick = { photoForWithdrawal = photo }) { Text("Withdraw", style = MaterialTheme.typography.labelSmall) }
                                TextButton(onClick = { photoToDelete = photo }) { Text("Remove", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.error) }
                            }
                        }
                    }
                }
            }
        }

        storageMessage?.let { Text(it, color = MaterialTheme.colorScheme.primary, style = MaterialTheme.typography.bodySmall) }
        Button(
            modifier = Modifier.fillMaxWidth().height(50.dp),
            enabled = photos.isNotEmpty() && pendingPhoto == null,
            onClick = { storageMessage = "${photos.size} photo${if (photos.size == 1) "" else "s"} saved on this phone. None has been uploaded." },
        ) { Text("Saved contribution status") }
    }

    if (photoToDelete != null) {
        val photo = photoToDelete!!
        AlertDialog(
            onDismissRequest = { photoToDelete = null },
            title = { Text("Remove this photo?") },
            text = { Text("This removes only the selected local photo. Other photos in this case stay saved.") },
            confirmButton = {
                TextButton(onClick = {
                    scope.launch {
                        val file = File(context.filesDir, photo.localFileReference)
                        try {
                            database.casePhotoDao().delete(photo.photoId, caseId)
                            if (!store.delete(file)) storageMessage = "Photo was removed from this case, but its private file could not be cleared."
                        } catch (_: Exception) {
                            storageMessage = "Could not remove this photo. It remains saved with the case."
                        } finally { photoToDelete = null }
                    }
                }) { Text("Remove photo") }
            },
            dismissButton = { TextButton(onClick = { photoToDelete = null }) { Text("Keep it") } },
        )
    }

    if (photoForWithdrawal != null) {
        val photo = photoForWithdrawal!!
        AlertDialog(
            onDismissRequest = { photoForWithdrawal = null },
            title = { Text("Withdraw photo permissions?") },
            text = { Text("This records that VetSense no longer has your permission to process this case, upload this photo, or consider this photo for future AI training. The change is saved on this phone; no server withdrawal is available in this prototype.") },
            confirmButton = {
                TextButton(onClick = {
                    scope.launch {
                        val now = System.currentTimeMillis()
                        database.casePhotoDao().insertConsentRecords(
                            listOf(
                                // Case-level denials stop these permissions being inherited by
                                // any later photos in this case. Photo-level denials document
                                // the explicit withdrawal for the selected image.
                                PhotoConsentRecord(UUID.randomUUID().toString(), "CASE", caseId, ConsentPurpose.CASE_PROCESSING, false, "camera-consent-prototype-v1", now, now),
                                PhotoConsentRecord(UUID.randomUUID().toString(), "CASE", caseId, ConsentPurpose.PHOTO_UPLOAD, false, "camera-consent-prototype-v1", now, now),
                                PhotoConsentRecord(UUID.randomUUID().toString(), "CASE", caseId, ConsentPurpose.FUTURE_AI_TRAINING, false, "camera-consent-prototype-v1", now, now),
                                PhotoConsentRecord(UUID.randomUUID().toString(), "PHOTO", photo.photoId, ConsentPurpose.PHOTO_UPLOAD, false, "camera-consent-prototype-v1", now, now),
                                PhotoConsentRecord(UUID.randomUUID().toString(), "PHOTO", photo.photoId, ConsentPurpose.FUTURE_AI_TRAINING, false, "camera-consent-prototype-v1", now, now),
                            ),
                        )
                        consentToCaseProcessing = false
                        consentToPhotoUpload = false
                        consentToTraining = false
                        storageMessage = "Withdrawal saved on this phone. No server copy exists in this prototype."
                        photoForWithdrawal = null
                    }
                }) { Text("Withdraw") }
            },
            dismissButton = { TextButton(onClick = { photoForWithdrawal = null }) { Text("Keep permissions") } },
        )
    }

    if (showConsentDialog) {
        AlertDialog(
            onDismissRequest = {
                // Back/outside-tap cancels edits; only Save choices writes consent records.
                consentToCaseProcessing = latestCaseConsent(caseConsentHistory, ConsentPurpose.CASE_PROCESSING)
                consentToPhotoUpload = latestCaseConsent(caseConsentHistory, ConsentPurpose.PHOTO_UPLOAD)
                consentToTraining = latestCaseConsent(caseConsentHistory, ConsentPurpose.FUTURE_AI_TRAINING)
                showConsentDialog = false
            },
            title = { Text("Choose photo permissions") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text("Each choice is separate. AI training is optional; leaving it off will not stop you saving a case or photos.")
                    ConsentChoice("Use this case information and photos for VetSense analysis, if available", consentToCaseProcessing) { consentToCaseProcessing = it }
                    ConsentChoice("Upload these photos and share them with a veterinarian for review", consentToPhotoUpload) { consentToPhotoUpload = it }
                    ConsentChoice("Use these photos and case details for future AI model training", consentToTraining) { consentToTraining = it }
                    Text("Choices are saved on this phone. Each photo stores a snapshot of upload and training choices. No upload or AI training occurs in this prototype.")
                }
            },
            confirmButton = {
                TextButton(onClick = {
                    scope.launch {
                        try {
                            val now = System.currentTimeMillis()
                            val previous = caseConsentHistory
                                .filter { it.subjectType == "CASE" }
                                .groupBy { it.purpose }
                                .mapValues { (_, records) -> records.maxByOrNull { it.recordedAtMillis } }
                            val choices = listOf(
                                ConsentPurpose.CASE_PROCESSING to consentToCaseProcessing,
                                ConsentPurpose.PHOTO_UPLOAD to consentToPhotoUpload,
                                ConsentPurpose.FUTURE_AI_TRAINING to consentToTraining,
                            )
                            database.casePhotoDao().insertConsentRecords(choices.map { (purpose, granted) ->
                                val wasGranted = previous[purpose]?.granted == true
                                PhotoConsentRecord(
                                    UUID.randomUUID().toString(), "CASE", caseId, purpose, granted,
                                    "camera-consent-prototype-v1", now,
                                    if (wasGranted && !granted) now else null,
                                )
                            })
                            showConsentDialog = false
                            storageMessage = "Your separate permissions have been saved on this phone. No data was uploaded."
                        } catch (_: Exception) {
                            storageMessage = "Could not save these permissions. Please try again."
                        }
                    }
                }) { Text("Save choices") }
            },
        )
    }
}

@Composable
private fun ConsentChoice(label: String, checked: Boolean, onCheckedChange: (Boolean) -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
        Checkbox(checked = checked, onCheckedChange = onCheckedChange)
        Text(label, style = MaterialTheme.typography.bodySmall)
    }
}

@Composable
private fun PhotoReview(pending: PendingPhoto, store: PrivatePhotoStore, modifier: Modifier = Modifier) {
    var bitmap by remember(pending.photo.photoId) { mutableStateOf<Bitmap?>(null) }
    LaunchedEffect(pending.photo.photoId) {
        bitmap = withContext(Dispatchers.IO) { store.decodeThumbnail(pending.file) }
    }
    DisposableEffect(bitmap) { onDispose { bitmap?.recycle() } }
    Box(modifier.background(Color.Black), contentAlignment = Alignment.Center) {
        bitmap?.let { Image(it.asImageBitmap(), contentDescription = "Captured poultry photograph", contentScale = ContentScale.Fit, modifier = Modifier.fillMaxSize()) }
            ?: Text("Loading captured photo…", color = Color.White)
    }
}

@Composable
private fun PhotoThumbnail(photo: CasePhoto, store: PrivatePhotoStore) {
    val context = LocalContext.current
    var bitmap by remember(photo.photoId) { mutableStateOf<Bitmap?>(null) }
    LaunchedEffect(photo.photoId) {
        bitmap = withContext(Dispatchers.IO) { store.decodeThumbnail(File(context.filesDir, photo.localFileReference), 240) }
    }
    DisposableEffect(bitmap) { onDispose { bitmap?.recycle() } }
    bitmap?.let { Image(it.asImageBitmap(), "Saved case photo", modifier = Modifier.size(96.dp), contentScale = ContentScale.Crop) }
        ?: Box(Modifier.size(96.dp).background(MaterialTheme.colorScheme.surfaceVariant), contentAlignment = Alignment.Center) { Text("Photo") }
}

private fun LightingState.label(): String = when (this) {
    LightingState.TOO_DARK -> "Too dark"
    LightingState.ACCEPTABLE -> "Looks okay"
    LightingState.TOO_BRIGHT -> "Too bright"
}

private fun latestCaseConsent(records: List<PhotoConsentRecord>, purpose: ConsentPurpose): Boolean =
    records.asSequence()
        .filter { it.subjectType == "CASE" && it.purpose == purpose }
        .maxByOrNull { it.recordedAtMillis }
        ?.granted
        ?: false

private fun org.vetsense.camera.storage.PhotoSyncState.displayText(): String = when (this) {
    org.vetsense.camera.storage.PhotoSyncState.LOCAL_ONLY -> "On this phone · Not uploaded"
    org.vetsense.camera.storage.PhotoSyncState.PENDING -> "Waiting to sync"
    org.vetsense.camera.storage.PhotoSyncState.SYNCING -> "Sync in progress"
    org.vetsense.camera.storage.PhotoSyncState.SYNCED -> "Server acknowledged"
    org.vetsense.camera.storage.PhotoSyncState.FAILED -> "Sync failed · Saved here"
    org.vetsense.camera.storage.PhotoSyncState.CONFLICT -> "Sync conflict · Saved here"
}
