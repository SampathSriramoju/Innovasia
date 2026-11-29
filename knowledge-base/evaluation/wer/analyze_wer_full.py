import os
import sys
import json
import re
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

# Load 60-sample wer_results.json
with open('knowledge-base/evaluation/wer/wer_results.json', 'r', encoding='utf-8') as f:
    wer_60 = json.load(f)

# Load 45-sample audit_wer_standalone_results.json
with open('backend/audit_wer_standalone_results.json', 'r', encoding='utf-8') as f:
    wer_45 = json.load(f)

print("="*60)
print("WER ANALYSIS SUITE")
print("="*60)
print(f"60-sample dataset total utterances: {wer_60['overall_metrics']['total_audio_utterances']}")
print(f"45-sample audio corpus total files: {wer_45['total_samples']}")

# Parse 45 utterances from audit_wer_standalone.py
with open('backend/audit_wer_standalone.py', 'r', encoding='utf-8') as f:
    code = f.read()

start = code.find('raw_utterances = [')
end = code.find('corpus_records = []', start)
utterances_code = code[start:end]
namespace = {}
exec(utterances_code, namespace)
raw_utterances = namespace['raw_utterances']

print(f"Successfully loaded {len(raw_utterances)} raw utterances from standalone audit.")

# Let's inspect the detailed stats for each language
for lang, name in [('te', 'Telugu'), ('hi', 'Hindi'), ('en', 'English')]:
    print(f"\n{'='*20} {name.upper()} ({lang.upper()}) {'='*20}")
    # From 60-sample
    l_60 = wer_60['language_breakdown'][lang]
    cases_60 = [c for c in wer_60['detailed_test_cases'] if c['language'] == lang]
    print(f"[60-SAMPLE SET] Words: {l_60['total_reference_words']}, S: {l_60['raw_substitutions']}, D: {l_60['raw_deletions']}, I: {l_60['raw_insertions']}")
    print(f"  Raw WER: {l_60['raw_wer_pct']}%, Norm WER: {l_60['normalized_wer_pct']}%, CER: {l_60['cer_pct']}%, Word Acc: {l_60['word_accuracy_pct']}%")
    
    # Domains in 60-sample
    for dom in ['clean_speech', 'noisy_field', 'technical_terminology']:
        d_cases = [c for c in cases_60 if c['domain'] == dom]
        w = sum(c['reference_word_count'] for c in d_cases)
        raw_errs = sum(round(c['raw_wer_pct'] * c['reference_word_count'] / 100.0) for c in d_cases)
        norm_errs = sum(round(c['normalized_wer_pct'] * c['reference_word_count'] / 100.0) for c in d_cases)
        print(f"    - {dom} ({len(d_cases)} cases, {w} words): Raw WER = {raw_errs/w*100:.2f}%, Norm WER = {norm_errs/w*100:.2f}%")

    # From 45-sample
    l_45 = wer_45['by_language'][lang]
    u_45 = [u for u in raw_utterances if u['lang'] == lang]
    print(f"[45-AUDIO CORPUS] Audios: {len(u_45)}, Ref Words: {l_45['raw']['N']}")
    print(f"  Raw: S={l_45['raw']['S']}, D={l_45['raw']['D']}, I={l_45['raw']['I']}, Raw WER: {l_45['raw']['wer']}%")
    print(f"  Norm: S={l_45['norm']['S']}, D={l_45['norm']['D']}, I={l_45['norm']['I']}, Norm WER: {l_45['norm']['wer']}%")
    
    # Audio noise breakdown for this lang
    for n_type in ['Clean', 'Tractor Noise', 'Wind Noise', 'Market Noise']:
        n_u = [u for u in u_45 if u['noise'] == n_type]
        if n_u:
            print(f"    - Noise '{n_type}' ({len(n_u)} files):")
            for item in n_u:
                print(f"       * {item['id']} [{item['cat']}]: ref='{item['ref']}' -> hyp='{item['hyp']}'")
