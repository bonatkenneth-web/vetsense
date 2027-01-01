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
            first.casePhotoDao().insert(CasePhoto("photo-1", caseId, "case-photos/$caseId/photo-1.jpg", now, 800, 600, 1234L, StoredQualityStatus.UNCERTAIN, "a".repeat(64)))
        } finally {
            first.close()
        }
        val reopened = Room.databaseBuilder(context, PhotoDatabase::class.java, dbName)
            .addMigrations(PhotoDatabase.MIGRATION_1_2, PhotoDatabase.MIGRATION_2_3, PhotoDatabase.MIGRATION_3_4)
            .build()
        try {
            assertEquals("Feathers look rough", reopened.localCaseDao().observe(caseId).first()?.farmerReportedSymptoms)
            assertEquals(listOf("photo-1"), reopened.casePhotoDao().observeForCase(caseId).first().map { it.photoId })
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
}
