package com.bolkisan.farmer

import com.bolkisan.farmer.data.local.OfflineKnowledgeDao
import com.bolkisan.farmer.data.local.entities.OfflineKnowledgeEntity
import com.bolkisan.farmer.data.local.entities.PendingSyncTicketEntity
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flowOf

class FakeOfflineKnowledgeDao : OfflineKnowledgeDao {
    val knowledgeList = mutableListOf<OfflineKnowledgeEntity>()
    val pendingTickets = mutableListOf<PendingSyncTicketEntity>()

    override suspend fun getKnowledgeCount(): Int = knowledgeList.size
    override fun getAllKnowledge(): Flow<List<OfflineKnowledgeEntity>> = flowOf(knowledgeList)
    override fun getAllKnowledgeByLang(lang: String): Flow<List<OfflineKnowledgeEntity>> =
        flowOf(knowledgeList.filter { it.language == lang })

    override fun getKnowledgeByCropAndLang(crop: String, lang: String): Flow<List<OfflineKnowledgeEntity>> =
        flowOf(knowledgeList.filter { it.crop.equals(crop, ignoreCase = true) && it.language == lang })

    override suspend fun getKnowledgeByCropSync(crop: String, lang: String): List<OfflineKnowledgeEntity> =
        knowledgeList.filter {
            (it.crop.contains(crop, ignoreCase = true) || crop.contains(it.crop, ignoreCase = true)) &&
                    (it.language == lang || lang.isEmpty())
        }

    override fun getKnowledgeByCategory(category: String, lang: String): Flow<List<OfflineKnowledgeEntity>> =
        flowOf(knowledgeList.filter { it.category == category && it.language == lang })

    override suspend fun searchLocalKnowledge(query: String, lang: String): List<OfflineKnowledgeEntity> =
        knowledgeList.filter {
            (it.content.contains(query, ignoreCase = true) ||
                    it.title.contains(query, ignoreCase = true) ||
                    it.crop.contains(query, ignoreCase = true)) &&
                    (it.language == lang || lang.isEmpty())
        }

    override suspend fun getGeneralFarmingCards(lang: String): List<OfflineKnowledgeEntity> =
        knowledgeList.filter { (it.crop == "Organic" || it.category == "cultivation") && (it.language == lang || lang.isEmpty()) }

    override suspend fun insertKnowledge(items: List<OfflineKnowledgeEntity>) {
        knowledgeList.addAll(items)
    }

    override suspend fun enqueuePendingSyncTicket(ticket: PendingSyncTicketEntity) {
        pendingTickets.removeAll { it.localId == ticket.localId }
        pendingTickets.add(ticket)
    }

    override suspend fun getUnsyncedTickets(): List<PendingSyncTicketEntity> =
        pendingTickets.filter { !it.isSynced }

    override fun getUnsyncedCount(): Flow<Int> = flowOf(pendingTickets.count { !it.isSynced })
    override suspend fun getUnsyncedCountSync(): Int = pendingTickets.count { !it.isSynced }
    override fun getAllPendingTickets(): Flow<List<PendingSyncTicketEntity>> = flowOf(pendingTickets)
    override suspend fun getAllPendingTicketsSync(): List<PendingSyncTicketEntity> = pendingTickets.toList()

    override suspend fun getPendingTicketById(localId: String): PendingSyncTicketEntity? =
        pendingTickets.firstOrNull { it.localId == localId }

    override suspend fun markTicketSyncedWithDetails(localId: String, status: String, ticketNum: String?) {
        val idx = pendingTickets.indexOfFirst { it.localId == localId }
        if (idx != -1) {
            pendingTickets[idx] = pendingTickets[idx].copy(
                isSynced = true,
                syncStatus = status,
                backendTicketNumber = ticketNum
            )
        }
    }

    override suspend fun updateSyncStatus(localId: String, status: String) {
        val idx = pendingTickets.indexOfFirst { it.localId == localId }
        if (idx != -1) {
            pendingTickets[idx] = pendingTickets[idx].copy(syncStatus = status)
        }
    }

    override suspend fun markTicketSynced(localId: String) {
        val idx = pendingTickets.indexOfFirst { it.localId == localId }
        if (idx != -1) {
            pendingTickets[idx] = pendingTickets[idx].copy(isSynced = true, syncStatus = "SENT_TO_OFFICER")
        }
    }
}
