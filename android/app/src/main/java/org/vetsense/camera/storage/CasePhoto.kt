package org.vetsense.camera.storage

import org.vetsense.camera.quality.FrameAssessment
import org.vetsense.camera.quality.LightingState
import androidx.room.Entity
import androidx.room.Index
import androidx.room.PrimaryKey
import androidx.room.ColumnInfo

enum class StoredQualityStatus { ACCEPTABLE, RETAKE_RECOMMENDED, UNCERTAIN }

/** Local delivery state. SYNCED is set only after a future server acknowledgement. */
enum class PhotoSyncState { LOCAL_ONLY, PENDING, SYNCING, SYNCED, FAILED, CONFLICT }

/** Review values are server-authored. A farmer client must never advance these states. */
enum class PhotoReviewStatus {
    NOT_SUBMITTED,
    RECEIVED,
    AWAITING_VETERINARY_REVIEW,
    UNDER_REVIEW,
    VETERINARIAN_VERIFIED,
    APPROVED_FOR_TRAINING,
    EXCLUDED_FROM_TRAINING,
}

enum class DatasetEligibility { NOT_REVIEWED, ELIGIBLE, EXCLUDED }

@Entity(
    tableName = "case_photos",
    indices = [Index("caseId"), Index(value = ["caseId", "capturedAtMillis"])],
)
data class CasePhoto(
    @PrimaryKey val photoId: String,
    val caseId: String,
    /** Relative path under the app-private files/case-photos directory. */
    val localFileReference: String,
    val capturedAtMillis: Long,
    val width: Int,
    val height: Int,
    val fileSizeBytes: Long,
    val qualityStatus: StoredQualityStatus,
    @ColumnInfo(defaultValue = "''") val sha256: String = "",
    @ColumnInfo(defaultValue = "'poultry'") val animalSpecies: String = "poultry",
    val animalTypeOrBreed: String? = null,
    val animalAgeMonths: Int? = null,
    val farmerReportedSymptoms: String? = null,
    @ColumnInfo(defaultValue = "'farmer-captured-on-device'") val sourceProvenance: String = "farmer-captured-on-device",
    @ColumnInfo(defaultValue = "'LOCAL_ONLY'") val syncState: PhotoSyncState = PhotoSyncState.LOCAL_ONLY,
    @ColumnInfo(defaultValue = "'NOT_SUBMITTED'") val reviewStatus: PhotoReviewStatus = PhotoReviewStatus.NOT_SUBMITTED,
    @ColumnInfo(defaultValue = "'NOT_REVIEWED'") val datasetEligibility: DatasetEligibility = DatasetEligibility.NOT_REVIEWED,
)

fun qualityStatus(assessment: FrameAssessment?): StoredQualityStatus {
    if (assessment == null) return StoredQualityStatus.UNCERTAIN
    if (assessment.lighting != LightingState.ACCEPTABLE) return StoredQualityStatus.RETAKE_RECOMMENDED
    if (assessment.blurLikely == null) return StoredQualityStatus.UNCERTAIN
    return if (assessment.blurLikely) {
        StoredQualityStatus.RETAKE_RECOMMENDED
    } else {
        StoredQualityStatus.ACCEPTABLE
    }
}
