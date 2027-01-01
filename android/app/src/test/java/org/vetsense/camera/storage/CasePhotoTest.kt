package org.vetsense.camera.storage

import org.junit.Assert.assertEquals
import org.junit.Test
import org.vetsense.camera.quality.FrameAssessment
import org.vetsense.camera.quality.LightingState

class CasePhotoTest {
    @Test fun mapsImageQualityToStoredPhotoStatus() {
        assertEquals(StoredQualityStatus.ACCEPTABLE, qualityStatus(FrameAssessment(LightingState.ACCEPTABLE, 120.0, false)))
        assertEquals(StoredQualityStatus.RETAKE_RECOMMENDED, qualityStatus(FrameAssessment(LightingState.TOO_DARK, 20.0, null)))
        assertEquals(StoredQualityStatus.RETAKE_RECOMMENDED, qualityStatus(FrameAssessment(LightingState.ACCEPTABLE, 120.0, true)))
        assertEquals(StoredQualityStatus.UNCERTAIN, qualityStatus(null))
    }

    @Test fun photoMetadataRetainsCaseAssociationAndIdentity() {
        val photo = CasePhoto("photo-id", "case-id", "case-photos/case-id/photo-id.jpg", 1234L, 1600, 1200, 34567L, StoredQualityStatus.ACCEPTABLE)
        assertEquals("case-id", photo.caseId)
        assertEquals("photo-id", photo.photoId)
        assertEquals(1600, photo.width)
        assertEquals(1200, photo.height)
        assertEquals(34567L, photo.fileSizeBytes)
        assertEquals(PhotoSyncState.LOCAL_ONLY, photo.syncState)
        assertEquals(PhotoReviewStatus.NOT_SUBMITTED, photo.reviewStatus)
        assertEquals(DatasetEligibility.NOT_REVIEWED, photo.datasetEligibility)
    }

    @Test fun newPhotoIsLocalAndNotAutomaticallyEligibleForTraining() {
        val photo = CasePhoto("p", "c", "case-photos/c/p.jpg", 5L, 640, 480, 123L, StoredQualityStatus.ACCEPTABLE)
        assertEquals(PhotoSyncState.LOCAL_ONLY, photo.syncState)
        assertEquals("poultry", photo.animalSpecies)
        assertEquals("farmer-captured-on-device", photo.sourceProvenance)
        assertEquals(DatasetEligibility.NOT_REVIEWED, photo.datasetEligibility)
    }
}
