package com.bolkisan.farmer.presentation.chats

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Chat
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.bolkisan.farmer.data.remote.models.DirectConversationDto
import com.bolkisan.farmer.data.repository.BolKisanRepository
import com.bolkisan.farmer.theme.*
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun OfficerChatsScreen(
    repository: BolKisanRepository,
    onOpenConversation: (DirectConversationDto) -> Unit,
    onUnreadTotalUpdated: (Int) -> Unit = {}
) {
    val scope = rememberCoroutineScope()
    var conversations by remember { mutableStateOf<List<DirectConversationDto>>(emptyList()) }
    var isLoading by remember { mutableStateOf(true) }
    var errorMsg by remember { mutableStateOf<String?>(null) }

    suspend fun loadConversations(silent: Boolean = false) {
        if (!silent) isLoading = true
        val res = repository.getDirectConversations()
        res.onSuccess { list ->
            conversations = list
            errorMsg = null
            onUnreadTotalUpdated(list.sumOf { it.unreadCount })
        }.onFailure {
            if (!silent) {
                errorMsg = "Could not load officer chats. Please check your connection."
            }
        }
        if (!silent) isLoading = false
    }

    LaunchedEffect(Unit) {
        loadConversations()
        while (true) {
            delay(5000)
            loadConversations(silent = true)
        }
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(MintCreamBg)
    ) {
        TopAppBar(
            title = {
                Column {
                    Text(
                        text = "Officer Chats",
                        fontWeight = FontWeight.Bold,
                        fontSize = 19.sp,
                        color = DarkEarthFg
                    )
                    Text(
                        text = "Direct guidance from Agricultural Officers",
                        fontSize = 12.sp,
                        color = MutedSlate
                    )
                }
            },
            actions = {
                IconButton(onClick = { scope.launch { loadConversations() } }) {
                    Icon(
                        imageVector = Icons.Default.Refresh,
                        contentDescription = "Refresh chats",
                        tint = ForestGreenPrimary
                    )
                }
            },
            colors = TopAppBarDefaults.topAppBarColors(containerColor = CardWhite)
        )
        HorizontalDivider(color = SproutBorder)

        if (errorMsg != null) {
            Surface(
                color = HazardRed.copy(alpha = 0.1f),
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(12.dp),
                shape = RoundedCornerShape(12.dp)
            ) {
                Row(
                    modifier = Modifier.padding(12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Text(
                        text = errorMsg ?: "",
                        color = HazardRed,
                        fontSize = 13.sp,
                        modifier = Modifier.weight(1f)
                    )
                    TextButton(onClick = { scope.launch { loadConversations() } }) {
                        Text("Retry", color = ForestGreenPrimary, fontWeight = FontWeight.Bold)
                    }
                }
            }
        }

        when {
            isLoading -> {
                Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    CircularProgressIndicator(color = ForestGreenPrimary)
                }
            }
            conversations.isEmpty() -> {
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .padding(32.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Column(horizontalAlignment = Alignment.CenterHorizontally) {
                        Box(
                            modifier = Modifier
                                .size(64.dp)
                                .clip(CircleShape)
                                .background(SproutBorder.copy(alpha = 0.6f)),
                            contentAlignment = Alignment.Center
                        ) {
                            Icon(
                                imageVector = Icons.Default.Chat,
                                contentDescription = null,
                                tint = ForestGreenPrimary,
                                modifier = Modifier.size(30.dp)
                            )
                        }
                        Spacer(modifier = Modifier.height(14.dp))
                        Text(
                            text = "No officer messages yet",
                            fontSize = 16.sp,
                            fontWeight = FontWeight.Bold,
                            color = DarkEarthFg
                        )
                        Spacer(modifier = Modifier.height(6.dp))
                        Text(
                            text = "When an Agricultural Extension Officer messages you about your farm or ticket, it will appear here.",
                            fontSize = 13.sp,
                            color = MutedSlate
                        )
                    }
                }
            }
            else -> {
                LazyColumn(
                    modifier = Modifier.fillMaxSize(),
                    contentPadding = PaddingValues(12.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    items(conversations, key = { it.id }) { conv ->
                        ConversationRowCard(
                            conversation = conv,
                            onClick = { onOpenConversation(conv) }
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun ConversationRowCard(
    conversation: DirectConversationDto,
    onClick: () -> Unit
) {
    val officerName = conversation.otherParty.name
    val designation = conversation.otherParty.designation ?: "Agricultural Officer"
    val preview = conversation.lastMessage?.messageText ?: "Tap to view conversation"
    val timeLabel = formatShortTime(conversation.lastMessageAt)

    Surface(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .border(1.dp, SproutBorder, RoundedCornerShape(16.dp))
            .clickable(onClick = onClick),
        color = CardWhite,
        shape = RoundedCornerShape(16.dp)
    ) {
        Row(
            modifier = Modifier.padding(14.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Box(
                modifier = Modifier
                    .size(48.dp)
                    .clip(CircleShape)
                    .background(ForestGreenPrimary),
                contentAlignment = Alignment.Center
            ) {
                Text(
                    text = officerName.take(1).uppercase(),
                    color = CardWhite,
                    fontWeight = FontWeight.Bold,
                    fontSize = 18.sp
                )
            }

            Spacer(modifier = Modifier.width(12.dp))

            Column(modifier = Modifier.weight(1f)) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = officerName,
                        fontWeight = FontWeight.Bold,
                        fontSize = 15.sp,
                        color = DarkEarthFg,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.weight(1f)
                    )
                    Spacer(modifier = Modifier.width(8.dp))
                    Text(
                        text = timeLabel,
                        fontSize = 11.sp,
                        color = if (conversation.unreadCount > 0) ForestGreenPrimary else MutedSlate,
                        fontWeight = if (conversation.unreadCount > 0) FontWeight.Bold else FontWeight.Normal
                    )
                }

                Spacer(modifier = Modifier.height(2.dp))

                Row(verticalAlignment = Alignment.CenterVertically) {
                    Surface(
                        color = MintCreamBg,
                        shape = RoundedCornerShape(6.dp),
                        modifier = Modifier.border(1.dp, SproutBorder, RoundedCornerShape(6.dp))
                    ) {
                        Text(
                            text = designation,
                            fontSize = 10.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = ForestGreenPrimary,
                            modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp),
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                    }
                    if (!conversation.relatedTicketNumber.isNullOrBlank()) {
                        Spacer(modifier = Modifier.width(6.dp))
                        Text(
                            text = conversation.relatedTicketNumber,
                            fontSize = 10.sp,
                            color = HarvestGoldAccent,
                            fontWeight = FontWeight.Bold
                        )
                    }
                }

                Spacer(modifier = Modifier.height(5.dp))

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = preview,
                        fontSize = 13.sp,
                        color = MutedSlate,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.weight(1f)
                    )
                    if (conversation.unreadCount > 0) {
                        Spacer(modifier = Modifier.width(8.dp))
                        Box(
                            modifier = Modifier
                                .defaultMinSize(minWidth = 22.dp, minHeight = 22.dp)
                                .clip(CircleShape)
                                .background(ForestGreenPrimary)
                                .padding(horizontal = 6.dp),
                            contentAlignment = Alignment.Center
                        ) {
                            Text(
                                text = conversation.unreadCount.toString(),
                                color = CardWhite,
                                fontSize = 11.sp,
                                fontWeight = FontWeight.Bold
                            )
                        }
                    }
                }
            }
        }
    }
}

internal fun formatShortTime(iso: String?): String {
    if (iso.isNullOrBlank()) return ""
    return try {
        val tIndex = iso.indexOf('T')
        if (tIndex >= 0 && iso.length >= tIndex + 6) {
            iso.substring(tIndex + 1, tIndex + 6)
        } else {
            iso.take(10)
        }
    } catch (_: Exception) {
        ""
    }
}
