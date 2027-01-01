package org.vetsense.camera.quality

import java.nio.ByteBuffer
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class ImageQualityAssessorTest {
    @Test fun reportsDarkAndBrightFrames() {
        val dark = ImageQualityAssessor.assessLuma(ByteBuffer.wrap(ByteArray(64 * 64) { 20 }), 64, 64, 64, 1)
        val bright = ImageQualityAssessor.assessLuma(ByteBuffer.wrap(ByteArray(64 * 64) { 240.toByte() }), 64, 64, 64, 1)
        assertEquals(LightingState.TOO_DARK, dark?.lighting)
        assertEquals(LightingState.TOO_BRIGHT, bright?.lighting)
    }

    @Test fun reportsAcceptableLightingAndDoesNotClaimDiseaseEvidence() {
        val frame = ByteArray(80 * 80) { 120 }
        for (y in 10 until 70 step 2) for (x in 10 until 70 step 2) frame[y * 80 + x] = 220.toByte()
        val assessment = ImageQualityAssessor.assessLuma(ByteBuffer.wrap(frame), 80, 80, 80, 1)
        assertEquals(LightingState.ACCEPTABLE, assessment?.lighting)
        assertEquals(false, assessment?.blurLikely)
        assertEquals("Lighting looks okay. Keep the affected area in the frame.", assessment?.farmerMessage)
    }

    @Test fun rejectsInvalidPlaneSizes() {
        assertNull(ImageQualityAssessor.assessLuma(ByteBuffer.allocate(4), 2, 2, 2, 1))
    }

    @Test fun flagsFlatAcceptablyLitFrameAsPossibleBlur() {
        val frame = ImageQualityAssessor.assessLuma(ByteBuffer.wrap(ByteArray(72 * 72) { 120 }), 72, 72, 72, 1)
        assertEquals(true, frame?.blurLikely)
    }
}
