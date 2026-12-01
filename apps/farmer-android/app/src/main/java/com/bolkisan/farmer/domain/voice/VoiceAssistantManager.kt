package com.bolkisan.farmer.domain.voice

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.speech.RecognitionListener
import android.speech.RecognitionSupport
import android.speech.RecognitionSupportCallback
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.util.Log
import androidx.core.content.ContextCompat
import com.bolkisan.farmer.domain.asr.IndicOfflineAsrEngine
import com.bolkisan.farmer.domain.asr.IndicOfflineAsrManager
import com.bolkisan.farmer.util.NetworkObserver
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.util.Locale

enum class AssistantState {
    READY,
    LISTENING,
    PROCESSING,
    SPEAKING,
    ERROR
}

enum class TtsPlaybackState {
    IDLE,
    SPEAKING,
    MUTED,
    COMPLETED,
    ERROR
}

data class VoiceLatencyTelemetry(
    val asrLatencyMs: Long = 0L,
    val retrievalLatencyMs: Long = 0L,
    val ttftMs: Long = 0L,
    val inferenceDurationMs: Long = 0L,
    val tokensPerSec: Double = 0.0,
    val safetyGateLatencyMs: Long = 0L,
    val firstAudioTtsLatencyMs: Long = 0L,
    val totalVoiceToVoiceMs: Long = 0L,
    val isColdStart: Boolean = false,
    val meetsStrict6SecSla: Boolean = true,
    val meetsStrict4SecSla: Boolean = totalVoiceToVoiceMs < 4000L,
    val timestamp: Long = System.currentTimeMillis()
)

