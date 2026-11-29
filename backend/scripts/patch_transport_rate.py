import os

path = os.path.join(os.path.dirname(__file__), "..", "app", "services", "smart_selling_service.py")
with open(path, "r", encoding="utf-8") as f:
    text = f.read()

target = "    def get_farmer_context("
insertion = """    def extract_transport_rate(self, query: str):
        if not query:
            return None
        import re
        q = query.lower()
        patterns = [
            r"(?:transport|freight|auto|lorry|tempo|vehicle|diesel)\\s*(?:cost|rate|fare|charge)?\\s*(?:is|of|@)?\\s*₹?\\s*(\\d+(?:\\.\\d+)?)\\s*(?:rs|rupees|inr|per|\\/)",
            r"(?:₹|rs\\.?|rupees)\\s*(\\d+(?:\\.\\d+)?)\\s*(?:per|\\/)?\\s*(?:km|kilometer|quintal|qtl)",
            r"(\\d+(?:\\.\\d+)?)\\s*(?:rs|rupees|₹)\\s*(?:per|\\/)?\\s*(?:km|kilometer|quintal)",
            r"(?:రవాణా|కిరాయి|లారీ|ఆటో)\\s*ఖర్చు\\s*(?:సుమారుగా)?\\s*(\\d+(?:\\.\\d+)?)\\s*(?:రూపాయలు|రూ)",
            r"(?:किराया|भाड़ा|परिवहन)\\s*(?:लगभग)?\\s*(\\d+(?:\\.\\d+)?)\\s*(?:रुपये|रु)",
        ]
        for pat in patterns:
            m = re.search(pat, q)
            if m:
                try:
                    val = float(m.group(1))
                    if 0.1 <= val <= 100.0:
                        return val
                except ValueError:
                    continue
        return None

    def get_farmer_context("""

if target in text:
    text = text.replace(target, insertion, 1)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    print("Successfully patched extract_transport_rate!")
else:
    print("Target not found.")
