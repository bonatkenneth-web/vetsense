package org.vetsense.camera

import android.os.Bundle
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.material3.MaterialTheme
import java.util.UUID

class MainActivity : ComponentActivity() {
    private lateinit var draftCaseId: String

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        draftCaseId = savedInstanceState?.getString(STATE_CASE_ID)
            ?: getSharedPreferences(PREFERENCES, MODE_PRIVATE).getString(STATE_CASE_ID, null)
            ?: UUID.randomUUID().toString().also {
                getSharedPreferences(PREFERENCES, MODE_PRIVATE).edit().putString(STATE_CASE_ID, it).apply()
            }
        setContent {
            MaterialTheme {
                CameraScreen(draftCaseId) { count ->
                    Toast.makeText(this, "$count photo${if (count == 1) "" else "s"} saved with this case on this phone.", Toast.LENGTH_LONG).show()
                }
            }
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        outState.putString(STATE_CASE_ID, draftCaseId)
        super.onSaveInstanceState(outState)
    }

    private companion object {
        const val PREFERENCES = "camera-prototype"
        const val STATE_CASE_ID = "camera_case_id"
    }
}
