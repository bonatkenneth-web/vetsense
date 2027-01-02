package org.vetsense.camera.storage

import android.graphics.Bitmap
import androidx.room.Room
import androidx.exifinterface.media.ExifInterface
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assert.assertFalse
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File
import java.util.UUID

@RunWith(AndroidJUnit4::class)
class PhotoStorageInstrumentedTest {
    @Test fun offlineCaseAndPhotoMetadataSurviveDatabaseReopen() = runBlocking {
        val context = ApplicationProvider.getApplicationContext<android.content.Context>()
        val dbName = "photo-persistence-test-${UUID.randomUUID()}.db"
        val caseId = UUID.randomUUID().toString()
        val first = Room.databaseBuilder(context, PhotoDatabase::class.java, dbName)
            .addMigrations(PhotoDatabase.MIGRATION_1_2, PhotoDatabase.MIGRATION_2_3, PhotoDatabase.MIGRATION_3_4)
            .build()
        try {
            val now = System.currentTimeMillis()
            first.localCaseDao().insertIfMissing(LocalCase(caseId, farmerReportedSymptoms = "Feathers look rough", createdAtMillis = now, updatedAtMillis = now))
            val secondCaseId = UUID.randomUUID().toString()
            first.localCaseDao().insertIfMissing(LocalCase(secondCaseId, farmerReportedSymptoms = "", createdAtMillis = now + 1, updatedAtMillis = now + 1))
            first.casePhotoDao().insertPhotoWithConsent(
                CasePhoto("photo-1", caseId, "case-photos/$caseId/photo-1.jpg", now, 800, 600, 1234L, StoredQualityStatus.UNCERTAIN, "a".repeat(64)),
                listOf(
                    PhotoConsentRecord("case-processing", "CASE", caseId, ConsentPurpose.CASE_PROCESSING, true, "test-v1", now),
                    PhotoConsentRecord("case-upload", "CASE", caseId, ConsentPurpose.PHOTO_UPLOAD, false, "test-v1", now),
                    PhotoConsentRecord("case-training", "CASE", caseId, ConsentPurpose.FUTURE_AI_TRAINING, false, "test-v1", now),
                    PhotoConsentRecord("photo-upload", "PHOTO", "photo-1", ConsentPurpose.PHOTO_UPLOAD, false, "test-v1", now),
                    PhotoConsentRecord("photo-training", "PHOTO", "photo-1", ConsentPurpose.FUTURE_AI_TRAINING, false, "test-v1", now),
                ),
            )
        } finally {
            first.close()
        }
        val reopened = Room.databaseBuilder(context, PhotoDatabase::class.java, dbName)
            .addMigrations(PhotoDatabase.MIGRATION_1_2, PhotoDatabase.MIGRATION_2_3, PhotoDatabase.MIGRATION_3_4)
            .build()
        try {
            assertEquals("Feathers look rough", reopened.localCaseDao().observe(caseId).first()?.farmerReportedSymptoms)
            assertEquals(2, reopened.localCaseDao().observeAll().first().size)
            assertEquals(listOf("photo-1"), reopened.casePhotoDao().observeForCase(caseId).first().map { it.photoId })
            val consentHistory = reopened.casePhotoDao().observeConsentHistory(caseId).first()
            assertEquals(true, consentHistory.single { it.purpose == ConsentPurpose.CASE_PROCESSING }.granted)
            assertEquals(false, consentHistory.single { it.purpose == ConsentPurpose.PHOTO_UPLOAD }.granted)
            assertEquals(false, consentHistory.single { it.purpose == ConsentPurpose.FUTURE_AI_TRAINING }.granted)
            val photoConsentHistory = reopened.casePhotoDao().observeConsentHistory("photo-1").first()
            assertEquals(false, photoConsentHistory.single { it.purpose == ConsentPurpose.FUTURE_AI_TRAINING }.granted)
            reopened.casePhotoDao().insertConsentRecords(
                listOf(PhotoConsentRecord("training-withdrawal", "PHOTO", "photo-1", ConsentPurpose.FUTURE_AI_TRAINING, false, "test-v2", now + 100, now + 100)),
            )
            val preservedHistory = reopened.casePhotoDao().observeConsentHistory("photo-1").first()
            assertEquals(2, preservedHistory.size)
            assertEquals("test-v1", preservedHistory.first { it.recordId == "photo-training" }.policyVersion)
            assertEquals(now + 100, preservedHistory.first { it.recordId == "training-withdrawal" }.withdrawnAtMillis)
        } finally {
            reopened.close()
            context.deleteDatabase(dbName)
        }
    }