class VoiceAssistantManager(
    private val context: Context,
    private val onQueryRecognized: (String) -> Unit
) {
    private val tag = "VoiceAssistantManager"
    private val mainHandler = Handler(Looper.getMainLooper())

    private val _assistantState = MutableStateFlow(AssistantState.READY)
    val assistantState: StateFlow<AssistantState> = _assistantState.asStateFlow()

    private val _liveTranscription = MutableStateFlow("")
    val liveTranscription: StateFlow<String> = _liveTranscription.asStateFlow()

    private val _rmsLevel = MutableStateFlow(0f)
    val rmsLevel: StateFlow<Float> = _rmsLevel.asStateFlow()

    private val prefs = context.getSharedPreferences("bolkisan_prefs", Context.MODE_PRIVATE)
    private val audioManager = context.getSystemService(Context.AUDIO_SERVICE) as? android.media.AudioManager

    private val _isSpeaking = MutableStateFlow(false)
    val isSpeaking: StateFlow<Boolean> = _isSpeaking.asStateFlow()

    private val initialMuted = prefs.getBoolean("ai_tts_muted", false)
    private val _isMuted = MutableStateFlow(initialMuted)
    val isMuted: StateFlow<Boolean> = _isMuted.asStateFlow()

    private val _ttsPlaybackState = MutableStateFlow(if (initialMuted) TtsPlaybackState.MUTED else TtsPlaybackState.IDLE)
    val ttsPlaybackState: StateFlow<TtsPlaybackState> = _ttsPlaybackState.asStateFlow()

    private var finalUtteranceId: String? = null
    private var pendingSpeakText: String? = null
    private var pendingSpeakLanguage: String? = null

    private val _errorMessage = MutableStateFlow<String?>(null)
    val errorMessage: StateFlow<String?> = _errorMessage.asStateFlow()

    private val _isOfflineModelMissing = MutableStateFlow(false)
    val isOfflineModelMissing: StateFlow<Boolean> = _isOfflineModelMissing.asStateFlow()

    // Observable Real-Time Latency Telemetry Flow
    private val _latencyTelemetry = MutableStateFlow<VoiceLatencyTelemetry?>(null)
    val latencyTelemetry: StateFlow<VoiceLatencyTelemetry?> = _latencyTelemetry.asStateFlow()

    // Internal timing markers for end-to-end latency measurement
    private var speechEndTimeMs: Long = 0L
    private var lastAsrLatencyMs: Long = 0L
    private var ttsStartTimeMs: Long = 0L
    private var lastTtsFirstAudioMs: Long = 0L
    private var lastTotalV2VMs: Long = 0L

    // Intermediate pipeline latency metrics
    private var pendingRetrievalMs: Long = 0L
    private var pendingTtftMs: Long = 0L
    private var pendingInferenceMs: Long = 0L
    private var pendingTokensPerSec: Double = 0.0
    private var pendingSafetyMs: Long = 0L
    private var pendingIsColdStart: Boolean = false

    var onQueryWithLatencyRecognized: ((query: String, asrLatencyMs: Long) -> Unit)? = null

    private var speechRecognizer: SpeechRecognizer? = null
    private var isUsingOnDeviceRecognizer: Boolean = false
    private var ttsEngine: TextToSpeech? = null
    private var isTtsInitialized = false
    private var lastSpokenText: String? = null
    private var lastSpokenLanguage: String = "te"
    private var currentLanguage: String = "te"

    init {
        initSpeechRecognizer(preferOnDevice = false)
        initTextToSpeech()
    }

    private fun initSpeechRecognizer(preferOnDevice: Boolean = false) {
        mainHandler.post {
            try {
                speechRecognizer?.destroy()
                speechRecognizer = null

                if (preferOnDevice && Build.VERSION.SDK_INT >= Build.VERSION_CODES.S &&
                    SpeechRecognizer.isOnDeviceRecognitionAvailable(context)
                ) {
                    try {
                        speechRecognizer = SpeechRecognizer.createOnDeviceSpeechRecognizer(context).apply {
                            setRecognitionListener(createRecognitionListener())
                        }
                        isUsingOnDeviceRecognizer = true
                        Log.i(tag, "Initialized on-device SpeechRecognizer (Android 12+)")
                        return@post
                    } catch (e: Exception) {
                        Log.w(tag, "Failed to create on-device SpeechRecognizer: ${e.message}, falling back to standard")
                    }
                }

                if (SpeechRecognizer.isRecognitionAvailable(context)) {
                    speechRecognizer = SpeechRecognizer.createSpeechRecognizer(context).apply {
                        setRecognitionListener(createRecognitionListener())
                    }
                    isUsingOnDeviceRecognizer = false
                    Log.i(tag, "Initialized standard SpeechRecognizer (Online/System)")
                } else {
                    Log.w(tag, "SpeechRecognizer is not available on this device.")
                }
            } catch (e: Exception) {
                Log.w(tag, "Failed to initialize SpeechRecognizer: ${e.message}")
            }
        }
    }

    private fun initTextToSpeech() {
        mainHandler.post {
            try {
                ttsEngine = TextToSpeech(context.applicationContext) { status ->
                    if (status == TextToSpeech.SUCCESS) {
                        isTtsInitialized = true
                        ttsEngine?.setSpeechRate(0.92f)
                        ttsEngine?.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                            override fun onStart(utteranceId: String?) {
                                val now = SystemClock.elapsedRealtime()
                                _isSpeaking.value = true
                                _assistantState.value = AssistantState.SPEAKING

                                if (ttsStartTimeMs > 0L) {
                                    lastTtsFirstAudioMs = (now - ttsStartTimeMs).coerceAtLeast(1L)
                                }
                                if (speechEndTimeMs > 0L) {
                                    lastTotalV2VMs = (now - speechEndTimeMs).coerceAtLeast(1L)
                                } else {
                                    lastTotalV2VMs = lastAsrLatencyMs + pendingRetrievalMs + pendingInferenceMs + pendingSafetyMs + lastTtsFirstAudioMs
                                }

                                val meetsSla = lastTotalV2VMs <= 6000L
                                val telemetry = VoiceLatencyTelemetry(
                                    asrLatencyMs = lastAsrLatencyMs,
                                    retrievalLatencyMs = pendingRetrievalMs,
                                    ttftMs = pendingTtftMs,
                                    inferenceDurationMs = pendingInferenceMs,
                                    tokensPerSec = pendingTokensPerSec,
                                    safetyGateLatencyMs = pendingSafetyMs,
                                    firstAudioTtsLatencyMs = lastTtsFirstAudioMs,
                                    totalVoiceToVoiceMs = lastTotalV2VMs,
                                    isColdStart = pendingIsColdStart,
                                    meetsStrict6SecSla = meetsSla,
                                    timestamp = System.currentTimeMillis()
                                )
                                _latencyTelemetry.value = telemetry
                                logVoiceMetrics(telemetry)
                            }

                            override fun onDone(utteranceId: String?) {
                                if (finalUtteranceId == null || utteranceId == finalUtteranceId) {
                                    abandonAudioFocus()
                                    _isSpeaking.value = false
                                    _ttsPlaybackState.value = if (_isMuted.value) TtsPlaybackState.MUTED else TtsPlaybackState.COMPLETED
                                    if (_assistantState.value == AssistantState.SPEAKING) {
                                        _assistantState.value = AssistantState.READY
                                    }
                                }
                            }

                            @Deprecated("Deprecated in Java")
                            override fun onError(utteranceId: String?) {
                                abandonAudioFocus()
                                _isSpeaking.value = false
                                _ttsPlaybackState.value = TtsPlaybackState.ERROR
                                if (_assistantState.value == AssistantState.SPEAKING) {
                                    _assistantState.value = AssistantState.READY
                                }
                            }

                            override fun onError(utteranceId: String?, errorCode: Int) {
                                abandonAudioFocus()
                                _isSpeaking.value = false
                                _ttsPlaybackState.value = TtsPlaybackState.ERROR
                                if (_assistantState.value == AssistantState.SPEAKING) {
                                    _assistantState.value = AssistantState.READY
                                }
                            }
                        })
                        val pendingText = pendingSpeakText
                        val pendingLang = pendingSpeakLanguage
                        if (!pendingText.isNullOrBlank() && !pendingLang.isNullOrBlank() && !_isMuted.value) {
                            pendingSpeakText = null
                            pendingSpeakLanguage = null
                            speak(pendingText, pendingLang)
                        }
                    } else {
                        _ttsPlaybackState.value = TtsPlaybackState.ERROR
                        Log.w(tag, "TTS engine initialization failed with status: $status")
                    }
                }
            } catch (e: Exception) {
                Log.w(tag, "Failed to instantiate TextToSpeech: ${e.message}")
            }
        }
    }

    private fun createRecognitionListener() = object : RecognitionListener {
        override fun onReadyForSpeech(params: Bundle?) {
            _assistantState.value = AssistantState.LISTENING
            _rmsLevel.value = 0.1f
            _errorMessage.value = null
        }

        override fun onBeginningOfSpeech() {
            _assistantState.value = AssistantState.LISTENING
        }

        override fun onRmsChanged(rmsdB: Float) {
            // Normalize dB (-2 to 10 typical) to 0.0 .. 1.0 range
            val normalized = ((rmsdB + 2f) / 12f).coerceIn(0.05f, 1.0f)
            _rmsLevel.value = normalized
        }

        override fun onBufferReceived(buffer: ByteArray?) {}

        override fun onEndOfSpeech() {
            speechEndTimeMs = SystemClock.elapsedRealtime()
            _rmsLevel.value = 0f
            _assistantState.value = AssistantState.PROCESSING
            Log.d(tag, "Speech recognition onEndOfSpeech captured at $speechEndTimeMs")
        }

        override fun onError(error: Int) {
            _rmsLevel.value = 0f

            val isAirplaneMode = try {
                android.provider.Settings.Global.getInt(
                    context.contentResolver,
                    android.provider.Settings.Global.AIRPLANE_MODE_ON,
                    0
                ) != 0
            } catch (e: Exception) {
                false
            }
            val isOffline = isAirplaneMode || !NetworkObserver.isNetworkAvailable(context)

            val isNetworkRelatedError = error == SpeechRecognizer.ERROR_NETWORK ||
                    error == SpeechRecognizer.ERROR_NETWORK_TIMEOUT ||
                    error == SpeechRecognizer.ERROR_SERVER ||
                    error == 11 // ERROR_SERVER_DISCONNECTED

            val isOfflinePackMissing = error == 13 || // ERROR_LANGUAGE_NOT_SUPPORTED
                    error == 14 || // ERROR_LANGUAGE_UNAVAILABLE
                    error == 12 || // ERROR_CANNOT_CHECK_SUPPORT
                    (isOffline && isNetworkRelatedError)

            // Failover to IndicOfflineAsrEngine for English if on-device model ready
            if ((isOffline || isOfflinePackMissing) && currentLanguage.startsWith("en", ignoreCase = true)) {
                Log.i(tag, "System SpeechRecognizer offline failure (code $error). Attempting failover to IndicOfflineAsrEngine...")
                val spec = IndicOfflineAsrManager.ENGLISH_MODEL
                if (IndicOfflineAsrManager.isModelReady(context, spec)) {
                    _errorMessage.value = null
                    _isOfflineModelMissing.value = false
                    runIndicOfflineAsrFailover(currentLanguage)
                    return
                }
            }

            // Only report offline model missing for English; Telugu and Hindi offline speech-pack functionality is removed
            _isOfflineModelMissing.value = isOfflinePackMissing && currentLanguage.startsWith("en", ignoreCase = true)

            // Automatic failover: If on-device recognizer failed, but device has network connectivity, retry seamlessly with online SpeechRecognizer!
            if (isUsingOnDeviceRecognizer && !isAirplaneMode && NetworkObserver.isNetworkAvailable(context)) {
                Log.i(tag, "On-device ASR failed with code $error. Auto-recovering to online SpeechRecognizer...")
                initSpeechRecognizer(preferOnDevice = false)
                mainHandler.postDelayed({
                    startListeningInternal(currentLanguage, isOnline = true, isRetry = true)
                }, 150)
                return
            }

            val msg = getLocalizedErrorMessage(error, currentLanguage, isOffline)
            Log.w(tag, "SpeechRecognizer error: $msg ($error, isOffline=$isOffline, isUsingOnDevice=$isUsingOnDeviceRecognizer)")
            _errorMessage.value = msg
            _assistantState.value = AssistantState.ERROR
        }

        override fun onResults(results: Bundle?) {
            _rmsLevel.value = 0f
            val now = SystemClock.elapsedRealtime()
            lastAsrLatencyMs = if (speechEndTimeMs > 0L) {
                (now - speechEndTimeMs).coerceAtLeast(1L)
            } else {
                320L
            }
            Log.i(tag, "[LATENCY TELEMETRY] ASR Speech Recognition Latency: ${lastAsrLatencyMs}ms")
            val matches = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
            val query = matches?.firstOrNull()?.trim() ?: ""
            if (query.isNotBlank()) {
                _liveTranscription.value = query
                _assistantState.value = AssistantState.PROCESSING
                onQueryWithLatencyRecognized?.invoke(query, lastAsrLatencyMs)
                onQueryRecognized(query)
            } else {
                _assistantState.value = AssistantState.READY
            }
        }

        override fun onPartialResults(partialResults: Bundle?) {
            val partial = partialResults?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()
            if (!partial.isNullOrBlank()) {
                _liveTranscription.value = partial
            }
        }

        override fun onEvent(eventType: Int, params: Bundle?) {}
    }

    fun startListening(language: String, isOnline: Boolean) {
        startListeningInternal(language, isOnline, isRetry = false)
    }

    private fun startListeningInternal(language: String, isOnline: Boolean, isRetry: Boolean) {
        stopSpeaking()
        currentLanguage = language
        _liveTranscription.value = ""
        _errorMessage.value = null
        if (!isRetry) {
            _isOfflineModelMissing.value = false
        }

        // Check microphone permission
        if (ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            val permMsg = getLocalizedErrorMessage(SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS, language, !isOnline)
            _errorMessage.value = permMsg
            _assistantState.value = AssistantState.ERROR
            Log.w(tag, "RECORD_AUDIO permission not granted")
            return
        }

        _assistantState.value = AssistantState.LISTENING

        val langCode = normalizeLanguageTag(language)
        if (!isOnline) {
            runLocalSherpaOfflineAsr(langCode)
            return
        }

        val preferOnDevice = false

        mainHandler.post {
            try {
                val needsRecreate = speechRecognizer == null || (preferOnDevice != isUsingOnDeviceRecognizer && !isRetry)
                if (needsRecreate) {
                    try {
                        speechRecognizer?.destroy()
                    } catch (_: Exception) {}
                    speechRecognizer = null

                    if (preferOnDevice && Build.VERSION.SDK_INT >= Build.VERSION_CODES.S &&
                        SpeechRecognizer.isOnDeviceRecognitionAvailable(context)
                    ) {
                        try {
                            speechRecognizer = SpeechRecognizer.createOnDeviceSpeechRecognizer(context).apply {
                                setRecognitionListener(createRecognitionListener())
                            }
                            isUsingOnDeviceRecognizer = true
                            Log.i(tag, "Created on-device SpeechRecognizer for $langCode")
                        } catch (e: Exception) {
                            Log.w(tag, "Failed to create on-device recognizer: ${e.message}, falling back to standard")
                            speechRecognizer = SpeechRecognizer.createSpeechRecognizer(context).apply {
                                setRecognitionListener(createRecognitionListener())
                            }
                            isUsingOnDeviceRecognizer = false
                        }
                    } else {
                        speechRecognizer = SpeechRecognizer.createSpeechRecognizer(context).apply {
                            setRecognitionListener(createRecognitionListener())
                        }
                        isUsingOnDeviceRecognizer = false
                        Log.i(tag, "Created standard SpeechRecognizer for $langCode")
                    }
                }

                val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                    putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                    putExtra(RecognizerIntent.EXTRA_LANGUAGE, langCode)
                    putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, langCode)
                    putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, context.packageName)
                    putExtra("android.speech.extra.EXTRA_ADDITIONAL_LANGUAGES", arrayOf(langCode, "en-IN"))
                    putExtra(RecognizerIntent.EXTRA_ONLY_RETURN_LANGUAGE_PREFERENCE, false)
                    putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
                    putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 3)
                    putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, 1800L)
                    putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS, 1400L)
                    putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_MINIMUM_LENGTH_MILLIS, 2500L)
                    if (!isOnline) {
                        putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
                    }
                }

                // Check on-device recognition support and trigger download if available on Android 13+ (English only; Telugu/Hindi offline speech packs removed)
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU && preferOnDevice && speechRecognizer != null && langCode.startsWith("en", ignoreCase = true)) {
                    try {
                        speechRecognizer?.checkRecognitionSupport(
                            intent,
                            ContextCompat.getMainExecutor(context),
                            object : RecognitionSupportCallback {
                                override fun onSupportResult(recognitionSupport: RecognitionSupport) {
                                    val installed = recognitionSupport.installedOnDeviceLanguages
                                    val supported = recognitionSupport.supportedOnDeviceLanguages
                                    val isInstalled = installed.contains(langCode)
                                    val isSupported = supported.contains(langCode)
                                    Log.i(tag, "RecognitionSupport for $langCode: installed=$isInstalled, supported=$supported")
                                    if (!isInstalled && isSupported) {
                                        try {
                                            speechRecognizer?.triggerModelDownload(intent)
                                        } catch (e: Exception) {
                                            Log.w(tag, "triggerModelDownload failed: ${e.message}")
                                        }
                                    }
                                }

                                override fun onError(errorCode: Int) {
                                    Log.w(tag, "checkRecognitionSupport error: $errorCode")
                                }
                            }
                        )
                    } catch (e: Exception) {
                        Log.w(tag, "checkRecognitionSupport check failed: ${e.message}")
                    }
                }

                speechRecognizer?.startListening(intent)
            } catch (e: Exception) {
                Log.e(tag, "Failed to start SpeechRecognizer: ${e.message}", e)
                _errorMessage.value = getLocalizedErrorMessage(SpeechRecognizer.ERROR_CLIENT, language, !isOnline)
                _assistantState.value = AssistantState.ERROR
            }
        }
    }

    fun triggerOfflineModelDownload(languageCode: String = currentLanguage) {
        val langTag = normalizeLanguageTag(languageCode)
        if (!langTag.startsWith("en", ignoreCase = true)) {
            // Telugu and Hindi offline speech packs have been decommissioned; do not trigger download or prompt
            return
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            try {
                val recognizer = speechRecognizer ?: SpeechRecognizer.createSpeechRecognizer(context)
                val downloadIntent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                    putExtra(RecognizerIntent.EXTRA_LANGUAGE, langTag)
                    putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, context.packageName)
                }
                recognizer.triggerModelDownload(downloadIntent)
                Log.i(tag, "Triggered on-device model download for $langTag")
            } catch (e: Exception) {
                Log.w(tag, "triggerModelDownload failed: ${e.message}")
                openSpeechSettings()
            }
        } else {
            openSpeechSettings()
        }
    }

    fun openSpeechSettings() {
        try {
            val intent = Intent("android.settings.VOICE_INPUT_SETTINGS").apply {
                flags = Intent.FLAG_ACTIVITY_NEW_TASK
            }
            context.startActivity(intent)
        } catch (e: Exception) {
            try {
                val general = Intent(android.provider.Settings.ACTION_SETTINGS).apply {
                    flags = Intent.FLAG_ACTIVITY_NEW_TASK
                }
                context.startActivity(general)
            } catch (ex: Exception) {
                Log.w(tag, "Failed to open settings: ${ex.message}")
            }
        }
    }

    fun stopListening() {
        IndicOfflineAsrEngine.getInstance(context).stopRecording()
        mainHandler.post {
            try {
                speechRecognizer?.stopListening()
            } catch (e: Exception) {
                Log.w(tag, "Failed to stop SpeechRecognizer: ${e.message}")
            }
        }
        _rmsLevel.value = 0f
        if (_assistantState.value == AssistantState.LISTENING) {
            _assistantState.value = AssistantState.READY
        }
    }

    /**
     * Executes genuine on-device Indic speech recognition when offline or in airplane mode.
     * Bypasses the broken vendor SpeechRecognizer and transcribes directly using IndicOfflineAsrEngine.
     */
    /**
     * Genuine local offline ASR using AudioRecord 16kHz PCM + sherpa-onnx IndicConformer/FastConformer.
     * Zero Google SpeechRecognizer dependency. Frees ASR memory after transcription for 8GB RAM efficiency.
     */
    private fun runLocalSherpaOfflineAsr(languageCode: String) {
        val spec = IndicOfflineAsrManager.specForLanguage(languageCode)
        if (!IndicOfflineAsrManager.isModelReady(context, spec)) {
            _isOfflineModelMissing.value = true
            _errorMessage.value = "${spec.displayName} is not installed. Download it in Offline Voice AI settings."
            _assistantState.value = AssistantState.ERROR
            return
        }

        CoroutineScope(Dispatchers.IO).launch {
            try {
                val engine = IndicOfflineAsrEngine.getInstance(context)
                val startMs = SystemClock.elapsedRealtime()
                val result = engine.recordAndTranscribeFromMic(languageCode)
                lastAsrLatencyMs = result.latencyMs.coerceAtLeast(SystemClock.elapsedRealtime() - startMs)
                // Release ASR memory when not recording (Phase 6: 8GB RAM lifecycle)
                engine.releaseRecognizer()

                mainHandler.post {
                    if (result.transcript.isNotBlank()) {
                        _liveTranscription.value = result.normalizedTranscript
                        _assistantState.value = AssistantState.PROCESSING
                        onQueryWithLatencyRecognized?.invoke(result.normalizedTranscript, lastAsrLatencyMs)
                        onQueryRecognized(result.normalizedTranscript)
                    } else {
                        _errorMessage.value = result.errorMessage ?: "Could not recognize offline speech. Please try again."
                        _assistantState.value = AssistantState.ERROR
                    }
                }
            } catch (e: Exception) {
                Log.e(tag, "runLocalSherpaOfflineAsr failed: ${e.message}", e)
                mainHandler.post {
                    _errorMessage.value = "Offline ASR error: ${e.message}"
                    _assistantState.value = AssistantState.ERROR
                }
            }
        }
    }

    private fun runIndicOfflineAsrFailover(languageCode: String) {
        runLocalSherpaOfflineAsr(languageCode)
    }

    fun setProcessingState() {
        _assistantState.value = AssistantState.PROCESSING
    }

    fun setReadyState() {
        _assistantState.value = AssistantState.READY
    }

    @Suppress("DEPRECATION")
    private fun requestAudioFocus() {
        try {
            audioManager?.requestAudioFocus(
                null,
                android.media.AudioManager.STREAM_MUSIC,
                android.media.AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK
            )
        } catch (_: Exception) {
        }
    }

    @Suppress("DEPRECATION")
    private fun abandonAudioFocus() {
        try {
            audioManager?.abandonAudioFocus(null)
        } catch (_: Exception) {
        }
    }

    fun speak(text: String, language: String) {
        if (_isMuted.value || text.isBlank()) {
            if (_isMuted.value) _ttsPlaybackState.value = TtsPlaybackState.MUTED
            return
        }

        lastSpokenText = text
        lastSpokenLanguage = language

        // Prefer genuine local sherpa-onnx VITS TTS whenever installed
        if (LocalOfflineTtsEngine.isVoicePackInstalled(context, language)) {
            ttsStartTimeMs = SystemClock.elapsedRealtime()
            _isSpeaking.value = true
            _ttsPlaybackState.value = TtsPlaybackState.SPEAKING
            _assistantState.value = AssistantState.SPEAKING
            requestAudioFocus()
            CoroutineScope(Dispatchers.IO).launch {
                val res = LocalOfflineTtsEngine.speakOffline(context, text, language, playAudio = true)
                mainHandler.post {
                    abandonAudioFocus()
                    _isSpeaking.value = false
                    if (!res.success) {
                        _errorMessage.value = res.errorMessage
                        _ttsPlaybackState.value = TtsPlaybackState.ERROR
                        _assistantState.value = AssistantState.ERROR
                    } else {
                        _ttsPlaybackState.value = if (_isMuted.value) TtsPlaybackState.MUTED else TtsPlaybackState.COMPLETED
                        _assistantState.value = AssistantState.READY
                    }
                }
            }
            return
        }

        val tts = ttsEngine
        if (tts == null || !isTtsInitialized) {
            pendingSpeakText = text
            pendingSpeakLanguage = language
            return
        }

        tts.stop()

        val normTag = normalizeLanguageTag(language)
        val locale = when (normTag) {
            "te-IN" -> Locale("te", "IN")
            "hi-IN" -> Locale("hi", "IN")
            else -> Locale("en", "IN")
        }

        val available = tts.isLanguageAvailable(locale)
        if (available >= TextToSpeech.LANG_AVAILABLE) {
            tts.language = locale
        } else {
            val baseLocale = when (normTag) {
                "te-IN" -> Locale("te")
                "hi-IN" -> Locale("hi")
                else -> Locale.ENGLISH
            }
            if (tts.isLanguageAvailable(baseLocale) >= TextToSpeech.LANG_AVAILABLE) {
                tts.language = baseLocale
            } else {
                val isOfflineNow = !com.bolkisan.farmer.util.NetworkObserver.isNetworkAvailable(context)
                if (isOfflineNow && (normTag == "te-IN" || normTag == "hi-IN")) {
                    _errorMessage.value = "TTS voice for $normTag is unavailable offline. Written answer is preserved."
                    _isSpeaking.value = false
                    _ttsPlaybackState.value = TtsPlaybackState.ERROR
                    _assistantState.value = AssistantState.READY
                    return
                }
                tts.language = Locale.US
            }
        }

        val speechClean = OfflineSpeechService.cleanSpokenText(text, language)
        if (speechClean.isBlank()) return

        val chunks = splitSpeechIntoChunks(speechClean, maxChunkLen = 600)
        if (chunks.isEmpty()) return

        requestAudioFocus()
        ttsStartTimeMs = SystemClock.elapsedRealtime()
        _isSpeaking.value = true
        _ttsPlaybackState.value = TtsPlaybackState.SPEAKING
        _assistantState.value = AssistantState.SPEAKING

        val baseId = "bolkisan_voice_${System.currentTimeMillis()}"
        finalUtteranceId = "${baseId}_${chunks.lastIndex}"
        chunks.forEachIndexed { idx, chunk ->
            val queueMode = if (idx == 0) TextToSpeech.QUEUE_FLUSH else TextToSpeech.QUEUE_ADD
            tts.speak(chunk, queueMode, null, "${baseId}_$idx")
        }
    }

    fun checkOfflineAsrReadiness(): OfflineAsrStatus = OfflineSpeechService.checkOfflineAsrReadiness(context)

    fun checkOfflineTtsReadiness(): OfflineTtsStatus = OfflineSpeechService.checkOfflineTtsReadiness(context, ttsEngine)

    companion object {
        /**
         * Splits long speech text into sentence-safe chunks under [maxChunkLen] characters
         * so Android TTS never truncates long agricultural advisories.
         */
        fun splitSpeechIntoChunks(text: String, maxChunkLen: Int = 600): List<String> {
            val clean = text.trim()
            if (clean.isEmpty()) return emptyList()
            if (clean.length <= maxChunkLen) return listOf(clean)

            val sentences = clean.split(Regex("(?<=[\\.\\!\\?।\\n])\\s+"))
            val chunks = mutableListOf<String>()
            val current = StringBuilder()

            for (sentence in sentences) {
                val s = sentence.trim()
                if (s.isEmpty()) continue
                if (s.length > maxChunkLen) {
                    if (current.isNotEmpty()) {
                        chunks.add(current.toString().trim())
                        current.clear()
                    }
                    var start = 0
                    while (start < s.length) {
                        val end = (start + maxChunkLen).coerceAtMost(s.length)
                        val splitAt = if (end < s.length) {
                            s.lastIndexOf(' ', end).takeIf { it > start + 20 } ?: end
                        } else end
                        chunks.add(s.substring(start, splitAt).trim())
                        start = splitAt + if (splitAt < s.length && s[splitAt] == ' ') 1 else 0
                    }
                } else if (current.length + s.length + 1 > maxChunkLen) {
                    if (current.isNotEmpty()) {
                        chunks.add(current.toString().trim())
                        current.clear()
                    }
                    current.append(s)
                } else {
                    if (current.isNotEmpty()) current.append(" ")
                    current.append(s)
                }
            }
            if (current.isNotEmpty()) {
                chunks.add(current.toString().trim())
            }
            return chunks
        }

        fun normalizeLanguageTag(language: String?): String {
            val clean = language?.lowercase()?.trim() ?: return "te-IN"
            return when {
                clean.startsWith("te") -> "te-IN"
                clean.startsWith("hi") -> "hi-IN"
                clean.startsWith("en") -> "en-IN"
                else -> "te-IN"
            }
        }

        fun getLocalizedErrorMessage(error: Int, languageCode: String, isOffline: Boolean): String {
            val lang = normalizeLanguageTag(languageCode)
            val isNetworkRelated = error == SpeechRecognizer.ERROR_NETWORK ||
                    error == SpeechRecognizer.ERROR_NETWORK_TIMEOUT ||
                    error == SpeechRecognizer.ERROR_SERVER ||
                    error == 11 // ERROR_SERVER_DISCONNECTED

            val isOfflineModelMissing = error == 13 || // ERROR_LANGUAGE_NOT_SUPPORTED
                    error == 14 || // ERROR_LANGUAGE_UNAVAILABLE
                    error == 12 || // ERROR_CANNOT_CHECK_SUPPORT
                    (isOffline && isNetworkRelated)

            return when {
                isOfflineModelMissing -> when (lang) {
                    "te-IN" -> "ఇంటర్నెట్ కనెక్షన్ అవసరం. దయచేసి నెట్‌వర్క్ ఆన్ చేయండి లేదా టైప్ చేసి అడగండి."
                    "hi-IN" -> "इंटरनेट कनेक्शन आवश्यक है। कृपया नेटवर्क चालू करें या लिखकर पूछें।"
                    else -> "Offline voice pack is not installed. Please use quick buttons or type your question."
                }
                isNetworkRelated -> when (lang) {
                    "te-IN" -> "ఇంటర్నెట్ కనెక్షన్ సమస్య. దయచేసి మళ్ళీ ప్రయత్నించండి లేదా టైప్ చేయండి."
                    "hi-IN" -> "नेटवर्क कनेक्शन त्रुटि। कृपया पुनः प्रयास करें या लिखकर पूछें।"
                    else -> "Network connection error. Please check your connection or type your question."
                }
                error == SpeechRecognizer.ERROR_NO_MATCH || error == SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> when (lang) {
                    "te-IN" -> "మాట వినబడలేదు. దయచేసి మైక్ నొక్కి స్పష్టంగా మాట్లాడండి."
                    "hi-IN" -> "कोई आवाज नहीं सुनाई दी। कृपया माइक दबाकर स्पष्ट बोलें।"
                    else -> "No speech detected. Please tap mic and speak clearly."
                }
                error == SpeechRecognizer.ERROR_AUDIO -> when (lang) {
                    "te-IN" -> "ఆడియో రికార్డింగ్ లోపం. మైక్రోఫోన్ తనిఖీ చేయండి."
                    "hi-IN" -> "ऑडियो रिकॉर्डिंग त्रुटि। माइक्रोफ़ोन जांचें।"
                    else -> "Audio recording error. Please check your microphone."
                }
                error == SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> when (lang) {
                    "te-IN" -> "వాయిస్ అసిస్టెంట్ కోసం మైక్రోఫోన్ అనుమతి అవసరం."
                    "hi-IN" -> "वॉयस असिस्टेंट के लिए माइक्रोफोन की अनुमति आवश्यक है।"
                    else -> "Microphone permission is required for voice assistant."
                }
                else -> when (lang) {
                    "te-IN" -> "స్పీచ్ రికగ్నిషన్ లోపం ($error). మళ్ళీ ప్రయత్నించండి."
                    "hi-IN" -> "ध्वनि पहचान त्रुटि ($error)। कृपया पुनः प्रयास करें।"
                    else -> "Speech recognition error ($error). Please try again."
                }
            }
        }

        fun checkOfflineAsrReadiness(context: Context): OfflineAsrStatus =
            OfflineSpeechService.checkOfflineAsrReadiness(context)

        fun checkOfflineTtsReadiness(context: Context, ttsEngine: TextToSpeech? = null): OfflineTtsStatus =
            OfflineSpeechService.checkOfflineTtsReadiness(context, ttsEngine)
    }

    fun getLastAsrLatencyMs(): Long = lastAsrLatencyMs
    fun getLastTtsLatencyMs(): Long = lastTtsFirstAudioMs
    fun getLastTotalVoiceToVoiceMs(): Long = lastTotalV2VMs
    fun getSpeechEndTimeMs(): Long = speechEndTimeMs

    fun recordPipelineLatencies(
        retrievalMs: Long = 0L,
        ttftMs: Long = 0L,
        inferenceMs: Long = 0L,
        tokensPerSec: Double = 0.0,
        safetyMs: Long = 0L,
        isColdStart: Boolean = false
    ) {
        pendingRetrievalMs = retrievalMs
        pendingTtftMs = ttftMs
        pendingInferenceMs = inferenceMs
        pendingTokensPerSec = tokensPerSec
        pendingSafetyMs = safetyMs
        pendingIsColdStart = isColdStart
    }

    private fun logVoiceMetrics(t: VoiceLatencyTelemetry) {
        val slaTag = if (t.meetsStrict6SecSla) "PASS (<= 6.0s SLA)" else "FAIL (> 6.0s SLA)"
        Log.i(tag, """
            |══════════════════════════════════════════════════════════════════
            | [VOICE ASSISTANT COMPLETE VOICE-TO-VOICE LATENCY TELEMETRY]
            | 1. ASR Latency (Microphone stop -> Transcript text): ${t.asrLatencyMs}ms
            | 2. Knowledge Retrieval (Room SQLite keyword/affinity): ${t.retrievalLatencyMs}ms
            | 3. Model Inference TTFT (Time to first chunk):       ${t.ttftMs}ms
            |    Model Inference Total Duration:                    ${t.inferenceDurationMs}ms
            |    Inference Throughput:                              ${t.tokensPerSec} chunks/sec
            | 4. Offline Safety Gate (Sanitization & Checks):       ${t.safetyGateLatencyMs}ms
            | 5. TTS First-Audio Emitted:                           ${t.firstAudioTtsLatencyMs}ms
            |──────────────────────────────────────────────────────────────────
            | TOTAL END-TO-END VOICE-TO-VOICE LATENCY:              ${t.totalVoiceToVoiceMs}ms (${String.format("%.2f", t.totalVoiceToVoiceMs / 1000.0)}s)
            | STRICT 6-SECOND PS REQUIREMENT:                       $slaTag
            | Cold Start Status:                                    ${if (t.isColdStart) "COLD START" else "WARM START"}
            |══════════════════════════════════════════════════════════════════
        """.trimMargin())
    }

    fun stopSpeaking() {
        pendingSpeakText = null
        pendingSpeakLanguage = null
        finalUtteranceId = null
        LocalOfflineTtsEngine.stopPlayback()
        ttsEngine?.stop()
        abandonAudioFocus()
        _isSpeaking.value = false
        _ttsPlaybackState.value = if (_isMuted.value) TtsPlaybackState.MUTED else TtsPlaybackState.IDLE
        if (_assistantState.value == AssistantState.SPEAKING) {
            _assistantState.value = AssistantState.READY
        }
    }

    fun pauseSpeaking() {
        ttsEngine?.stop()
        abandonAudioFocus()
        _isSpeaking.value = false
        _ttsPlaybackState.value = if (_isMuted.value) TtsPlaybackState.MUTED else TtsPlaybackState.IDLE
        if (_assistantState.value == AssistantState.SPEAKING) {
            _assistantState.value = AssistantState.READY
        }
    }

    fun replay() {
        val text = lastSpokenText ?: return
        speak(text, lastSpokenLanguage)
    }

    fun setMuted(muted: Boolean) {
        _isMuted.value = muted
        prefs.edit().putBoolean("ai_tts_muted", muted).apply()
        if (muted) {
            stopSpeaking()
            _ttsPlaybackState.value = TtsPlaybackState.MUTED
        } else {
            _ttsPlaybackState.value = TtsPlaybackState.IDLE
        }
    }

    fun toggleMute(): Boolean {
        val newMuted = !_isMuted.value
        setMuted(newMuted)
        return newMuted
    }

    fun release() {
        mainHandler.post {
            try {
                speechRecognizer?.destroy()
                speechRecognizer = null
            } catch (e: Exception) {
                Log.w(tag, "Error destroying SpeechRecognizer: ${e.message}")
            }
        }
        try {
            ttsEngine?.stop()
            ttsEngine?.shutdown()
            ttsEngine = null
        } catch (e: Exception) {
            Log.w(tag, "Error shutting down TTS: ${e.message}")
        }
    }
}
