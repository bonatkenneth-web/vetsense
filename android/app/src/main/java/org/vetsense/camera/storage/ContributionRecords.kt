package org.vetsense.camera.storage

import androidx.room.Entity
import androidx.room.ForeignKey
import androidx.room.Index
import androidx.room.PrimaryKey

/** Purposes are recorded independently; case submission does not imply training permission. */
enum class ConsentPurpose { CASE_PROCESSING, PHOTO_UPLOAD, FUTURE_AI_TRAINING }

/** Optional veterinarian-authored label category. Never populated from farmer suspicion. */
enum class VeterinaryLabelType {
    HEALTHY_ANIMAL,
    VETERINARIAN_CONFIRMED,
    CORRECTED_LABEL,
    UNKNOWN_OR_INCONCLUSIVE,
    REJECTED,
}

@Entity(
    tableName = "photo_consent_records",
    indices = [Index("subjectId"), Index(value = ["subjectId", "purpose", "recordedAtMillis"])],
)
data class PhotoConsentRecord(
    @PrimaryKey val recordId: String,
    /** CASE or PHOTO. Case consent can exist before any photo is captured. */
    val subjectType: String,
    val subjectId: String,
    val purpose: ConsentPurpose,
    val granted: Boolean,
    val policyVersion: String,
    val recordedAtMillis: Long,
    val withdrawnAtMillis: Long? = null,
)

/** Read-only server review event snapshot; farmer UI must not author veterinary decisions. */
@Entity(
    tableName = "photo_review_history",
    foreignKeys = [
        ForeignKey(
            entity = CasePhoto::class,
            parentColumns = ["photoId"],
            childColumns = ["photoId"],
            onDelete = ForeignKey.CASCADE,
        ),
    ],
    indices = [
        Index("photoId"),
        Index(value = ["photoId", "occurredAtMillis"]),
        Index(value = ["serverEventId"], unique = true),
    ],
)
data class PhotoReviewEvent(
    @PrimaryKey val eventId: String,
    val photoId: String,
    val status: PhotoReviewStatus,
    val reviewerReference: String?,
    val reviewerCredentialReference: String?,
    val reason: String?,
    val verifiedLabelType: VeterinaryLabelType?,
    val verifiedLabelCode: String?,
    val occurredAtMillis: Long,
    /** Stable server event ID makes downloaded history idempotent. */
    val serverEventId: String,
)