    @Test fun storesOriginalInPrivateFilesAndPersistsManyPhotosForOneCase() = runBlocking {
        val context = ApplicationProvider.getApplicationContext<android.content.Context>()
        val caseId = UUID.randomUUID().toString()
        val store = PrivatePhotoStore(context)
        val (firstId, firstFile) = store.newCaptureFile(caseId)
        val (secondId, secondFile) = store.newCaptureFile(caseId)
        val bitmap = Bitmap.createBitmap(64, 48, Bitmap.Config.ARGB_8888)
        try {
            firstFile.outputStream().use { bitmap.compress(Bitmap.CompressFormat.JPEG, 92, it) }
            secondFile.outputStream().use { bitmap.compress(Bitmap.CompressFormat.JPEG, 92, it) }
        } finally { bitmap.recycle() }
        ExifInterface(firstFile).apply {
            setAttribute(ExifInterface.TAG_GPS_LATITUDE, "01/1,02/1,03/1")
            setAttribute(ExifInterface.TAG_GPS_DEST_LONGITUDE, "04/1,05/1,06/1")
            setAttribute(ExifInterface.TAG_GPS_PROCESSING_METHOD, "farm-location")
            setAttribute(ExifInterface.TAG_MAKE, "test-device")
            saveAttributes()
        }
        assertTrue(firstFile.canonicalPath.startsWith(context.filesDir.canonicalPath))
        val firstMetadata = store.inspect(firstFile)
        assertEquals(64, firstMetadata.width)
        assertEquals(48, firstMetadata.height)
        assertEquals(64, firstMetadata.sha256.length)
        assertTrue(firstMetadata.sha256.matches(Regex("[0-9a-f]{64}")))
        val cleanedExif = ExifInterface(firstFile)
        assertEquals(null, cleanedExif.getAttribute(ExifInterface.TAG_GPS_LATITUDE))
        assertEquals(null, cleanedExif.getAttribute(ExifInterface.TAG_GPS_DEST_LONGITUDE))
        assertEquals(null, cleanedExif.getAttribute(ExifInterface.TAG_GPS_PROCESSING_METHOD))
        assertEquals(null, cleanedExif.getAttribute(ExifInterface.TAG_MAKE))

        val database = Room.inMemoryDatabaseBuilder(context, PhotoDatabase::class.java).build()
        try {
            val dao = database.casePhotoDao()
            val firstPhoto = CasePhoto(firstId, caseId, firstFile.relativeTo(context.filesDir).path, 1L, 64, 48, firstFile.length(), StoredQualityStatus.ACCEPTABLE, firstMetadata.sha256)
            dao.insert(CasePhoto(secondId, caseId, secondFile.relativeTo(context.filesDir).path, 2L, 64, 48, secondFile.length(), StoredQualityStatus.UNCERTAIN))
            dao.insertPhotoWithConsent(
                firstPhoto,
                listOf(
                    PhotoConsentRecord("consent-case", "CASE", caseId, ConsentPurpose.CASE_PROCESSING, true, "test-v1", 1L),
                    PhotoConsentRecord("consent-upload", "PHOTO", firstId, ConsentPurpose.PHOTO_UPLOAD, false, "test-v1", 1L),
                    PhotoConsentRecord("consent-training", "PHOTO", firstId, ConsentPurpose.FUTURE_AI_TRAINING, false, "test-v1", 1L),
                ),
            )
            assertEquals(listOf(firstId, secondId), dao.observeForCase(caseId).first().map { it.photoId })
            val consents = dao.observeConsentHistory(firstId).first()
            assertEquals(2, consents.size)
            assertFalse(consents.first { it.purpose == ConsentPurpose.FUTURE_AI_TRAINING }.granted)
            dao.insertConsentRecords(
                listOf(PhotoConsentRecord("training-withdrawal", "PHOTO", firstId, ConsentPurpose.FUTURE_AI_TRAINING, false, "test-v1", 2L, 2L)),
            )
            assertEquals(3, dao.observeConsentHistory(firstId).first().size)
        } finally {
            database.close()
            store.delete(firstFile)
            store.delete(secondFile)
        }
    }
    @Test fun cleanupRemovesOnlyOldUnreferencedCaptureFiles() {
        val context = ApplicationProvider.getApplicationContext<android.content.Context>()
        val caseId = UUID.randomUUID().toString()
        val store = PrivatePhotoStore(context)
        val (_, keepFile) = store.newCaptureFile(caseId)
        val (_, orphanFile) = store.newCaptureFile(caseId)
        keepFile.writeText("kept")
        orphanFile.writeText("orphan")
        keepFile.setLastModified(1L)
        orphanFile.setLastModified(1L)
        try {
            val keepReference = keepFile.relativeTo(context.filesDir).path
            val removed = store.cleanupOrphanedFiles(setOf(keepReference), System.currentTimeMillis())
            assertEquals(1, removed)
            assertTrue(keepFile.exists())
            assertFalse(orphanFile.exists())
        } finally {
            store.delete(keepFile)
            store.delete(orphanFile)
        }
    }

}
