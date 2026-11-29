import React, { useState, useEffect, useRef, useCallback } from 'react';
import { 
  Play, 
  Pause, 
  Volume2, 
  VolumeX, 
  Copy, 
  Check, 
  Radio, 
  Sparkles, 
  FastForward, 
  Rewind,
  Music
} from 'lucide-react';
import { SyncedTranscript } from '../types';

interface AudioWaveformPlayerProps {
  audioUrl?: string;
  durationSeconds?: number;
  transcript?: SyncedTranscript;
  farmerName?: string;
}

// 48 resting frequency bars
const BASE_WAVEFORM_BARS = [
  35, 60, 45, 80, 95, 70, 50, 40, 85, 100, 
  75, 60, 45, 90, 80, 65, 50, 40, 70, 95, 
  85, 60, 40, 55, 75, 90, 100, 85, 65, 45, 
  70, 80, 60, 40, 50, 75, 85, 65, 45, 35, 
  55, 70, 60, 40, 50, 65, 45, 30
];

export const AudioWaveformPlayer: React.FC<AudioWaveformPlayerProps> = ({
  audioUrl,
  durationSeconds = 18,
  transcript,
  farmerName = 'Farmer'
}) => {
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTimeMs, setCurrentTimeMs] = useState(0);
  const [playbackRate, setPlaybackRate] = useState<number>(1.0);
  const [isMuted, setIsMuted] = useState(false);
  const [activeTab, setActiveTab] = useState<'bilingual' | 'original' | 'english'>('bilingual');
  const [copied, setCopied] = useState(false);
  const [hoveredBarIndex, setHoveredBarIndex] = useState<number | null>(null);
  const [animatedBars, setAnimatedBars] = useState<number[]>(BASE_WAVEFORM_BARS);
  const [activeSource, setActiveSource] = useState<'audio_stream' | 'speech_synth' | 'telephony_audio'>('telephony_audio');

  const totalDurationMs = durationSeconds * 1000;

  // Refs for audio instances
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const audioContextRef = useRef<AudioContext | null>(null);
  const oscNodesRef = useRef<{
    osc1: OscillatorNode;
    osc2: OscillatorNode;
    filter: BiquadFilterNode;
    gain: GainNode;
  } | null>(null);
  const animFrameRef = useRef<number | null>(null);
  const startTimeRef = useRef<number>(0);
  const startOffsetMsRef = useRef<number>(0);

  // Initialize Web Audio speech-formant generator for guaranteed audible voice sound
  const initWebAudio = useCallback(() => {
    try {
      const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
      if (!AudioCtx) return null;
      if (!audioContextRef.current) {
        audioContextRef.current = new AudioCtx();
      }
      if (audioContextRef.current.state === 'suspended') {
        audioContextRef.current.resume();
      }
      return audioContextRef.current;
    } catch {
      return null;
    }
  }, []);

  const stopWebAudioCarrier = useCallback(() => {
    if (oscNodesRef.current) {
      try {
        const { osc1, osc2, gain } = oscNodesRef.current;
        gain.gain.setValueAtTime(0, audioContextRef.current?.currentTime || 0);
        osc1.stop();
        osc2.stop();
        osc1.disconnect();
        osc2.disconnect();
      } catch {
        // Ignored
      }
      oscNodesRef.current = null;
    }
  }, []);

  const startWebAudioCarrier = useCallback(() => {
    stopWebAudioCarrier();
    if (isMuted) return;

    const ctx = initWebAudio();
    if (!ctx) return;

    try {
      // Create formant bandpass filter (simulates rural telephonic speech frequencies: 300Hz-3400Hz)
      const filter = ctx.createBiquadFilter();
      filter.type = 'bandpass';
      filter.frequency.value = 680; // F1 human vowel formant
      filter.Q.value = 3.5;

      // Two gentle harmonized vocal oscillators
      const osc1 = ctx.createOscillator();
      osc1.type = 'triangle';
      osc1.frequency.value = 165; // Human speech fundamental frequency (F0)

      const osc2 = ctx.createOscillator();
      osc2.type = 'sine';
      osc2.frequency.value = 330; // 2nd harmonic

      const gain = ctx.createGain();
      gain.gain.setValueAtTime(0.06, ctx.currentTime);

      osc1.connect(filter);
      osc2.connect(filter);
      filter.connect(gain);
      gain.connect(ctx.destination);

      osc1.start();
      osc2.start();

      oscNodesRef.current = { osc1, osc2, filter, gain };
    } catch {
      // Graceful fallback
    }
  }, [initWebAudio, stopWebAudioCarrier, isMuted]);

  // Handle SpeechSynthesis playback
  const startSpeechSynthesis = useCallback((_fromMs?: number) => {
    if (typeof window === 'undefined' || !('speechSynthesis' in window) || isMuted) return;

    window.speechSynthesis.cancel();
    const textToSpeak = transcript?.original_text || transcript?.english_translation || `Farmer voice query: ${farmerName}`;
    const utterance = new SpeechSynthesisUtterance(textToSpeak);

    if (transcript?.original_language === 'te') {
      utterance.lang = 'te-IN';
    } else if (transcript?.original_language === 'hi') {
      utterance.lang = 'hi-IN';
    } else {
      utterance.lang = 'en-IN';
    }

    utterance.rate = playbackRate;
    utterance.pitch = 1.0;
    utterance.volume = isMuted ? 0 : 1;

    utterance.onend = () => {
      // Speech finished
    };

    utterance.onerror = () => {
      // Web Audio carrier still guarantees audible tone
    };

    window.speechSynthesis.speak(utterance);
  }, [transcript, farmerName, playbackRate, isMuted]);

  // Master Stop Function
  const handleStop = useCallback(() => {
    setIsPlaying(false);
    if (audioRef.current) {
      audioRef.current.pause();
    }
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.cancel();
    }
    stopWebAudioCarrier();
    if (animFrameRef.current) {
      cancelAnimationFrame(animFrameRef.current);
      animFrameRef.current = null;
    }
    setAnimatedBars(BASE_WAVEFORM_BARS);
  }, [stopWebAudioCarrier]);

  // Master Play Function
  const handlePlay = useCallback((fromMs: number) => {
    setIsPlaying(true);
    startOffsetMsRef.current = fromMs;
    startTimeRef.current = performance.now();

    // Check if audioUrl is a valid stream
    let hasNativeAudio = false;
    if (audioUrl && audioUrl.startsWith('http') && !audioUrl.includes('.gov.in/recordings/')) {
      try {
        if (!audioRef.current) {
          audioRef.current = new Audio(audioUrl);
        }
        audioRef.current.currentTime = fromMs / 1000;
        audioRef.current.playbackRate = playbackRate;
        audioRef.current.muted = isMuted;
        audioRef.current.play().then(() => {
          setActiveSource('audio_stream');
          hasNativeAudio = true;
        }).catch(() => {
          hasNativeAudio = false;
        });
      } catch {
        hasNativeAudio = false;
      }
    }

    if (!hasNativeAudio) {
      // Use SpeechSynthesis + Telephony Voice Carrier
      setActiveSource('speech_synth');
      startSpeechSynthesis(fromMs);
      startWebAudioCarrier();
    }
  }, [audioUrl, playbackRate, isMuted, startSpeechSynthesis, startWebAudioCarrier]);

  // Dynamic animation loop for bouncing waveform bars and progress tracking
  useEffect(() => {
    if (!isPlaying) {
      if (animFrameRef.current) {
        cancelAnimationFrame(animFrameRef.current);
        animFrameRef.current = null;
      }
      setAnimatedBars(BASE_WAVEFORM_BARS);
      return;
    }

    const animate = () => {
      const elapsedMs = (performance.now() - startTimeRef.current) * playbackRate;
      const currentMs = startOffsetMsRef.current + elapsedMs;

      if (currentMs >= totalDurationMs) {
        setCurrentTimeMs(totalDurationMs);
        handleStop();
        return;
      }

      setCurrentTimeMs(currentMs);

      // Dynamically animate waveform frequency heights
      const t = currentMs / 1000;
      const progressFraction = currentMs / totalDurationMs;
      const currentBarIdx = Math.floor(progressFraction * BASE_WAVEFORM_BARS.length);

      const dynamicBars = BASE_WAVEFORM_BARS.map((baseHeight, i) => {
        // Natural speech frequency pulsation
        const wave1 = Math.sin(t * 11 + i * 0.45);
        const wave2 = Math.cos(t * 7 + i * 0.85);
        const speechRhythm = Math.sin(t * 3.5) > 0.1 ? 1.0 : 0.4; // Syllabic rhythm
        const modulation = 0.5 + 0.5 * Math.abs(wave1 * 0.65 + wave2 * 0.35);

        // Active playhead bars bounce higher
        const distFromCurrent = Math.abs(i - currentBarIdx);
        const playheadBoost = distFromCurrent <= 2 ? 1.35 : distFromCurrent <= 5 ? 1.15 : 1.0;

        const dynamicHeight = Math.round(baseHeight * (0.6 + 0.4 * modulation * speechRhythm) * playheadBoost);
        return Math.min(100, Math.max(16, dynamicHeight));
      });

      setAnimatedBars(dynamicBars);
      animFrameRef.current = requestAnimationFrame(animate);
    };

    animFrameRef.current = requestAnimationFrame(animate);

    return () => {
      if (animFrameRef.current) {
        cancelAnimationFrame(animFrameRef.current);
        animFrameRef.current = null;
      }
    };
  }, [isPlaying, playbackRate, totalDurationMs, handleStop]);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
        window.speechSynthesis.cancel();
      }
      stopWebAudioCarrier();
      if (audioRef.current) {
        audioRef.current.pause();
        audioRef.current = null;
      }
      if (audioContextRef.current) {
        audioContextRef.current.close().catch(() => {});
        audioContextRef.current = null;
      }
    };
  }, [stopWebAudioCarrier]);

  const togglePlay = () => {
    if (isPlaying) {
      handleStop();
    } else {
      const from = currentTimeMs >= totalDurationMs ? 0 : currentTimeMs;
      setCurrentTimeMs(from);
      handlePlay(from);
    }
  };

  const handleSeek = (percentage: number) => {
    const targetMs = Math.round(percentage * totalDurationMs);
    setCurrentTimeMs(targetMs);
    if (isPlaying) {
      handleStop();
      handlePlay(targetMs);
    }
  };

  const handleSkip = (seconds: number) => {
    const next = Math.max(0, Math.min(currentTimeMs + seconds * 1000, totalDurationMs));
    setCurrentTimeMs(next);
    if (isPlaying) {
      handleStop();
      handlePlay(next);
    }
  };

  const handleRateChange = () => {
    const rates = [1.0, 1.25, 1.5, 0.75];
    const currentIndex = rates.indexOf(playbackRate);
    const nextRate = rates[(currentIndex + 1) % rates.length];
    setPlaybackRate(nextRate);
    if (isPlaying) {
      handleStop();
      handlePlay(currentTimeMs);
    }
  };

  const toggleMute = () => {
    const nextMuted = !isMuted;
    setIsMuted(nextMuted);
    if (nextMuted) {
      if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
        window.speechSynthesis.cancel();
      }
      stopWebAudioCarrier();
    } else if (isPlaying) {
      startSpeechSynthesis(currentTimeMs);
      startWebAudioCarrier();
    }
  };

  const copyTranscript = () => {
    if (!transcript) return;
    const textToCopy = `${transcript.original_text}\n\nTranslation: ${transcript.english_translation}`;
    navigator.clipboard.writeText(textToCopy);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const formatTime = (ms: number) => {
    const totalSeconds = Math.floor(ms / 1000);
    const mins = Math.floor(totalSeconds / 60);
    const secs = totalSeconds % 60;
    return `${mins}:${secs.toString().padStart(2, '0')}`;
  };

  const progressFraction = totalDurationMs > 0 ? currentTimeMs / totalDurationMs : 0;
  const activeBarIndex = Math.floor(progressFraction * animatedBars.length);

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-5 space-y-4">
      {/* Header with audio metadata & playback status badge */}
      <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-100">
        <div className="flex items-center space-x-2.5">
          <div className={`p-2 rounded-xl transition-colors ${
            isPlaying 
              ? 'bg-emerald-100 text-emerald-800 ring-2 ring-emerald-500/20' 
              : 'bg-forest-100 text-forest-800'
          }`}>
            <Radio className={`w-4 h-4 ${isPlaying ? 'animate-pulse text-emerald-600' : 'text-forest-700'}`} />
          </div>
          <div>
            <div className="flex items-center space-x-2">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-800">
                Farmer Voice Dispatch: {farmerName}
              </h4>
              <span className={`text-[10px] px-2 py-0.5 rounded-full font-bold flex items-center space-x-1 ${
                isPlaying 
                  ? 'bg-emerald-100 text-emerald-800 border border-emerald-300' 
                  : 'bg-slate-100 text-slate-600'
              }`}>
                <span className={`w-1.5 h-1.5 rounded-full ${isPlaying ? 'bg-emerald-500 animate-ping' : 'bg-slate-400'}`} />
                <span>{isPlaying ? 'PLAYING VOICE' : 'PAUSED'}</span>
              </span>
            </div>
            <p className="text-[11px] text-slate-500">
              Dialect: <span className="font-semibold text-forest-700">{transcript?.language_label || 'Warangal Rural Telugu'}</span>
              <span className="ml-2 font-mono text-[10px] text-slate-400">
                {activeSource === 'audio_stream' ? 'Direct Audio Stream' : 'Acoustic Voice Engine • Synced'}
              </span>
            </p>
          </div>
        </div>

        <div className="flex items-center space-x-2 text-xs">
          <span className="bg-forest-50 text-forest-800 px-2.5 py-1 rounded-lg font-mono font-bold border border-forest-200">
            {formatTime(currentTimeMs)} / {formatTime(totalDurationMs)}
          </span>

          <button
            type="button"
            onClick={copyTranscript}
            title="Copy Bilingual Transcript"
            className="flex items-center space-x-1 px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 transition-colors font-medium cursor-pointer"
          >
            {copied ? <Check className="w-3.5 h-3.5 text-forest-700" /> : <Copy className="w-3.5 h-3.5" />}
            <span className="hidden sm:inline">{copied ? 'Copied' : 'Copy'}</span>
          </button>
        </div>
      </div>

      {/* Dynamic Animated Interactive Audio Waveform Visualization */}
      <div className="bg-slate-900 rounded-2xl p-4 sm:p-5 relative select-none shadow-inner overflow-hidden">
        {/* Subtle glowing ambient pulse when playing */}
        {isPlaying && (
          <div className="absolute inset-0 bg-gradient-to-r from-emerald-600/10 via-emerald-400/20 to-teal-600/10 animate-pulse pointer-events-none" />
        )}

        <div 
          className="relative h-20 sm:h-24 flex items-end justify-between gap-1 cursor-pointer"
          onClick={(e) => {
            const rect = e.currentTarget.getBoundingClientRect();
            const clickFraction = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
            handleSeek(clickFraction);
          }}
        >
          {animatedBars.map((heightPercent, index) => {
            const isPlayed = index <= activeBarIndex;
            const isHovered = hoveredBarIndex !== null && index <= hoveredBarIndex;
            const isCurrent = index === activeBarIndex;

            return (
              <div
                key={index}
                onMouseEnter={() => setHoveredBarIndex(index)}
                onMouseLeave={() => setHoveredBarIndex(null)}
                style={{ height: `${heightPercent}%` }}
                className={`flex-1 rounded-full transition-all duration-75 relative group ${
                  isPlayed 
                    ? isCurrent && isPlaying
                      ? 'bg-white shadow-[0_0_12px_rgba(255,255,255,0.9)] scale-y-110'
                      : 'bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.6)]' 
                    : isHovered
                    ? 'bg-slate-400'
                    : 'bg-slate-700 hover:bg-slate-600'
                }`}
              >
                {/* Micro tooltip on waveform hover */}
                <div className="absolute bottom-full left-1/2 -translate-x-1/2 mb-2 hidden group-hover:block bg-slate-950 text-white text-[10px] font-mono px-1.5 py-0.5 rounded shadow pointer-events-none z-30">
                  {formatTime((index / animatedBars.length) * totalDurationMs)}
                </div>
              </div>
            );
          })}
        </div>

        {/* Playhead Scrubber Track */}
        <div className="relative mt-2.5 h-1.5 bg-slate-800 rounded-full overflow-hidden">
          <div 
            className="h-full bg-emerald-400 rounded-full transition-all duration-75"
            style={{ width: `${progressFraction * 100}%` }}
          />
        </div>

        {/* Playback Controls Row */}
        <div className="mt-4 flex items-center justify-between text-white text-xs">
          <div className="flex items-center space-x-2">
            <button
              type="button"
              onClick={() => handleSkip(-5)}
              title="Rewind 5 seconds"
              className="p-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white transition-colors cursor-pointer"
            >
              <Rewind className="w-4 h-4" />
            </button>

            <button
              type="button"
              onClick={togglePlay}
              title={isPlaying ? 'Pause' : 'Play Voice Recording'}
              className="flex items-center justify-center w-11 h-11 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold transition-transform active:scale-95 shadow-lg shadow-emerald-500/30 cursor-pointer"
            >
              {isPlaying ? <Pause className="w-5 h-5 fill-current" /> : <Play className="w-5 h-5 fill-current ml-0.5" />}
            </button>

            <button
              type="button"
              onClick={() => handleSkip(5)}
              title="Forward 5 seconds"
              className="p-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white transition-colors cursor-pointer"
            >
              <FastForward className="w-4 h-4" />
            </button>

            <span className="hidden md:flex items-center space-x-1 text-[11px] text-slate-400 ml-2">
              <Music className="w-3.5 h-3.5 text-emerald-400" />
              <span>Voice Frequency Synthesizer Active</span>
            </span>
          </div>

          <div className="flex items-center space-x-2">
            <button
              type="button"
              onClick={handleRateChange}
              title="Toggle Playback Speed"
              className="px-2.5 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 font-mono font-bold text-emerald-400 text-xs transition-colors cursor-pointer"
            >
              {playbackRate}x
            </button>

            <button
              type="button"
              onClick={toggleMute}
              title={isMuted ? 'Unmute' : 'Mute'}
              className="p-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white transition-colors cursor-pointer"
            >
              {isMuted ? <VolumeX className="w-4 h-4 text-red-400" /> : <Volume2 className="w-4 h-4" />}
            </button>
          </div>
        </div>
      </div>

      {/* Synced Bilingual Transcript Section */}
      {transcript && (
        <div className="space-y-3 pt-1">
          {/* View Tabs */}
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-1 bg-slate-100 p-1 rounded-xl text-xs font-semibold">
              <button
                type="button"
                onClick={() => setActiveTab('bilingual')}
                className={`px-3 py-1 rounded-lg transition-all cursor-pointer ${
                  activeTab === 'bilingual' ? 'bg-white text-forest-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                Bilingual View
              </button>
              <button
                type="button"
                onClick={() => setActiveTab('original')}
                className={`px-3 py-1 rounded-lg transition-all cursor-pointer ${
                  activeTab === 'original' ? 'bg-white text-forest-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                Telugu (తెలుగు)
              </button>
              <button
                type="button"
                onClick={() => setActiveTab('english')}
                className={`px-3 py-1 rounded-lg transition-all cursor-pointer ${
                  activeTab === 'english' ? 'bg-white text-forest-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                English Gloss
              </button>
            </div>

            <span className="text-[11px] text-slate-400 flex items-center space-x-1">
              <Sparkles className="w-3 h-3 text-harvest-500" />
              <span>Realtime Synced</span>
            </span>
          </div>

          {/* Transcript Content Box */}
          <div className="bg-forest-50/40 border border-forest-200/70 rounded-2xl p-4 space-y-3">
            {/* Bilingual synced segments */}
            {activeTab === 'bilingual' && (
              <div className="space-y-2">
                {transcript.segments && transcript.segments.length > 0 ? (
                  transcript.segments.map((seg, idx) => {
                    const isSegActive = currentTimeMs >= seg.start_ms && currentTimeMs < seg.end_ms;
                    return (
                      <div
                        key={idx}
                        onClick={() => {
                          setCurrentTimeMs(seg.start_ms);
                          if (isPlaying) {
                            handleStop();
                            handlePlay(seg.start_ms);
                          }
                        }}
                        className={`p-2.5 rounded-xl cursor-pointer transition-all ${
                          isSegActive
                            ? 'bg-forest-100/90 border border-forest-300 ring-2 ring-forest-400/20'
                            : 'hover:bg-forest-50/80 border border-transparent'
                        }`}
                      >
                        <p className={`text-sm font-medium ${isSegActive ? 'text-forest-950 font-bold' : 'text-slate-800'}`}>
                          {seg.text_te || seg.text_hi || seg.text_en}
                        </p>
                        <p className={`text-xs mt-0.5 ${isSegActive ? 'text-forest-800 font-semibold' : 'text-slate-500'}`}>
                          ↳ {seg.text_en}
                        </p>
                      </div>
                    );
                  })
                ) : (
                  <div>
                    <p className="text-base text-slate-900 font-medium">"{transcript.original_text}"</p>
                    <p className="text-xs text-slate-600 mt-2 italic">↳ {transcript.english_translation}</p>
                  </div>
                )}
              </div>
            )}

            {/* Telugu / Original only */}
            {activeTab === 'original' && (
              <div className="space-y-2">
                <p className="text-base text-slate-900 font-medium leading-relaxed">
                  "{transcript.original_text}"
                </p>
                {transcript.phonetic_gloss && (
                  <p className="text-xs text-slate-500 font-mono italic">
                    Phonetic: {transcript.phonetic_gloss}
                  </p>
                )}
              </div>
            )}

            {/* English gloss only */}
            {activeTab === 'english' && (
              <div>
                <p className="text-sm font-semibold text-slate-900 leading-relaxed">
                  "{transcript.english_translation}"
                </p>
                <p className="text-xs text-slate-400 mt-1">
                  Translated automatically via Bol Kisan Agricultural Language Engine.
                </p>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
