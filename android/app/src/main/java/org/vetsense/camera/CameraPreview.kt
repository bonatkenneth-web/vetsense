package org.vetsense.camera

import android.view.MotionEvent
import androidx.camera.core.Camera
import androidx.camera.core.CameraSelector
import androidx.camera.core.FocusMeteringAction
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageCapture
import androidx.camera.core.Preview
import androidx.camera.core.UseCase
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.lifecycle.LifecycleOwner
import org.vetsense.camera.quality.FrameAssessment
import org.vetsense.camera.quality.ImageQualityAssessor
import java.util.concurrent.Executor
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean

@Composable
internal fun CameraPreview(
    lifecycleOwner: LifecycleOwner,
    lensFacing: Int,
    retryToken: Int,
    executor: Executor,
    onCamera: (Camera, ImageCapture, Boolean) -> Unit,
    onUnavailable: () -> Unit,
    onAssessment: (FrameAssessment) -> Unit,
    onFocusTap: (Float, Float, Boolean) -> Unit,
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current
    var previewView by remember { mutableStateOf<PreviewView?>(null) }
    var boundCamera by remember { mutableStateOf<Camera?>(null) }
    var provider by remember { mutableStateOf<ProcessCameraProvider?>(null) }
    var boundUseCases by remember { mutableStateOf<List<UseCase>>(emptyList()) }
    val cancelled = remember(lifecycleOwner, lensFacing) { AtomicBoolean(false) }

    AndroidView(
        modifier = modifier,
        factory = { viewContext ->
            PreviewView(viewContext).apply {
                implementationMode = PreviewView.ImplementationMode.COMPATIBLE
                scaleType = PreviewView.ScaleType.FILL_CENTER
                previewView = this
                setOnTouchListener { view, event ->
                    if (event.action == MotionEvent.ACTION_UP) {
                        val preview = view as PreviewView
                        val point = preview.meteringPointFactory.createPoint(event.x, event.y)
                        val action = FocusMeteringAction.Builder(point, FocusMeteringAction.FLAG_AF or FocusMeteringAction.FLAG_AE)
                            .setAutoCancelDuration(3, TimeUnit.SECONDS)
                            .build()
                        val xFraction = event.x / view.width
                        val yFraction = event.y / view.height
                        boundCamera?.cameraControl?.startFocusAndMetering(action)?.let { focusFuture ->
                            focusFuture.addListener(
                                {
                                    val successful = runCatching {
                                        focusFuture.get().isFocusSuccessful
                                    }.getOrDefault(false)
                                    onFocusTap(xFraction, yFraction, successful)
                                },
                                ContextCompat.getMainExecutor(context),
                            )
                        }
                        true
                    } else true
                }
            }
        },
        update = { previewView = it },
    )

    LaunchedEffect(lifecycleOwner, lensFacing, previewView, retryToken) {
        val view = previewView ?: return@LaunchedEffect
        val future = ProcessCameraProvider.getInstance(context)
        future.addListener({
            try {
                if (cancelled.get()) return@addListener
                val cameraProvider = future.get()
                provider = cameraProvider
                val back = runCatching { cameraProvider.hasCamera(CameraSelector.DEFAULT_BACK_CAMERA) }.getOrDefault(false)
                val front = runCatching { cameraProvider.hasCamera(CameraSelector.DEFAULT_FRONT_CAMERA) }.getOrDefault(false)
                val selector = when {
                    lensFacing == CameraSelector.LENS_FACING_BACK && back -> CameraSelector.DEFAULT_BACK_CAMERA
                    lensFacing == CameraSelector.LENS_FACING_FRONT && front -> CameraSelector.DEFAULT_FRONT_CAMERA
                    back -> CameraSelector.DEFAULT_BACK_CAMERA
                    front -> CameraSelector.DEFAULT_FRONT_CAMERA
                    else -> null
                }
                if (selector == null) {
                    onUnavailable()
                    return@addListener
                }
                val preview = Preview.Builder().build().also { it.setSurfaceProvider(view.surfaceProvider) }
                val capture = ImageCapture.Builder()
                    .setCaptureMode(ImageCapture.CAPTURE_MODE_MAXIMIZE_QUALITY)
                    .setTargetRotation(view.display?.rotation ?: android.view.Surface.ROTATION_0)
                    .build()
                val analysis = ImageAnalysis.Builder()
                    .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
                    .setOutputImageFormat(ImageAnalysis.OUTPUT_IMAGE_FORMAT_YUV_420_888)
                    .build()
                var lastPublishedAt = 0L
                analysis.setAnalyzer(executor) { image ->
                    try {
                        val plane = image.planes.firstOrNull()
                        val now = System.currentTimeMillis()
                        if (plane != null && now - lastPublishedAt >= 600) {
                            lastPublishedAt = now
                            ImageQualityAssessor.assessLuma(
                                plane.buffer, image.width, image.height, plane.rowStride, plane.pixelStride,
                            )?.let { assessment ->
                                ContextCompat.getMainExecutor(context).execute { onAssessment(assessment) }
                            }
                        }
                    } finally {
                        image.close()
                    }
                }
                if (boundUseCases.isNotEmpty()) cameraProvider.unbind(*boundUseCases.toTypedArray())
                val activeCamera = cameraProvider.bindToLifecycle(lifecycleOwner, selector, preview, capture, analysis)
                boundCamera = activeCamera
                boundUseCases = listOf(preview, capture, analysis)
                onCamera(activeCamera, capture, back && front)
            } catch (_: Exception) {
                onUnavailable()
            }
        }, ContextCompat.getMainExecutor(context))
    }

    DisposableEffect(lifecycleOwner, lensFacing) {
        onDispose {
            cancelled.set(true)
            runCatching { if (boundUseCases.isNotEmpty()) provider?.unbind(*boundUseCases.toTypedArray()) }
            boundUseCases = emptyList()
            boundCamera = null
            provider = null
        }
    }
}
