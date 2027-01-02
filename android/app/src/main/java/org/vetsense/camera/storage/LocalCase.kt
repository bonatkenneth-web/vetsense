package org.vetsense.camera.storage

import androidx.room.Dao
import androidx.room.Entity
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.PrimaryKey
import androidx.room.Query
import kotlinx.coroutines.flow.Flow

/** Small offline case shell. The server case is created only after a future sync acknowledgement. */
@Entity(tableName = "local_cases")
data class LocalCase(
    @PrimaryKey val caseId: String,
    val animalSpecies: String = "poultry",
    val animalTypeOrBreed: String? = null,
    val animalAgeMonths: Int? = null,
    val farmerReportedSymptoms: String = "",
    val createdAtMillis: Long,
    val updatedAtMillis: Long,
)

@Dao
interface LocalCaseDao {
    @Query("SELECT * FROM local_cases ORDER BY updatedAtMillis DESC, createdAtMillis DESC")
    fun observeAll(): Flow<List<LocalCase>>

    @Insert(onConflict = OnConflictStrategy.IGNORE)
    suspend fun insertIfMissing(localCase: LocalCase)

    @Query("SELECT * FROM local_cases WHERE caseId = :caseId LIMIT 1")
    fun observe(caseId: String): Flow<LocalCase?>

    @Query("UPDATE local_cases SET farmerReportedSymptoms = :symptoms, updatedAtMillis = :updatedAt WHERE caseId = :caseId")
    suspend fun updateSymptoms(caseId: String, symptoms: String, updatedAt: Long)
}
