import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
KT_FILE = BASE_DIR / "apps" / "farmer-android" / "app" / "src" / "main" / "java" / "com" / "bolkisan" / "farmer" / "data" / "local" / "KnowledgePrepopulator.kt"

with open(KT_FILE, "r", encoding="utf-8") as f:
    text = f.read()

pattern = re.compile(
    r'OfflineKnowledgeEntity\s*\(\s*'
    r'id\s*=\s*"([^"]+)",\s*'
    r'collectionId\s*=\s*"([^"]+)",\s*'
    r'crop\s*=\s*"([^"]+)",\s*'
    r'category\s*=\s*"([^"]+)",\s*'
    r'title\s*=\s*"([^"]+)",\s*'
    r'content\s*=\s*"([^"]+)",\s*'
    r'sourceCitation\s*=\s*"([^"]+)"',
    re.DOTALL
)

matches = pattern.findall(text)
for m in matches:
    eid, cid, crop, cat, title, content, src = m
    if crop in ["Cotton", "Rice / Paddy", "Tomato"]:
        print(f"[{crop}] {title}")
        # Search for chemicals mentioned
        chems = re.findall(r'([A-Z][a-z]+(?:\s+[A-Z][a-z]+|\s+\d+%\s+[A-Z]+)?)', content)
        # Check cross crop contamination
        if crop == "Cotton":
            if any(w in content for w in ["Tomato", "Early Blight", "Late Blight", "Rice Blast", "Sheath Blight"]):
                print(f"  [ALERT] Contamination in Cotton: {title}")
        elif crop == "Rice / Paddy":
            if any(w in content for w in ["Tomato", "Early Blight", "Late Blight", "Cotton", "Pink Bollworm"]):
                print(f"  [ALERT] Contamination in Rice: {title}")
        elif crop == "Tomato":
            if any(w in content for w in ["Cotton", "Pink Bollworm", "Rice Blast", "Sheath Blight", "BPH"]):
                print(f"  [ALERT] Contamination in Tomato: {title}")
