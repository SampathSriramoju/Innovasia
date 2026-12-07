package com.bolkisan.farmer.data.local

import android.content.Context
import androidx.room.Database
import androidx.room.Room
import androidx.room.RoomDatabase
import androidx.room.migration.Migration
import androidx.sqlite.db.SupportSQLiteDatabase
import com.bolkisan.farmer.data.local.entities.MandiPriceEntity
import com.bolkisan.farmer.data.local.entities.OfflineKnowledgeEntity
import com.bolkisan.farmer.data.local.entities.PendingSyncTicketEntity
import com.bolkisan.farmer.data.local.entities.TicketMessageEntity

@Database(
    entities = [
        OfflineKnowledgeEntity::class,
        PendingSyncTicketEntity::class,
        MandiPriceEntity::class,
        TicketMessageEntity::class
    ],
    version = 9,
    exportSchema = false
)
abstract class AppDatabase : RoomDatabase() {
    abstract fun offlineKnowledgeDao(): OfflineKnowledgeDao
    abstract fun mandiPriceDao(): MandiPriceDao
    abstract fun ticketMessageDao(): TicketMessageDao

    companion object {
        @Volatile
        private var INSTANCE: AppDatabase? = null

        private fun addColumnIfNotExists(db: SupportSQLiteDatabase, table: String, column: String, definition: String) {
            db.query("PRAGMA table_info($table)").use { cursor ->
                val nameIdx = cursor.getColumnIndex("name")
                while (cursor.moveToNext()) {
                    if (nameIdx >= 0 && cursor.getString(nameIdx).equals(column, ignoreCase = true)) {
                        return
                    }
                }
            }
            db.execSQL("ALTER TABLE $table ADD COLUMN $column $definition")
        }

        val MIGRATION_4_5 = object : Migration(4, 5) {
            override fun migrate(db: SupportSQLiteDatabase) {
                addColumnIfNotExists(db, "pending_sync_tickets", "farmerId", "TEXT")
                addColumnIfNotExists(db, "pending_sync_tickets", "conversationContext", "TEXT")
                addColumnIfNotExists(db, "pending_sync_tickets", "language", "TEXT NOT NULL DEFAULT 'te'")
                addColumnIfNotExists(db, "pending_sync_tickets", "syncStatus", "TEXT NOT NULL DEFAULT 'PENDING_SYNC'")
                addColumnIfNotExists(db, "pending_sync_tickets", "backendTicketNumber", "TEXT")
            }
        }

        val MIGRATION_5_6 = object : Migration(5, 6) {
            override fun migrate(db: SupportSQLiteDatabase) {
                db.execSQL("CREATE INDEX IF NOT EXISTS index_offline_knowledge_crop_language ON offline_knowledge(crop, language)")
                db.execSQL("CREATE INDEX IF NOT EXISTS index_offline_knowledge_category_language ON offline_knowledge(category, language)")
                db.execSQL("CREATE INDEX IF NOT EXISTS index_offline_knowledge_language ON offline_knowledge(language)")
                db.execSQL("CREATE INDEX IF NOT EXISTS index_pending_sync_tickets_isSynced ON pending_sync_tickets(isSynced)")
                db.execSQL("CREATE INDEX IF NOT EXISTS index_pending_sync_tickets_timestamp ON pending_sync_tickets(timestamp)")
            }
        }

        val MIGRATION_6_7 = object : Migration(6, 7) {
            override fun migrate(db: SupportSQLiteDatabase) {
                addColumnIfNotExists(db, "mandi_prices", "latitude", "REAL")
                addColumnIfNotExists(db, "mandi_prices", "longitude", "REAL")
                addColumnIfNotExists(db, "mandi_prices", "distanceKm", "REAL")
            }
        }

        val MIGRATION_7_8 = object : Migration(7, 8) {
            override fun migrate(db: SupportSQLiteDatabase) {
                addColumnIfNotExists(db, "pending_sync_tickets", "latitude", "REAL")
                addColumnIfNotExists(db, "pending_sync_tickets", "longitude", "REAL")
                addColumnIfNotExists(db, "pending_sync_tickets", "accuracy", "REAL")
                addColumnIfNotExists(db, "pending_sync_tickets", "village", "TEXT")
                addColumnIfNotExists(db, "pending_sync_tickets", "district", "TEXT")
                addColumnIfNotExists(db, "pending_sync_tickets", "state", "TEXT")
            }
        }

        val MIGRATION_8_9 = object : Migration(8, 9) {
            override fun migrate(db: SupportSQLiteDatabase) {
                db.execSQL("DROP TABLE IF EXISTS sms_messages")
            }
        }

        fun getDatabase(context: Context): AppDatabase {
            return INSTANCE ?: synchronized(this) {
                val instance = Room.databaseBuilder(
                    context.applicationContext,
                    AppDatabase::class.java,
                    "bolkisan_farmer.db"
                )
                    .addMigrations(MIGRATION_4_5, MIGRATION_5_6, MIGRATION_6_7, MIGRATION_7_8, MIGRATION_8_9)
                    .fallbackToDestructiveMigration()
                    .addCallback(KnowledgePrepopulator.getDatabaseCallback { getDatabase(context) })
                    .build()
                INSTANCE = instance
                instance
            }
        }
    }
}
