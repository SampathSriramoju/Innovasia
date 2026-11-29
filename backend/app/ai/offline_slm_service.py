"""
Bol Kisan - Offline Small Language Model (SLM) & On-Device AI Service.
Provides prompt construction, response formatting, and grounding validation for
on-device SLMs (e.g. Qwen3-0.6B dynamic INT4 LiteRT-LM) and deterministic offline knowledge engines.

Ethos:
- Short, direct, simple, numbered actionable advice (1., 2., 3.)
- Zero fluffy introductions ("Certainly! Here is...", "As an agricultural assistant...")
- Simple, everyday words suitable for rural farmers (no academic or Latin jargon)
- Preserve all critical chemical safety guidelines, knapsack dilution, and PHI (CIBRC compliance)
- State uncertainty clearly when information is missing or unverified instead of guessing
- Seamless fluency in Telugu (తెలుగు), Hindi (हिन्दी), and English
"""

import re
from typing import Dict, List, Optional, Any

class OfflineSLMService:
    """
    Offline SLM Prompt Engineering and Response Formatter for Bol Kisan.
    """

    LATIN_NAME_REPLACEMENTS = [
        (re.compile(r"\bPectinophora gossypiella\b", re.I), "గులాబీ రంగు పురుగు (Pink Bollworm)", "गुलाबी सुंडी (Pink Bollworm)", "Pink Bollworm"),
        (re.compile(r"\bHelicoverpa armigera\b", re.I), "శనగపచ్చ పురుగు (Gram Pod Borer)", "फली छेदक सुंडी (Gram Pod Borer)", "Gram Pod Borer"),
        (re.compile(r"\bSpodoptera litura\b", re.I), "లద్దె పురుగు (Tobacco Caterpillar)", "तंबाकू की इल्ली", "Tobacco Caterpillar"),
        (re.compile(r"\bSpodoptera frugiperda\b", re.I), "కత్తెర పురుగు (Fall Armyworm)", "फॉल आर्मीवॉर्म", "Fall Armyworm"),
        (re.compile(r"\bBemisia tabaci\b", re.I), "తెల్లదోమ (Whitefly)", "सफेद मक्खी (Whitefly)", "Whitefly"),
        (re.compile(r"\bScirtothrips dorsalis\b", re.I), "తామర పురుగులు (Thrips)", "थ्रिप्स (Thrips)", "Thrips"),
        (re.compile(r"\bNilaparvata lugens\b", re.I), "సుడి దోమ (BPH)", "भूरा माहू (BPH)", "Brown Planthopper (BPH)"),
        (re.compile(r"\bAmrasca (?:biguttula|devastans)\b", re.I), "పచ్చదోమ (Jassids)", "हरा तेला (Jassids)", "Jassids / Leafhoppers"),
        (re.compile(r"\bAphis (?:gossypii|craccivora)\b", re.I), "పేనుబంక (Aphids)", "माहू (Aphids)", "Aphids"),
        (re.compile(r"\bTetranychus urticae\b", re.I), "ఎర్ర నల్లి (Red Spider Mite)", "लाल मकड़ी", "Red Spider Mite"),
        (re.compile(r"\bPolyphagotarsonemus latus\b", re.I), "పసుపు నల్లి (Yellow Mite)", "पीली मकड़ी", "Yellow Mite"),
        (re.compile(r"\bPyricularia oryzae\b", re.I), "అగ్గితెగులు (Blast Disease)", "झुलसा रोग (Blast)", "Blast disease"),
        (re.compile(r"\bAlternaria solani\b", re.I), "ముందస్తు ఆకుమచ్చ శిలీంధ్రం (Early Blight)", "अगेती झुलसा कवक (Early Blight)", "Early Blight"),
        (re.compile(r"\bPhytophthora infestans\b", re.I), "ఆలస్యపు ఆకుమచ్చ శిలీంధ్రం (Late Blight)", "पछेती झुलसा कवक (Late Blight)", "Late Blight"),
        (re.compile(r"\bXanthomonas oryzae\b", re.I), "బాక్టీరియా ఆకు ఎండు తెగులు (BLB)", "जीवाणु पत्ती झुलसा (BLB)", "Bacterial Leaf Blight"),
        (re.compile(r"\bFusarium oxysporum\b", re.I), "ఎండు తెగులు (Fusarium Wilt)", "उकठा रोग (Fusarium Wilt)", "Fusarium Wilt"),
        (re.compile(r"\bRhizoctonia solani\b", re.I), "మట్ట కుళ్ళు తెగులు (Sheath Blight)", "शीथ ब्लाइट", "Sheath Blight"),
        (re.compile(r"\bCicer arietinum\b", re.I), "శనగ", "चना", "Chickpea / Bengal Gram"),
        (re.compile(r"\bGossypium hirsutum\b", re.I), "పత్తి", "कपास", "Cotton"),
        (re.compile(r"\bOryza sativa\b", re.I), "వరి", "धान", "Paddy / Rice"),
        (re.compile(r"\bCapsicum annuum\b", re.I), "మిరప", "मिर्च", "Chilli"),
        (re.compile(r"\bSolanum lycopersicum\b", re.I), "టమోటా", "टमाटर", "Tomato"),
    ]

    def replace_latin_names(self, text: str, language: str = "te") -> str:
        res = text
        for pat, te_name, hi_name, en_name in self.LATIN_NAME_REPLACEMENTS:
            replacement = hi_name if language == "hi" else (en_name if language == "en" else te_name)
            res = pat.sub(replacement, res)
        return res

    def clean_academic_jargon(self, text: str, language: str = "te") -> str:
        res = text
        res = re.sub(r"\b(?:Crop & Practices|Crop & Disease|Crop & Pest):?\s*", "", res, flags=re.I)
        res = re.sub(r"\bCollection ID:\s*KB\d+\b", "", res, flags=re.I)

        # ETL
        etl_map = {
            "hi": "आर्थिक नुकसान सीमा (ETL): ",
            "en": "Action threshold (ETL): ",
            "te": "పురుగు ఉధృతి పరిమితి (నష్ట స్థాయి): "
        }
        res = re.sub(r"\b(?:ETL పరిమితి|Economic Threshold Level \(ETL\)|Economic Threshold Level|ETL):\s*", etl_map.get(language, etl_map["te"]), res, flags=re.I)

        # DAS
        das_map = {"hi": "दिनों बाद", "en": "days after sowing", "te": "విత్తిన రోజుల తర్వాత"}
        res = re.sub(r"\bDAS\b", das_map.get(language, das_map["te"]), res, flags=re.I)

        # PHI
        phi_map = {
            "hi": "कटाई पूर्व प्रतीक्षा अवधि (PHI): ",
            "en": "Pre-harvest safety wait (PHI): ",
            "te": "కోతకు ముందు వేచి ఉండే కాలం (PHI): "
        }
        res = re.sub(r"\b(?:Pre-Harvest Interval \(PHI\)|Pre-Harvest Interval|PHI|వేచి ఉండే కాలం \(PHI\)|వేచి ఉండే కాలం):\s*", phi_map.get(language, phi_map["te"]), res, flags=re.I)
        return res.strip()

    def clean_slm_response(self, text: str) -> str:
        """
        Cleans on-device SLM output: removes <think> tags, markdown code blocks,
        and conversational filler fluff.
        """
        if not text:
            return ""
        # Strip <think> reasoning blocks
        cleaned = re.sub(r"<think>[\s\S]*?</think>", "", text)
        cleaned = re.sub(r"<think>[\s\S]*$", "", cleaned)
        cleaned = re.sub(r"<\|.*?\|>", "", cleaned)
        cleaned = re.sub(r"```(?:[a-zA-Z0-9_-]+)?", "", cleaned)
        cleaned = cleaned.replace("```", "")
        # Strip fluffy opening sentences
        cleaned = re.sub(
            r"^(?:Certainly!|Sure!|As an AI agricultural assistant,?|As an agricultural assistant,?|Here is the (?:information|recommendation|advice):?|ఖచ్చితంగా!|వ్యవసాయ సహాయకుడిగా,?|నమస్కారం రైతు సోదరులారా,?|ज़रूर!|कृषि सहायक के रूप में,?|नमस्ते किसान भाई,?)\s*",
            "",
            cleaned,
            flags=re.IGNORECASE
        )
        cleaned = re.sub(r"\[(?:'|\")?[^\]]*(?:'|\")?\]", "", cleaned)
        cleaned = re.sub(r"(?m)^\s*(?:ఆధారం|మూలం|स्रोत|Source|Citation|ఆధారాలు)\s*:.*$", "", cleaned)
        cleaned = re.sub(r"[ \t]+", " ", cleaned)
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
        return cleaned.strip()

    def build_grounded_prompt(self, query: str, context_text: str, language: str = "te") -> str:
        """
        Builds concise, strictly-grounded on-device SLM prompt.
        Enforces:
        - 3 to 5 clear, numbered actionable steps (1., 2., 3.)
        - No greetings, no fluffy intros
        - Simple everyday words, no academic Latin
        - Accurate 15L knapsack pump dilution and CIBRC safety
        - Clear statement of uncertainty when information is missing
        """
        compact_ctx = context_text[:800] + "..." if len(context_text) > 800 else context_text

        if language == "te":
            rules = (
                "భాష: స్పష్టమైన, సరళమైన, నిత్యజీవిత తెలుగు (తెలుగు).\n"
                "నియమాలు:\n"
                "1. ఎటువంటి పరిచయ వాక్యాలు లేకుండా నేరుగా సమాధానంతో ప్రారంభించండి.\n"
                "2. సమాధానం కేవలం 3 నుండి 5 స్పష్టమైన, సంఖ్యలతో కూడిన ఆచరణాత్మక అంశాలలో (1., 2., 3.) మాత్రమే ఉండాలి.\n"
                "3. శాస్త్రీయ లాటిన్ పేర్లు వాడవద్దు. రైతులకు తెలిసిన సాధారణ పేర్లు మాత్రమే వాడండి.\n"
                "4. రసాయన మందుల మోతాదును ఎకరానికి చెప్పడంతో పాటు సాధారణ 15 లీటర్ల చేతి పంపుకు ఎంత కలపాలో స్పష్టంగా చెప్పండి.\n"
                "5. సమాచారం నిర్ధారణ కాకపోతే లేదా ఆధారాల్లో లేకపోతే, అంచనాతో చెప్పకుండా ఖచ్చితమైన సమాచారం లేదని స్పష్టంగా తెలిపి వ్యవసాయ అధికారిని సంప్రదించమని సూచించండి."
            )
        elif language == "hi":
            rules = (
                "भाषा: सरल, व्यावहारिक और स्पष्ट ग्रामीण हिन्दी (हिन्दी)।\n"
                "सख्त नियम:\n"
                "1. बिना किसी भूमिका के सीधे मुख्य कार्रवाई से उत्तर शुरू करें।\n"
                "2. उत्तर केवल 3 से 5 स्पष्ट क्रमांकित व्यावहारिक चरणों (1., 2., 3.) में रखें।\n"
                "3. वैज्ञानिक लैटिन नाम बिल्कुल न लिखें; आम बोलचाल के नाम ही लिखें।\n"
                "4. रासायनिक दवा बताते समय 15 लीटर वाले नैपसैक पंप के हिसाब से सटीक मात्रा जरूर बताएं।\n"
                "5. यदि जानकारी रिकॉर्ड में नहीं है या अनिश्चित है, तो अनुमान न लगाएं। स्पष्ट कहें कि विवरण उपलब्ध नहीं है और कृषि अधिकारी से परामर्श लें।"
            )
        else:
            rules = (
                "Language: Simple, practical English for Indian farmers.\n"
                "Strict Rules:\n"
                "1. Start immediately with the action. No introductory filler or polite pleasantries.\n"
                "2. Strictly organize advice into 3 to 5 clear numbered actionable steps (1., 2., 3.).\n"
                "3. Never use raw Latin binomials. Use common Indian crop/pest names.\n"
                "4. Include exact knapsack pump dosage per standard 15-litre tank alongside acre rates.\n"
                "5. If information is uncertain or outside verified ICAR context, state uncertainty clearly instead of guessing."
            )

        return (
            f"You are BOL KISAN, the on-device AI Agricultural Specialist for Indian farmers.\n"
            f"Your mission: Provide short, direct, simple, numbered actionable advice strictly adhering to ICAR & CIBRC standards.\n\n"
            f"{rules}\n\n"
            f"### VERIFIED AGRICULTURAL CONTEXT (Ground Truth):\n"
            f"{compact_ctx}\n\n"
            f"### FARMER QUESTION:\n"
            f"{query}\n\n"
            f"Respond directly with clear numbered actionable steps (1., 2., 3.). No greetings or fluff."
        )

    def format_offline_advisory(
        self,
        raw_text: str,
        crop: str = "",
        language: str = "te",
        source_citation: str = ""
    ) -> str:
        """
        Transforms raw knowledge chunks into concise, numbered, simple farmer-facing advice.
        """
        if not raw_text:
            return ""

        text = self.replace_latin_names(raw_text, language)
        text = self.clean_academic_jargon(text, language)
        text = self.clean_slm_response(text)

        # Split into actionable sentences and format as numbered steps
        raw_sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if len(s.strip()) > 8]
        numbered_steps = []
        step_num = 1
        for sent in raw_sentences[:5]:
            clean_s = re.sub(r"^\d+[\).\s-]*", "", sent).strip()
            if clean_s:
                numbered_steps.append(f"{step_num}. {clean_s}")
                step_num += 1

        if not numbered_steps:
            numbered_steps.append(f"1. {text}")

        steps_body = "\n".join(numbered_steps)

        # Citation attribution
        if source_citation:
            if language == "te":
                cite_box = f"📚 ప్రామాణిక సమాచార మూలం: {source_citation}"
            elif language == "hi":
                cite_box = f"📚 प्रामाणिक कृषि संदर्भ: {source_citation}"
            else:
                cite_box = f"📚 Source Citation: {source_citation}"
            return f"{steps_body}\n\n{cite_box}"

        return steps_body


offline_slm_service = OfflineSLMService()
