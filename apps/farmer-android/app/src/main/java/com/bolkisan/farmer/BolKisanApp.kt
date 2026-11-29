package com.bolkisan.farmer

import android.app.Application
import android.os.StrictMode
import com.bolkisan.farmer.data.repository.BolKisanRepository
import com.bolkisan.farmer.data.worker.MandiSyncWorker
import com.bolkisan.farmer.data.worker.SyncWorker
import com.bolkisan.farmer.domain.OfflineModelManager
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch

class BolKisanApp : Application() {

    lateinit var repository: BolKisanRepository
        private set

    override fun onCreate() {
        super.onCreate()

        // Enable StrictMode detection in debug builds to identify accidental main-thread disk/network operations
        if (BuildConfig.DEBUG) {
            StrictMode.setThreadPolicy(
                StrictMode.ThreadPolicy.Builder()
                    .detectDiskReads()
                    .detectDiskWrites()
                    .detectNetwork()
                    .penaltyLog()
                    .build()
            )
            StrictMode.setVmPolicy(
                StrictMode.VmPolicy.Builder()
                    .detectLeakedSqlLiteObjects()
                    .detectLeakedClosableObjects()
                    .penaltyLog()
                    .build()
            )
        }

        // Lightweight repository initialization (starts with empty history, no blocking disk I/O)
        repository = BolKisanRepository(this)

        // All expensive startup operations (history loading, DB seeding, worker scheduling) run on background IO
        val startupExceptionHandler = kotlinx.coroutines.CoroutineExceptionHandler { _, throwable ->
            android.util.Log.e("BolKisanApp", "Non-fatal background startup error: ${throwable.message}", throwable)
        }
        CoroutineScope(Dispatchers.IO + kotlinx.coroutines.SupervisorJob() + startupExceptionHandler).launch {
            android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_BACKGROUND)

            // 1. Asynchronously load recent conversation history
            try {
                repository.loadHistoryAsync(limit = 50)
            } catch (e: Exception) {
                android.util.Log.e("BolKisanApp", "Failed to load history: ${e.message}", e)
            }

            // 2. Seed initial offline ICAR & CIBRC knowledge on IO thread if database is empty
            try {
                repository.seedOfflineKnowledgeIfEmpty()
            } catch (e: Exception) {
                android.util.Log.e("BolKisanApp", "Failed to seed offline knowledge: ${e.message}", e)
            }

            // 3. Evaluate device hardware capabilities and offline subsystem readiness in background
            try {
                OfflineModelManager.refreshCapabilitiesAsync(this@BolKisanApp)
                com.bolkisan.farmer.domain.vision.OfflineVisionModelManager.refreshStatusAsync(this@BolKisanApp)
            } catch (e: Exception) {
                android.util.Log.e("BolKisanApp", "Failed to refresh offline capabilities: ${e.message}", e)
            }

            // 4. Enqueue background sync workers off the main thread
            try {
                SyncWorker.enqueue(this@BolKisanApp)
                MandiSyncWorker.enqueuePeriodic(this@BolKisanApp)
            } catch (e: Exception) {
                android.util.Log.w("BolKisanApp", "Failed to enqueue background workers: ${e.message}")
            }
        }
    }
}
