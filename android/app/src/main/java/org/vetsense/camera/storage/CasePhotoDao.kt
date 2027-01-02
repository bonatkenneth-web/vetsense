package org.vetsense.camera.storage

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import androidx.room.Transaction
import kotlinx.coroutines.flow.Flow

@Dao
interface CasePhotoDao {
    @Query("SELECT * FROM case_photos WHERE caseId = :caseId ORDER BY capturedAtMillis ASC")
    fun observeForCase(caseId: String): Flow<List<CasePhoto>>

    @Query("SELECT localFileReference FROM case_photos")
    suspend fun allLocalFileReferences(): List<String>

    @Insert(onConflict = OnConflictStrategy.ABORT)
    suspend fun insert(photo: CasePhoto)

    @Insert(onConflict = OnConflictStrategy.ABORT)
    suspend fun insertConsent(record: PhotoConsentRecord)

    @Insert(onConflict = OnConflictStrategy.IGNORE)
    suspend fun insertServerReviewEvent(event: PhotoReviewEvent): Long

    @Query("SELECT * FROM photo_consent_records WHERE subjectId = :subjectId ORDER BY recordedAtMillis ASC")
    fun observeConsentHistory(subjectId: String): Flow<List<PhotoConsentRecord>>

    @Query("SELECT * FROM photo_review_history WHERE photoId = :photoId ORDER BY occurredAtMillis ASC")
    fun observeReviewHistory(photoId: String): Flow<List<PhotoReviewEvent>>

    @Transaction
    suspend fun insertPhotoWithConsent(photo: CasePhoto, consentRecords: List<PhotoConsentRecord>) {
        insert(photo)
        insertConsentRecords(consentRecords)
    }

    @Transaction
    suspend fun insertConsentRecords(consentRecords: List<PhotoConsentRecord>) {
        consentRecords.forEach { insertConsent(it) }
    }

    @Query("DELETE FROM case_photos WHERE photoId = :photoId AND caseId = :caseId")
    suspend fun delete(photoId: String, caseId: String): Int
}
