import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
KT_FILE = BASE_DIR / "apps" / "farmer-android" / "app" / "src" / "main" / "java" / "com" / "bolkisan" / "farmer" / "data" / "local" / "KnowledgePrepopulator.kt"

with open(KT_FILE, "r", encoding="utf-8") as f:
    text = f.read()

for crop in ["Cotton", "Rice / Paddy", "Tomato"]:
    pattern = re.compile(
        r'OfflineKnowledgeEntity\s*\(\s*'
        r'id\s*=\s*"([^"]+)",\s*'
        r'collectionId\s*=\s*"([^"]+)",\s*'
        r'crop\s*=\s*"' + re.escape(crop) + r'",\s*'
        r'category\s*=\s*"([^"]+)",\s*'
        r'title\s*=\s*"([^"]+)",\s*'
        r'content\s*=\s*"([^"]+)",\s*'
        r'sourceCitation\s*=\s*"([^"]+)"',
        re.DOTALL
    )
    matches = pattern.findall(text)
    print(f"\n=================== Crop: {crop} ({len(matches)} entities) ===================")
    for m in matches:
        eid, cid, cat, title, content, src = m
        print(f"  [{cat}] {title}")
        print(f"    Source: {src}")
        print(f"    Preview: {content[:120]}...")
