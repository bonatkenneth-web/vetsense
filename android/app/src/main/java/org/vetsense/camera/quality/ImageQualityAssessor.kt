package org.vetsense.camera.quality

import java.nio.ByteBuffer

enum class LightingState { TOO_DARK, ACCEPTABLE, TOO_BRIGHT }

data class FrameAssessment(
    val lighting: LightingState,
    val meanLuma: Double,
    val blurLikely: Boolean?,
) {
    val farmerMessage: String
        get() = when {
            lighting == LightingState.TOO_DARK -> "Too dark. Move to a brighter area."
            lighting == LightingState.TOO_BRIGHT -> "Too bright. Avoid direct sunlight on the camera."
            blurLikely == true -> "The view may be blurry. Hold your phone steady and tap the area to focus."
            else -> "Lighting looks okay. Keep the affected area in the frame."
        }
}

/** Lightweight preview-frame checks only; this is not disease analysis. */
object ImageQualityAssessor {
    fun assessLuma(
        buffer: ByteBuffer,
        width: Int,
        height: Int,
        rowStride: Int,
        pixelStride: Int,
    ): FrameAssessment? {
        if (width < 3 || height < 3 || rowStride <= 0 || pixelStride <= 0) return null
        val data = buffer.duplicate()
        val base = data.position()
        val available = data.limit() - base
        val stepX = maxOf(1, width / 96)
        val stepY = maxOf(1, height / 96)
        var sum = 0.0
        var count = 0
        var laplacianSum = 0.0
        var laplacianSquaredSum = 0.0
        var laplacianCount = 0

        fun yAt(x: Int, y: Int): Int {
            val index = y * rowStride + x * pixelStride
            return if (index in 0 until available) data.get(base + index).toInt() and 0xff else 0
        }

        for (y in 0 until height step stepY) {
            for (x in 0 until width step stepX) {
                sum += yAt(x, y)
                count++
                if (x > 0 && x < width - 1 && y > 0 && y < height - 1) {
                    val laplacian = 4 * yAt(x, y) - yAt(x - 1, y) - yAt(x + 1, y) - yAt(x, y - 1) - yAt(x, y + 1)
                    laplacianSum += laplacian
                    laplacianSquaredSum += laplacian.toDouble() * laplacian
                    laplacianCount++
                }
            }
        }
        if (count == 0) return null
        val mean = sum / count
        val variance = if (laplacianCount == 0) 0.0 else {
            laplacianSquaredSum / laplacianCount - (laplacianSum / laplacianCount).let { it * it }
        }
        val lighting = when {
            mean < 55 -> LightingState.TOO_DARK
            mean > 215 -> LightingState.TOO_BRIGHT
            else -> LightingState.ACCEPTABLE
        }
        // A conservative prototype hint. Threshold needs real-phone calibration.
        val blurLikely = if (lighting == LightingState.ACCEPTABLE) variance < 12.0 else null
        return FrameAssessment(lighting, mean, blurLikely)
    }
}
