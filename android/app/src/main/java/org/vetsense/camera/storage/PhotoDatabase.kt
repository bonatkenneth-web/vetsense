package org.vetsense.camera.storage

import androidx.room.Database
import androidx.room.RoomDatabase
import androidx.room.TypeConverter
import androidx.room.TypeConverters
import androidx.room.migration.Migration
import androidx.sqlite.db.SupportSQLiteDatabase

class PhotoConverters {
    @TypeConverter fun fromStatus(value: StoredQualityStatus): String = value.name
    @TypeConverter fun toStatus(value: String): StoredQualityStatus = StoredQualityStatus.valueOf(value)
    @TypeConverter fun fromSyncState(value: PhotoSyncState): String = value.name
    @TypeConverter fun toSyncState(value: String): PhotoSyncState = PhotoSyncState.valueOf(value)
    @TypeConverter fun fromReviewStatus(value: PhotoReviewStatus): String = value.name
    @TypeConverter fun toReviewStatus(value: String): PhotoReviewStatus = PhotoReviewStatus.valueOf(value)
    @TypeConverter fun fromEligibility(value: DatasetEligibility): String = value.name
    @TypeConverter fun toEligibility(value: String): DatasetEligibility = DatasetEligibility.valueOf(value)
    @TypeConverter fun fromConsentPurpose(value: ConsentPurpose): String = value.name
    @TypeConverter fun toConsentPurpose(value: String): ConsentPurpose = ConsentPurpose.valueOf(value)
    @TypeConverter fun fromLabelType(value: VeterinaryLabelType?): String? = value?.name
    @TypeConverter fun toLabelType(value: String?): VeterinaryLabelType? = value?.let { VeterinaryLabelType.valueOf(it) }
}

@Database(
    entities = [CasePhoto::class, PhotoConsentRecord::class, PhotoReviewEvent::class, LocalCase::class],
    version = 4,
    exportSchema = true,
)
@TypeConverters(PhotoConverters::class)
abstract class PhotoDatabase : RoomDatabase() {
    abstract fun casePhotoDao(): CasePhotoDao
    abstract fun localCaseDao(): LocalCaseDao

    companion object {
        /** Adds metadata and event tables without deleting or rebuilding existing photo rows. */
        val MIGRATION_1_2: Migration = object : Migration(1, 2) {
            override fun migrate(db: SupportSQLiteDatabase) {
                db.execSQL("ALTER TABLE case_photos ADD COLUMN sha256 TEXT NOT NULL DEFAULT ''")
                db.execSQL("ALTER TABLE case_photos ADD COLUMN animalSpecies TEXT NOT NULL DEFAULT 'poultry'")
                db.execSQL("ALTER TABLE case_photos ADD COLUMN animalTypeOrBreed TEXT")
                db.execSQL("ALTER TABLE case_photos ADD COLUMN animalAgeMonths INTEGER")
                db.execSQL("ALTER TABLE case_photos ADD COLUMN farmerReportedSymptoms TEXT")
                db.execSQL("ALTER TABLE case_photos ADD COLUMN sourceProvenance TEXT NOT NULL DEFAULT 'farmer-captured-on-device'")
                db.execSQL("ALTER TABLE case_photos ADD COLUMN syncState TEXT NOT NULL DEFAULT 'LOCAL_ONLY'")
                db.execSQL("ALTER TABLE case_photos ADD COLUMN reviewStatus TEXT NOT NULL DEFAULT 'NOT_SUBMITTED'")
                db.execSQL("ALTER TABLE case_photos ADD COLUMN datasetEligibility TEXT NOT NULL DEFAULT 'NOT_REVIEWED'")
                db.execSQL(
                    "CREATE TABLE IF NOT EXISTS photo_consent_records (" +
                        "recordId TEXT NOT NULL, subjectType TEXT NOT NULL, subjectId TEXT NOT NULL, " +
                        "purpose TEXT NOT NULL, granted INTEGER NOT NULL, policyVersion TEXT NOT NULL, " +
                        "recordedAtMillis INTEGER NOT NULL, withdrawnAtMillis INTEGER, PRIMARY KEY(recordId))"
                )
                db.execSQL("CREATE INDEX IF NOT EXISTS index_photo_consent_records_subjectId ON photo_consent_records(subjectId)")
                db.execSQL("CREATE INDEX IF NOT EXISTS index_photo_consent_records_subjectId_purpose_recordedAtMillis ON photo_consent_records(subjectId, purpose, recordedAtMillis)")
                db.execSQL(
                    "CREATE TABLE IF NOT EXISTS photo_review_history (" +
                        "eventId TEXT NOT NULL, photoId TEXT NOT NULL, status TEXT NOT NULL, " +
                        "reviewerReference TEXT, reviewerCredentialReference TEXT, reason TEXT, " +
                        "occurredAtMillis INTEGER NOT NULL, serverEventId TEXT NOT NULL, PRIMARY KEY(eventId), " +
                        "FOREIGN KEY(photoId) REFERENCES case_photos(photoId) ON UPDATE NO ACTION ON DELETE CASCADE)"
                )
                db.execSQL("CREATE INDEX IF NOT EXISTS index_photo_review_history_photoId ON photo_review_history(photoId)")
                db.execSQL("CREATE INDEX IF NOT EXISTS index_photo_review_history_photoId_occurredAtMillis ON photo_review_history(photoId, occurredAtMillis)")
                db.execSQL("CREATE UNIQUE INDEX IF NOT EXISTS index_photo_review_history_serverEventId ON photo_review_history(serverEventId)")
            }
        }

        /** Adds durable offline case rows; existing photo/case IDs remain unchanged. */
        val MIGRATION_2_3: Migration = object : Migration(2, 3) {
            override fun migrate(db: SupportSQLiteDatabase) {
                db.execSQL(
                    "CREATE TABLE IF NOT EXISTS local_cases (" +
                        "caseId TEXT NOT NULL, animalSpecies TEXT NOT NULL, animalTypeOrBreed TEXT, " +
                        "animalAgeMonths INTEGER, farmerReportedSymptoms TEXT NOT NULL, " +
                        "createdAtMillis INTEGER NOT NULL, updatedAtMillis INTEGER NOT NULL, PRIMARY KEY(caseId))"
                )
            }
        }

        /** Adds nullable veterinarian-authored label fields to downloaded review history. */
        val MIGRATION_3_4: Migration = object : Migration(3, 4) {
            override fun migrate(db: SupportSQLiteDatabase) {
                db.execSQL("ALTER TABLE photo_review_history ADD COLUMN verifiedLabelType TEXT")
                db.execSQL("ALTER TABLE photo_review_history ADD COLUMN verifiedLabelCode TEXT")
            }
        }
    }
}
