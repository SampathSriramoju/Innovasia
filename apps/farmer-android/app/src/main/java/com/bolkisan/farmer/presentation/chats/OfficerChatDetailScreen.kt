package com.bolkisan.farmer.presentation.chats

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.Done
import androidx.compose.material.icons.filled.DoneAll
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.bolkisan.farmer.data.remote.models.DirectConversationDto
import com.bolkisan.farmer.data.remote.models.DirectMessageDto
import com.bolkisan.farmer.data.repository.BolKisanRepository
import com.bolkisan.farmer.theme.*
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun OfficerChatDetailScreen(
    conversationId: String,
    repository: BolKisanRepository,
    onBack: () -> Unit
) {
    val scope = rememberCoroutineScope()
    val listState = rememberLazyListState()

    var conversation by remember { mutableStateOf<DirectConversationDto?>(null) }
    var messages by remember { mutableStateOf<List<DirectMessageDto>>(emptyList()) }
    var failedMessages by remember { mutableStateOf<List<DirectMessageDto>>(emptyList()) }
    var draftText by remember { mutableStateOf("") }
    var isLoading by remember { mutableStateOf(true) }
    var isSending by remember { mutableStateOf(false) }
    var errorMsg by remember { mutableStateOf<String?>(null) }

    suspend fun loadHistory(silent: Boolean = false) {
        if (!silent) isLoading = true
        val convRes = repository.getDirectConversations()
        convRes.onSuccess { list ->
            conversation = list.find { it.id == conversationId }
        }
        val msgRes = repository.getDirectMessages(conversationId, limit = 80, offset = 0)
        msgRes.onSuccess { page ->
            messages = page.messages
            errorMsg = null
            repository.markDirectConversationRead(conversationId)
        }.onFailure {
            if (!silent) {
                errorMsg = "Unable to load messages. Check your connection."
            }
        }
        if (!silent) isLoading = false
    }

    LaunchedEffect(conversationId) {
        loadHistory()
        while (true) {
            delay(4000)
            loadHistory(silent = true)
        }
    }

    val allMessages = remember(messages, failedMessages) { messages + failedMessages }

    LaunchedEffect(allMessages.size) {
        if (allMessages.isNotEmpty()) {
            listState.animateScrollToItem(allMessages.size - 1)
        }
    }

    fun sendText(textToSend: String, retryId: String? = null) {
        val trimmed = textToSend.trim()
        if (trimmed.isEmpty() || isSending) return
        if (retryId != null) {
            failedMessages = failedMessages.filterNot { it.id == retryId }
        } else {
            draftText = ""
        }
        scope.launch {
            isSending = true
            errorMsg = null
            val res = repository.sendDirectMessage(conversationId, trimmed)
            res.onSuccess { sent ->
                messages = messages + sent
            }.onFailure {
                failedMessages = failedMessages + DirectMessageDto(
                    id = retryId ?: "failed-${System.currentTimeMillis()}",
                    conversationId = conversationId,
                    senderId = "self",
                    senderRole = "farmer",
                    messageText = trimmed,
                    createdAt = null,
                    isFailed = true
                )
                errorMsg = "Message failed to send. Tap Retry on the message."
            }
            isSending = false
        }
    }

    val officerName = conversation?.otherParty?.name ?: "Agricultural Officer"
    val officerDesignation = conversation?.otherParty?.designation ?: "Mandal Agricultural Officer (MAO)"

    Scaffold(
        containerColor = MintCreamBg,
        topBar = {
            TopAppBar(
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(
                            imageVector = Icons.AutoMirrored.Filled.ArrowBack,
                            contentDescription = "Back",
                            tint = DarkEarthFg
                        )
                    }
                },
                title = {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Box(
                            modifier = Modifier
                                .size(38.dp)
                                .clip(CircleShape)
                                .background(ForestGreenPrimary),
                            contentAlignment = Alignment.Center
                        ) {
                            Text(
                                text = officerName.take(1).uppercase(),
                                color = CardWhite,
                                fontWeight = FontWeight.Bold,
                                fontSize = 15.sp
                            )
                        }
                        Spacer(modifier = Modifier.width(10.dp))
                        Column {
                            Text(
                                text = officerName,
                                fontWeight = FontWeight.Bold,
                                fontSize = 15.sp,
                                color = DarkEarthFg,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis
                            )
                            Text(
                                text = officerDesignation,
                                fontSize = 11.sp,
                                color = ForestGreenPrimary,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis
                            )
                        }
                    }
                },
                actions = {
                    IconButton(onClick = { scope.launch { loadHistory() } }) {
                        Icon(
                            imageVector = Icons.Default.Refresh,
                            contentDescription = "Refresh",
                            tint = ForestGreenPrimary
                        )
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(containerColor = CardWhite)
            )
        },
        bottomBar = {
            Surface(
                color = CardWhite,
                tonalElevation = 4.dp,
                modifier = Modifier
                    .fillMaxWidth()
                    .imePadding()
                    .navigationBarsPadding()
                    .border(width = 1.dp, color = SproutBorder)
            ) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 12.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    OutlinedTextField(
                        value = draftText,
                        onValueChange = { draftText = it },
                        placeholder = { Text("Reply to $officerName...", fontSize = 14.sp) },
                        modifier = Modifier.weight(1f),
                        shape = RoundedCornerShape(24.dp),
                        maxLines = 4,
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = ForestGreenPrimary,
                            unfocusedBorderColor = SproutBorder,
                            focusedContainerColor = MintCreamBg,
                            unfocusedContainerColor = MintCreamBg
                        )
                    )
                    Spacer(modifier = Modifier.width(8.dp))
                    IconButton(
                        onClick = { sendText(draftText) },
                        enabled = !isSending && draftText.isNotBlank(),
                        modifier = Modifier
                            .size(48.dp)
                            .clip(CircleShape)
                            .background(
                                if (draftText.isNotBlank() && !isSending) ForestGreenPrimary
                                else MutedSlate.copy(alpha = 0.3f)
                            )
                    ) {
                        if (isSending) {
                            CircularProgressIndicator(
                                color = CardWhite,
                                modifier = Modifier.size(20.dp),
                                strokeWidth = 2.dp
                            )
                        } else {
                            Icon(
                                imageVector = Icons.AutoMirrored.Filled.Send,
                                contentDescription = "Send",
                                tint = CardWhite
                            )
                        }
                    }
                }
            }
        }
    ) { innerPadding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding)
        ) {
            if (errorMsg != null) {
                Surface(color = HazardRed.copy(alpha = 0.1f), modifier = Modifier.fillMaxWidth()) {
                    Text(
                        text = errorMsg ?: "",
                        color = HazardRed,
                        fontSize = 12.sp,
                        modifier = Modifier.padding(horizontal = 14.dp, vertical = 8.dp)
                    )
                }
            }

            when {
                isLoading -> {
                    Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                        CircularProgressIndicator(color = ForestGreenPrimary)
                    }
                }
                allMessages.isEmpty() -> {
                    Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                        Text(
                            text = "No messages in this conversation yet.",
                            color = MutedSlate,
                            fontSize = 14.sp
                        )
                    }
                }
                else -> {
                    LazyColumn(
                        state = listState,
                        modifier = Modifier.fillMaxSize(),
                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 14.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        items(allMessages, key = { it.id }) { msg ->
                            DirectMessageBubble(
                                message = msg,
                                onRetry = { sendText(msg.messageText, retryId = msg.id) }
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun DirectMessageBubble(
    message: DirectMessageDto,
    onRetry: () -> Unit
) {
    val isFarmer = message.senderRole == "farmer"
    val bubbleColor = when {
        message.isFailed -> HazardRed.copy(alpha = 0.12f)
        isFarmer -> Color(0xFFDCFCE7)
        else -> CardWhite
    }
    val bubbleShape = RoundedCornerShape(
        topStart = 16.dp,
        topEnd = 16.dp,
        bottomStart = if (isFarmer) 16.dp else 4.dp,
        bottomEnd = if (isFarmer) 4.dp else 16.dp
    )

    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = if (isFarmer) Arrangement.End else Arrangement.Start
    ) {
        Surface(
            color = bubbleColor,
            shape = bubbleShape,
            modifier = Modifier
                .widthIn(max = 290.dp)
                .border(
                    width = 1.dp,
                    color = if (message.isFailed) HazardRed else SproutBorder,
                    shape = bubbleShape
                )
        ) {
            Column(modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp)) {
                Text(
                    text = message.messageText,
                    fontSize = 14.sp,
                    color = DarkEarthFg,
                    lineHeight = 20.sp
                )
                Spacer(modifier = Modifier.height(4.dp))
                Row(
                    modifier = Modifier.align(Alignment.End),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    if (message.isFailed) {
                        Text(
                            text = "Failed • Tap to Retry",
                            fontSize = 11.sp,
                            fontWeight = FontWeight.Bold,
                            color = HazardRed,
                            modifier = Modifier.clickable(onClick = onRetry)
                        )
                    } else {
                        Text(
                            text = formatShortTime(message.createdAt),
                            fontSize = 10.sp,
                            color = MutedSlate
                        )
                        if (isFarmer) {
                            Spacer(modifier = Modifier.width(4.dp))
                            when {
                                !message.readAt.isNullOrBlank() -> Icon(
                                    imageVector = Icons.Default.DoneAll,
                                    contentDescription = "Read",
                                    tint = ForestGreenPrimary,
                                    modifier = Modifier.size(14.dp)
                                )
                                !message.deliveredAt.isNullOrBlank() -> Icon(
                                    imageVector = Icons.Default.DoneAll,
                                    contentDescription = "Delivered",
                                    tint = MutedSlate,
                                    modifier = Modifier.size(14.dp)
                                )
                                else -> Icon(
                                    imageVector = Icons.Default.Done,
                                    contentDescription = "Sent",
                                    tint = MutedSlate,
                                    modifier = Modifier.size(14.dp)
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}
