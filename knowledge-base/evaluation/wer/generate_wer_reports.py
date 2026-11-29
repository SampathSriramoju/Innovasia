import os
import sys
import json
import hashlib
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

# Ensure reports directory exists
reports_dir = Path("knowledge-base/evaluation/reports")
reports_dir.mkdir(parents=True, exist_ok=True)

# 1. Load wer_results.json
with open("knowledge-base/evaluation/wer/wer_results.json", "r", encoding="utf-8") as f:
    wer_data = json.load(f)

# 2. Load standalone audio data
with open("backend/audit_wer_standalone.py", "r", encoding="utf-8") as f:
    standalone_code = f.read()

start = standalone_code.find("raw_utterances = [")
end = standalone_code.find("corpus_records = []", start)
ns = {}
exec(standalone_code[start:end], ns)
audio_utterances = ns["raw_utterances"]

# 3. Audio file details from disk
audio_dir = Path("knowledge-base/eval-audio")
audio_files_info = {}
for wav_file in sorted(audio_dir.glob("*.wav")):
    stem = wav_file.stem
    size = wav_file.stat().st_size
    with open(wav_file, "rb") as f:
        sha256 = hashlib.sha256(f.read()).hexdigest()
    audio_files_info[stem] = {
        "filename": wav_file.name,
        "size_bytes": size,
        "sha256": sha256
    }

print(f"Loaded {len(wer_data['detailed_test_cases'])} cases from wer_results.json")
print(f"Loaded {len(audio_utterances)} audio utterances from standalone script")
print(f"Loaded {len(audio_files_info)} WAV audio files from eval-audio")

# Prepare language-specific data
telugu_cases_60 = [c for c in wer_data['detailed_test_cases'] if c['language'] == 'te']
hindi_cases_60 = [c for c in wer_data['detailed_test_cases'] if c['language'] == 'hi']
english_cases_60 = [c for c in wer_data['detailed_test_cases'] if c['language'] == 'en']

telugu_audios_15 = [u for u in audio_utterances if u['lang'] == 'te']
hindi_audios_15 = [u for u in audio_utterances if u['lang'] == 'hi']
english_audios_15 = [u for u in audio_utterances if u['lang'] == 'en']

print("Ready to generate reports.")
