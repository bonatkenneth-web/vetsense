package org.vetsense.camera

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.weight
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.room.Room
import kotlinx.coroutines.launch
import org.vetsense.camera.storage.LocalCase
import org.vetsense.camera.storage.PhotoDatabase
import java.text.DateFormat
import java.util.Date
import java.util.UUID

class MainActivity : ComponentActivity() {
    private val database by lazy {
        Room.databaseBuilder(applicationContext, PhotoDatabase::class.java, "vetsense-camera.db")
            .addMigrations(PhotoDatabase.MIGRATION_1_2, PhotoDatabase.MIGRATION_2_3, PhotoDatabase.MIGRATION_3_4)
            .build()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme {
                var selectedCaseId by rememberSaveable { mutableStateOf<String?>(null) }
                val caseId = selectedCaseId
                if (caseId == null) {
                    SavedCasesScreen(
                        database = database,
                        onOpen = { selectedCaseId = it },
                    )
                } else {
                    CameraScreen(caseId) { selectedCaseId = null }
                }
            }
        }
    }

    override fun onDestroy() {
        if (isFinishing) database.close()
        super.onDestroy()
    }
}

@Composable
private fun SavedCasesScreen(database: PhotoDatabase, onOpen: (String) -> Unit) {
    val cases by database.localCaseDao().observeAll().collectAsState(initial = emptyList())
    val scope = rememberCoroutineScope()
    Column(
        modifier = Modifier.fillMaxSize().padding(20.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("VetSense poultry cases", style = MaterialTheme.typography.headlineSmall)
        Text("Cases and photographs are saved privately on this phone. Sync has not been set up.")
        Button(
            modifier = Modifier.fillMaxWidth(),
            onClick = {
                val now = System.currentTimeMillis()
                val case = LocalCase(UUID.randomUUID().toString(), createdAtMillis = now, updatedAtMillis = now)
                scope.launch {
                    database.localCaseDao().insertIfMissing(case)
                    onOpen(case.caseId)
                }
            },
        ) { Text("Create a new case") }
        if (cases.isEmpty()) {
            Text("No saved cases yet. Create a case to record observations and add photographs.")
        } else {
            Text("Saved cases (${cases.size})", style = MaterialTheme.typography.titleMedium)
            LazyColumn(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                items(cases, key = { it.caseId }) { case ->
                    Card(modifier = Modifier.fillMaxWidth().clickable { onOpen(case.caseId) }) {
                        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            Text("Poultry case", style = MaterialTheme.typography.titleSmall)
                            Text(case.farmerReportedSymptoms.ifBlank { "No observation added yet" })
                            Text("Updated ${DateFormat.getDateTimeInstance(DateFormat.MEDIUM, DateFormat.SHORT).format(Date(case.updatedAtMillis))}", style = MaterialTheme.typography.bodySmall)
                            Text("Saved on this phone · Not uploaded", style = MaterialTheme.typography.labelMedium)
                            OutlinedButton(onClick = { onOpen(case.caseId) }) { Text("Open case") }
                        }
                    }
                }
            }
        }
    }
}
