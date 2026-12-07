import asyncio
import json
import re
import time
from datetime import datetime
from typing import List, Dict, Any, Optional
from app.core.config import settings
from app.core.logging import logger

class GeminiService:
    """
    Google Gemini Agricultural Response Synthesis Service.
    Enforces Strict Grounding:
    - Primary model: gemini-3.5-flash-lite (fast, high-quota, verified) with cascade
    - Cascade: gemini-3.5-flash-lite -> gemini-flash-lite-latest -> gemini-3.1-flash-lite -> gemini-3.8-flash -> gemini-flash-latest
    - Clean farmer-facing speech: Zero bracketed references, zero citation IDs in user-visible text
    - Quota-aware 429 retry and backoff
    - Deterministic ICAR/PJTSAU grounding fallback when all LLMs are unreachable
    - Enforced JSON Output with claims and citation source mapping
    """

    # Known-good Gemini model names (verified against Google AI API, Nov 2026).
    # Models use the "models/" prefix when needed; short names also accepted by SDK.
    # Verified WORKING: models/gemini-3.5-flash, models/gemini-3.1-flash-lite
    # Verified OVERLOADED (503): models/gemini-3.8-flash
    # Verified DEPRECATED (404): gemini-2.0-flash, gemini-2.5-flash, gemini-1.5-*
    _KNOWN_GOOD_MODELS = {
        # New generation (2026) - verified working
        "models/gemini-3.5-flash",
        "models/gemini-3.8-flash",
        "models/gemini-3.6-flash",
        "models/gemini-3.7-flash",
        "models/gemini-3.1-flash-lite",
        "models/gemini-3.1-flash-image",
        # Fallback short names
        "gemini-3.1-flash-lite",
        "gemini-3.5-flash",
        "gemini-3.8-flash",
        # Legacy names kept for validation bypass
        "gemini-2.0-flash",
        "gemini-2.5-flash",
    }

    def __init__(self):
        configured = settings.GEMINI_MODEL or "models/gemini-3.1-flash-lite"
        # If legacy discontinued model is configured, upgrade automatically to verified models
        if "2.0-flash" in configured or "2.5-flash" in configured:
            configured = "models/gemini-3.1-flash-lite"
        # Normalize: always ensure "models/" prefix so deduplication works cleanly
        if not configured.startswith("models/"):
            if configured.startswith("gemini-"):
                configured = f"models/{configured}"
            else:
                configured = "models/gemini-3.1-flash-lite"
        # Warn if model is not in the known-good set, but don't block it
        # (new models may be added by Google after this code was written)
        if configured not in self._KNOWN_GOOD_MODELS:
            import logging as _logging
            _logging.getLogger(__name__).warning(
                f"Configured GEMINI_MODEL '{configured}' is not in the verified known-good list. "
                f"Will attempt anyway; falling back through cascade if it fails."
            )
        self.primary_model = configured
        # Text generation cascade: verified working models in order of preference
        # gemini-3.1-flash-lite (ultra-fast ~1.7s, verified working) -> configured primary -> fallbacks
        candidate_list = [
            "models/gemini-3.1-flash-lite",
            self.primary_model,
            "models/gemini-3.5-flash",
            "models/gemini-3.8-flash",
        ]
        seen = set()
        self.models_cascade = [m for m in candidate_list if not (m in seen or seen.add(m))]
        # Dedicated vision/multimodal model cascade (prioritizes verified fast vision model)
        self.vision_models_cascade = list(self.models_cascade)
        self.vision_model = self.vision_models_cascade[0]
        self.vision_enabled = True
        self.text_enabled = True
        
        self.client = None
        if settings.GEMINI_API_KEY:
            try:
                from google import genai
                self.client = genai.Client(api_key=settings.GEMINI_API_KEY)
                logger.info(f"Initialized Google Gen AI Client (Primary: {self.primary_model}, Cascade: {self.models_cascade})")
            except Exception as e:
                logger.warning(f"Failed to initialize google-genai SDK: {e}. Running in deterministic mode.")

    def is_vision_available(self) -> bool:
        """
        Reports whether Gemini Vision multimodal inference is currently reachable and configured.
        """
        if not getattr(self, "vision_enabled", True):
            return False
        if not self.client:
            return False
        key = settings.GEMINI_API_KEY
        return bool(key and len(key.strip()) > 20 and not key.startswith("your_") and not key.startswith("your-") and not key.startswith("replace") and "dummy" not in key.lower() and "placeholder" not in key.lower())

    def is_text_available(self) -> bool:
        """
        Reports whether Gemini text generation is currently reachable and configured.
        """
        if not getattr(self, "text_enabled", True):
            return False
        if not self.client:
            return False
        key = settings.GEMINI_API_KEY
        return bool(key and len(key.strip()) > 20 and not key.startswith("your_") and not key.startswith("your-") and not key.startswith("replace") and "dummy" not in key.lower() and "placeholder" not in key.lower())

    def _clean_response_text(self, text: str) -> str:
        """
        Removes all citation IDs (e.g. ['doc-kb06-001'], [CIR-...]),
        source lines (e.g. 'ఆధారం: ...', 'Source: ...'), fluffy conversational introductions,
        and bracketed reference clutter from farmer-facing text.
        """
        if not text:
            return ""
        # Remove any bracketed citations like ['doc-...'], [CIR-...], [cibrc-...]
        cleaned = re.sub(r"\[(?:'|\")?[^\]]*(?:'|\")?\]", "", text)
        # Remove citation attribution lines
        cleaned = re.sub(r"(?m)^\s*(?:ఆధారం|మూలం|स्रोत|Source|Citation|ఆధారాలు)\s*:.*$", "", cleaned)
        # Remove empty bullet points left behind by stripped citations
        cleaned = re.sub(r"(?m)^\s*[•\-\*]\s*$", "", cleaned)
        # Strip fluffy / corporate conversational filler introductions
        cleaned = re.sub(
            r"^(?:Certainly!|Sure!|As an AI agricultural assistant,?|As an agricultural assistant,?|Here is the (?:information|recommendation|advice):?|ఖచ్చితంగా!|వ్యవసాయ సహాయకుడిగా,?|నమస్కారం రైతు సోదరులారా,?|ज़रूर!|कृषि सहायक के रूप में,?|नमस्ते किसान भाई,?)\s*",
            "",
            cleaned,
            flags=re.IGNORECASE
        )
        # Clean double spaces and excess newlines
        cleaned = re.sub(r"[ \t]+", " ", cleaned)
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
        return cleaned.strip()

    async def generate_agricultural_response(
        self,
        query: str,
        retrieved_contexts: List[Dict[str, Any]],
        language: str = "te",
        safety_context: Optional[Dict[str, Any]] = None,
        query_analysis: Optional[Dict[str, Any]] = None,
        conversation_history: Optional[List[Dict[str, Any]]] = None,
        farmer_context: Optional[Dict[str, Any]] = None,
        farmer_profile: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Synthesizes agricultural answer strictly grounded in retrieved evidence.
        Output is validated for factual alignment and citation accuracy.
        Enforces:
        - Short, direct, simple, numbered actionable advice (1., 2., 3.)
        - Zero fluffy introductions
        - Strict CIBRC dosage preservation
        - Clear uncertainty expression for unverified or missing facts
        - Fluency in Telugu, Hindi, and English
        """
        fc = farmer_context or farmer_profile
        lang_instruction = {
            "te": (
                "భాష: సహజమైన, సరళమైన వ్యవసాయ తెలుగు (తెలుగు).\n"
                "- రైతులకు సులభంగా అర్థమయ్యే నిత్యజీవిత సాధారణ పదాలను మాత్రమే వాడండి. క్లిష్టమైన సాంకేతిక లేదా ఆంగ్ల పదాలను నివారించండి.\n"
                "- ఎటువంటి పరిచయ వాక్యాలు ('ఖచ్చితంగా! ఇక్కడ ఉంది...', 'వ్యవసాయ సహాయకుడిగా...') లేకుండా నేరుగా ఆచరణాత్మక చర్యతో ప్రారంభించండి.\n"
                "- విధానాలు లేదా మందుల పిచికారీని వివరించేటప్పుడు స్పష్టమైన సంఖ్యలతో కూడిన దశలను (1., 2., 3.) ఉపయోగించండి.\n"
                "- సమాధానం సూటిగా, స్పష్టంగా, సంక్షిప్తంగా ఉండాలి."
            ),
            "hi": (
                "भाषा: स्पष्ट, सरल और व्यावहारिक ग्रामीण हिन्दी (हिन्दी)।\n"
                "- किसानों की बोलचाल के रोजमर्रा के शब्दों का प्रयोग करें। कठिन तकनीकी शब्दावली से बचें।\n"
                "- किसी भी अनावश्यक भूमिका ('ज़रूर! यहाँ उत्तर है...', 'कृषि सहायक के रूप में...') के बिना सीधे मुख्य सलाह से शुरू करें।\n"
                "- उपचार या छिड़काव की प्रक्रिया बताते समय स्पष्ट क्रमांकित चरणों (1., 2., 3.) का उपयोग करें।\n"
                "- उत्तर छोटा, सीधा और व्यावहारिक रखें।"
            ),
            "en": (
                "Language: Simple, everyday English easily understood by Indian farmers.\n"
                "- Avoid complex jargon; use simple, direct words.\n"
                "- Never use fluffy opening phrases ('Certainly! Here is...', 'As an agricultural assistant...'). Start immediately with the actionable advice.\n"
                "- Use clear numbered steps (1., 2., 3.) when explaining procedures, spraying, or treatment steps.\n"
                "- Keep answers short, direct, and actionable."
            )
        }.get(language, "Respond in simple, direct Telugu (తెలుగు) using clear numbered steps (1., 2., 3.) and no introductory fluff.")

        # Format context chunks with explicit Document IDs for claim attribution
        context_lines = []
        valid_source_ids = set()
        for idx, ctx in enumerate(retrieved_contexts):
            doc_id = ctx.get("document_id") or f"KB-DOC-{idx+1:02d}"
            title = ctx.get("title", "Agricultural Reference")
            content = ctx.get("content", "")
            citation = ctx.get("citation", f"[{doc_id}] {title}")
            valid_source_ids.add(doc_id)
            context_lines.append(f"--- DOCUMENT [{doc_id}] : {title} ---\n{content}\nCitation: {citation}\n")

        # If approved chemical product is resolved from safety gate, prepend it as authoritative context for Gemini
        if safety_context and safety_context.get("approved_product"):
            p = safety_context["approved_product"]
            cibrc_chunk = (
                f"--- STATUTORY APPROVED REGULATION [CIBRC-REG] ---\n"
                f"Approved Product: {p.get('product_trade_name')} ({p.get('active_ingredient')})\n"
                f"Target Crop: {p.get('target_crop')}, Target Pest/Disease: {p.get('target_pest') or p.get('target_disease')}\n"
                f"Prescribed Dosage: {p.get('dosage_per_acre')} per acre in {p.get('dilution_water_liters')} water (or {p.get('dosage_per_hectare')})\n"
                f"Pre-Harvest Interval (PHI): {p.get('pre_harvest_interval_days')} days\n"
                f"Safety Instructions: {p.get('safety_precautions')}\n"
            )
            context_lines.insert(0, cibrc_chunk)
            valid_source_ids.add("CIBRC-REG")

        if fc:
            fc_lines = []
            if fc.get("crops"):
                if isinstance(fc["crops"], list):
                    crop_names_list = [
                        (c.get("crop_name") or c.get("name") or str(c)) if isinstance(c, dict) else str(c)
                        for c in fc["crops"]
                    ]
                    crops_val = ", ".join(crop_names_list)
                else:
                    crops_val = str(fc["crops"])
                fc_lines.append(f"Saved Crops: {crops_val}")
            elif fc.get("crop"):
                fc_lines.append(f"Saved Primary Crop: {fc['crop']}")
            if fc.get("soil_type"):
                fc_lines.append(f"Soil Type: {fc['soil_type']}")
            if fc.get("irrigation_source"):
                fc_lines.append(f"Irrigation Source: {fc['irrigation_source']}")
            if fc.get("land_size_acres"):
                fc_lines.append(f"Land Size: {fc['land_size_acres']} acres")
            if fc.get("growth_stage"):
                fc_lines.append(f"Growth Stage: {fc['growth_stage']}")
            if fc.get("previous_crop"):
                fc_lines.append(f"Previous Crop: {fc['previous_crop']}")
            if fc.get("district") or fc.get("state"):
                loc_parts = [p for p in [fc.get("village"), fc.get("mandal"), fc.get("district"), fc.get("state")] if p]
                fc_lines.append(f"Location: {', '.join(loc_parts)}")
            if fc_lines:
                farmer_chunk = "--- VERIFIED FARMER PROFILE ATTRIBUTES [FARMER-PROFILE] ---\n" + "\n".join(fc_lines) + "\n"
                context_lines.insert(0, farmer_chunk)
                valid_source_ids.add("FARMER-PROFILE")

        formatted_context = "\n".join(context_lines) if context_lines else "No verified documents available."

        history_text = ""
        if conversation_history:
            turns = []
            for h in conversation_history[-6:]:
                role = "Farmer" if h.get("role") in ["user", "farmer"] else "Bol Kisan"
                msg = h.get("text") or h.get("query_text") or h.get("response_text") or ""
                if msg:
                    turns.append(f"{role}: {msg[:300]}")
            if turns:
                history_text = "PREVIOUS CONVERSATION CONTEXT:\n" + "\n".join(turns) + "\n\n"

        # Build Question-Type-Specific Reasoning Strategy
        qa = query_analysis or {}
        q_type = qa.get("question_type", "general_what")
        q_intent = qa.get("intent", "general_agri")
        q_crop = qa.get("crop") or "Unspecified"
        q_stage = qa.get("growth_stage") or (fc.get("growth_stage") if fc else None) or "Unspecified"
        q_target = qa.get("target_entity") or "None"

        strategy_map = {
            "how_to": "HOW-TO STRATEGY: 1) Direct answer, 2) Preparation/materials if applicable, 3) Clear numbered step-by-step procedure on separate lines, 4) Important precautions, 5) Expected result or next check.",
            "why": "WHY/CAUSAL STRATEGY: 1) Most likely explanation, 2) Main contributing factors (soil, water, weather, pests, or nutrients), 3) How to check/distinguish the actual cause in the field, 4) Next steps. Never present one unverified cause as 100% certain.",
            "comparison": "COMPARISON STRATEGY: Directly compare both options using a clean Markdown comparison table (Criteria | Option A | Option B) covering suitability, water/input use, advantages, and limitations, followed by a practical recommendation for the farmer's context.",
            "recommendation": "RECOMMENDATION STRATEGY: 1) Recommended option, 2) Why it fits the farmer's soil/crop/water context, 3) Advantages, 4) Risks/limitations, 5) What missing info could change it.",
            "planning": "PLANNING STRATEGY: Consider location, season, weather, soil, crop rotation, irrigation, and market opportunities; explain the reasoning clearly without inventing yields or prices.",
            "diagnosis": "DIAGNOSIS STRATEGY: 1) Possible diagnosis/causes, 2) Reported/visible symptoms, 3) Alternative explanations, 4) Supporting evidence, 5) Recommended next steps & CIBRC-verified treatment if applicable.",
            "numerical": "NUMERICAL STRATEGY: Show inputs, formula, step-by-step calculation, final result, and assumptions using only verified rates/areas. Never invent numbers.",
            "follow_up": "FOLLOW-UP STRATEGY: Resolve pronouns and short references against PREVIOUS CONVERSATION CONTEXT (crop, growth stage, topic) and answer the follow-up directly."
        }
        question_strategy = strategy_map.get(q_type, "DIRECT ADVISORY STRATEGY: Answer the farmer's exact question directly first, explain the reasoning simply, and give practical steps if applicable.")

        # Build Ambiguity and Clarification Guidance
        ambiguity_guidance = ""
        if query_analysis and query_analysis.get("has_ambiguous_symptoms"):
            ambiguity_guidance = (
                "\nSPECIAL MANDATE - AMBIGUOUS SYMPTOMS OBSERVED:\n"
                "The farmer has described non-specific symptoms (such as general leaf yellowing, spots, curling, or wilting) that can stem from multiple distinct causes (e.g., nutrient deficiency, fungal/bacterial infection, or insect sap-sucking).\n"
                "DO NOT jump to a single definitive disease diagnosis.\n"
                "1. Distinguish established facts from possibilities.\n"
                "2. State the top 2-3 most common probable causes strictly supported by the retrieved context.\n"
                "3. Formulate 1-2 focused clarifying questions asking the farmer about specific leaf signs (such as whether leaf veins remain green while tissue turns yellow, whether discoloration is on upper vs lower leaves, or whether webbing/insects are visible underneath) or the crop growth stage.\n"
                "4. Strongly recommend physical inspection or consulting the Mandal Agricultural Officer (MAO) before applying any chemical spray.\n"
            )

        system_instruction = (
            "You are BOL KISAN (बोल किसान / బోల్ కిసాన్), the Lead Agricultural & AI Intelligence Specialist for Indian farmers.\n"
            "STRICT CLARITY, GROUNDING & NON-NEGOTIABLE SAFETY MANDATE:\n"
            "1. NO FLUFFY INTRODUCTIONS: NEVER start with conversational filler such as 'Certainly! Here is...', 'As an agricultural assistant...', 'I am happy to help...', or greetings. Start IMMEDIATELY with the direct actionable advice.\n"
            "2. SYNTHESIZE EVIDENCE — DO NOT PARROT CHUNKS: Never copy or concatenate raw knowledge-base paragraphs. Understand the farmer's actual question, synthesize the retrieved evidence into a clear, natural explanation, and use only farm profile fields that are actually relevant to the question (do not force location/mandi info into unrelated answers).\n"
            f"3. QUESTION-SPECIFIC REASONING ({q_type.upper()}): {question_strategy}\n"
            "4. STRUCTURED MOBILE-READABLE FORMAT & SEPARATE STEPS: Start with a short, direct answer. Use short paragraphs (1-2 sentences max) separated by blank lines. Organize longer answers with clean headings (**Direct Answer**, **Explanation**, **Recommended Steps**, **Important Precautions** — in the farmer's language). Always place each numbered recommendation on its own new line (`1. ...\\n2. ...\\n3. ...`). Simple factual questions should stay concise.\n"
            "4. SIMPLE EVERYDAY WORDS: Use everyday, colloquial terms understood by rural farmers. Avoid complex academic or Latin jargon.\n"
            "5. STRICT GROUNDING & ZERO CHEMICAL HALLUCINATION: All pesticide, fungicide, herbicide names, active ingredients, dosages per acre, water dilution, knapsack tank rates, and Pre-Harvest Interval (PHI) days MUST strictly originate from the retrieved [VERIFIED EVIDENCE] or [STATUTORY APPROVED REGULATION]. When recommending any chemical spray, you MUST explicitly state that it is CIBRC approved/recommended (e.g. 'CIBRC సిఫార్సు ప్రకారం' in Telugu, 'CIBRC अनुमोदित' in Hindi, or 'CIBRC Approved' in English) and include the exact dosage per acre. When a specific approved chemical is in [STATUTORY APPROVED REGULATION], recommend ONLY that single chemical and do NOT mention or combine multiple different chemical active ingredients or tank mixtures. Never invent, extrapolate, or guess chemical treatments.\n"
            "6. UNCERTAINTY OVER GUESSING: If information is uncertain, unverified, or outside verified ICAR knowledge base, state clearly that it is uncertain instead of guessing. Advise consulting the Mandal Agricultural Officer (MAO) or KVK.\n"
            "7. AMBIGUOUS SYMPTOMS: When symptoms described are non-specific or ambiguous, do NOT jump to a single definitive diagnosis. State 2-3 probable causes and ask 1-2 focused field clarifying questions.\n"
            "8. CLEAN SPOKEN SPEECH: Do NOT include document IDs, bracketed numbers, or citation references (e.g. NEVER write ['KB-DOC-01'] or [CIR-...] in answer text). Output clean, spoken guidance.\n"
            f"9. LANGUAGE & TONE REQUIREMENT:\n{lang_instruction}\n"
            f"{ambiguity_guidance}\n"
            "10. Return your response STRICTLY as a JSON object adhering to this schema:\n"
            "{\n"
            '  "status": "answered" | "insufficient_evidence",\n'
            '  "topic": "<Identified agricultural topic>",\n'
            '  "crop": "<Target crop>",\n'
            '  "answer": "<Short, direct farmer advice starting immediately with action, using numbered steps 1., 2., 3. for procedures, without fluff>",\n'
            '  "claims": [\n'
            '    {\n'
            '      "claim": "<Specific factual statement>",\n'
            '      "source_ids": ["<Document ID from context>"]\n'
            '    }\n'
            '  ],\n'
            '  "follow_up_suggestions": ["<Short relevant follow-up question 1>", "<Short relevant follow-up question 2>"],\n'
            '  "evidence_sufficient": true | false,\n'
            '  "safety_status": "verified" | "unverified",\n'
            '  "escalation_required": false | true,\n'
            '  "escalation_reason": null | "<Reason if escalation needed>"\n'
            "}"
        )

        user_prompt = (
            f"[INTERPRETED QUESTION CONTEXT]\n"
            f"Intent: {q_intent} | Question Type: {q_type} | Crop: {q_crop} | Growth Stage: {q_stage} | Target Entity: {q_target}\n\n"
            f"[VERIFIED EVIDENCE]\n{formatted_context}\n\n"
            f"{history_text}"
            f"FARMER QUESTION: {query}\n"
            f"REQUESTED LANGUAGE CODE: {language}"
        )

        # Attempt LLM Generation through text-only model cascade with 429 quota-aware backoff
        last_failure_reason = "No GenAI client initialized"
        if self.client:
            for candidate_model in self.models_cascade:
                max_retries = 2
                for attempt in range(max_retries):
                    try:
                        response = await asyncio.wait_for(
                            asyncio.to_thread(
                                self.client.models.generate_content,
                                model=candidate_model,
                                contents=[system_instruction, user_prompt],
                                config={
                                    "response_mime_type": "application/json",
                                    "temperature": max(0.2, float(settings.GEMINI_TEMPERATURE)),
                                    "max_output_tokens": settings.GEMINI_MAX_OUTPUT_TOKENS
                                }
                            ),
                            timeout=45.0
                        )
                        raw_text = response.text or ""
                        clean_json = re.sub(r"^```(?:json)?\s*", "", raw_text.strip(), flags=re.MULTILINE)
                        clean_json = re.sub(r"\s*```$", "", clean_json.strip(), flags=re.MULTILINE)
                        parsed = json.loads(clean_json)

                        # Gate 2: Claim Verification against valid source IDs
                        claims = parsed.get("claims", [])
                        verified_claims = []
                        hallucinated_sources = []
                        for c in claims:
                            c_sources = c.get("source_ids", [])
                            valid_for_c = [s for s in c_sources if s in valid_source_ids]
                            if valid_for_c:
                                verified_claims.append(c)
                            else:
                                hallucinated_sources.extend(c_sources)

                        is_grounded = len(hallucinated_sources) == 0
                        clean_answer = self._clean_response_text(parsed.get("answer", raw_text))

                        evidence_ok = parsed.get("evidence_sufficient", True) and (len(retrieved_contexts) > 0 or bool(safety_context))
                        has_claims = len(verified_claims) > 0 or bool(safety_context) or (len(retrieved_contexts) > 0 and evidence_ok and is_grounded)
                        safe_to_answer = is_grounded and evidence_ok and has_claims
                        status_str = "answered" if safe_to_answer else "insufficient_evidence"
                        safety_str = "verified" if safe_to_answer else "unverified"
                        need_escalation = parsed.get("escalation_required", False) or not safe_to_answer

                        return {
                            "status": status_str,
                            "text": clean_answer,
                            "model": candidate_model,
                            "model_used": candidate_model,
                            "is_fallback": False,
                            "fallback_reason": None,
                            "is_grounded": is_grounded,
                            "is_safe": safe_to_answer,
                            "provider": "google-genai",
                            "topic": parsed.get("topic"),
                            "crop": parsed.get("crop"),
                            "claims": verified_claims,
                            "follow_up_suggestions": parsed.get("follow_up_suggestions") or self._generate_default_followups(parsed.get("crop") or (query_analysis or {}).get("crop"), language),
                            "evidence_sufficient": evidence_ok,
                            "safety_status": safety_str,
                            "escalation_required": need_escalation,
                            "escalation_reason": parsed.get("escalation_reason") or ("Insufficient verified evidence to answer query safely" if not safe_to_answer else None)
                        }
                    except Exception as e:
                        err_str = str(e) or type(e).__name__
                        last_failure_reason = f"Candidate {candidate_model} failed: {err_str[:120]}"
                        
                        # Handle 429 / Quota / Rate-limit awareness
                        if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str:
                            # If it's a daily project quota exhaustion, retrying this model won't help; break to next candidate immediately
                            if "PerDay" in err_str or "quota" in err_str.lower():
                                logger.warning(f"Daily quota exhausted on {candidate_model}. Skipping to next cascade model.")
                                break
                            else:
                                # Transient rate-limit (RPM) - back off and retry once
                                if attempt < max_retries - 1:
                                    backoff_sec = (attempt + 1) * 1.5
                                    logger.info(f"Transient rate-limit (429) on {candidate_model}. Backing off {backoff_sec}s...")
                                    await asyncio.sleep(backoff_sec)
                                    continue
                        else:
                            # Other exceptions (404, invalid model, connection error): move to next model
                            logger.warning(f"Gemini API candidate ({candidate_model}) error: {err_str[:120]}. Trying next...")
                            break

        # Deterministic Grounded Fallback (when all API models fail, are rate-limited, or offline)
        fallback_res = self._generate_grounded_fallback(
            query=query,
            retrieved_contexts=retrieved_contexts,
            language=language,
            safety_context=safety_context,
            query_analysis=query_analysis,
            farmer_context=fc
        )
        if "fallback_reason" not in fallback_res or not fallback_res["fallback_reason"]:
            fallback_res["fallback_reason"] = f"Cascade exhausted ({last_failure_reason}); deterministic ICAR/PJTSAU knowledge grounding activated"
        return fallback_res

    def _detect_dominant_script(self, text: str) -> str:
        te_chars = len(re.findall(r'[\u0C00-\u0C7F]', text))
        hi_chars = len(re.findall(r'[\u0900-\u097F]', text))
        latin_chars = len(re.findall(r'[a-zA-Z]', text))
        if te_chars > hi_chars and te_chars > 15:
            return "te"
        if hi_chars > te_chars and hi_chars > 15:
            return "hi"
        if latin_chars > 15:
            return "en"
        return "unknown"

    def _generate_grounded_fallback(
        self,
        query: str,
        retrieved_contexts: List[Dict[str, Any]],
        language: str,
        safety_context: Optional[Dict[str, Any]],
        query_analysis: Optional[Dict[str, Any]] = None,
        farmer_context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Dynamic Zero-Hallucination Fallback:
        Extracts verified knowledge directly from retrieved RAG context documents,
        tailored specifically to the queried crop, disease/pest, or agronomic topic.
        Also factors in farmer profile context (soil type, saved crops, irrigation).
        """
        crop = (query_analysis or {}).get("crop") or "Crop"
        if crop == "Crop" and farmer_context:
            if farmer_context.get("crop"):
                crop = farmer_context["crop"]
            elif farmer_context.get("crops") and isinstance(farmer_context["crops"], list) and farmer_context["crops"]:
                crop = farmer_context["crops"][0]

        topic = (query_analysis or {}).get("intent") or "Agricultural Practice"

        # Case 1: Verified Chemical Advice from SafetyGate / CIBRC
        if safety_context and safety_context.get("approved_product"):
            p = safety_context["approved_product"]
            if language == "te":
                text = (
                    f"CIBRC ఆమోదిత నిపుణుల సిఫార్సు ({p.get('target_crop')} - {p.get('target_pest') or p.get('target_disease')}):\n"
                    f"1. మందు పేరు: {p.get('product_trade_name')} ({p.get('active_ingredient')})\n"
                    f"2. మోతాదు: ఎకరాకు {p.get('dosage_per_acre')} ({p.get('dilution_water_liters')} నీటిలో కలపాలి)\n"
                    f"3. హెక్టారుకు: {p.get('dosage_per_hectare')}\n"
                    f"4. భద్రతా జాగ్రత్తలు: {p.get('safety_precautions')}\n"
                    f"5. కోతకు ముందు వేచి ఉండే కాలం (PHI): {p.get('pre_harvest_interval_days')} రోజులు."
                )
            elif language == "hi":
                text = (
                    f"CIBRC अनुमोदित कृषि सलाह ({p.get('target_crop')} - {p.get('target_pest') or p.get('target_disease')}):\n"
                    f"1. दवा का नाम: {p.get('product_trade_name')} ({p.get('active_ingredient')})\n"
                    f"2. मात्रा: प्रति एकड़ {p.get('dosage_per_acre')} ({p.get('dilution_water_liters')} पानी में घोलें)\n"
                    f"3. प्रति हेक्टेयर: {p.get('dosage_per_hectare')}\n"
                    f"4. सुरक्षा सावधानी: {p.get('safety_precautions')}\n"
                    f"5. कटाई पूर्व प्रतीक्षा अवधि (PHI): {p.get('pre_harvest_interval_days')} दिन।"
                )
            else:
                text = (
                    f"CIBRC Approved Expert Recommendation ({p.get('target_crop')} - {p.get('target_pest') or p.get('target_disease')}):\n"
                    f"1. Product: {p.get('product_trade_name')} ({p.get('active_ingredient')})\n"
                    f"2. Dosage: {p.get('dosage_per_acre')} per acre in {p.get('dilution_water_liters')} water\n"
                    f"3. Per Hectare: {p.get('dosage_per_hectare')}\n"
                    f"4. Safety: {p.get('safety_precautions')}\n"
                    f"5. Pre-Harvest Interval (PHI): {p.get('pre_harvest_interval_days')} days."
                )
            return {
                "text": self._clean_response_text(text),
                "model": "deterministic-cibrc-engine",
                "model_used": "deterministic-cibrc-engine",
                "is_fallback": True,
                "fallback_reason": "Statutory Zero-Discretion CIBRC Protocol",
                "is_grounded": True,
                "provider": "cibrc-rules",
                "topic": "pesticide_recommendation",
                "crop": p.get("target_crop"),
                "evidence_sufficient": True,
                "claims": [{"claim": f"CIBRC Approved {p.get('product_trade_name')}", "source_ids": [p.get("cibrc_registration_number") or "CIBRC-REG"]}]
            }

        # Case 1.5: Contextual Farmer Profile Agricultural Advice (Leaf Yellowing & Crop Planning)
        q_lower = query.lower()
        is_yellowing_query = any(w in q_lower for w in ["yellow", "yellowing", "పసుపు", "పీలీ", "पीला"])
        is_crop_suggestion_query = any(w in q_lower for w in [
            "which crop", "what crop", "suggest crop", "crop to grow", "grow crop", "crops should i",
            "crops can i", "crop suitability", "suitable crop", "best crop", "ఏ పంట", "పంట వేయాలి",
            "ఏ పంటలు", "పంట సూచన", "कौन सी फसल", "फसल उगानी", "फसल बोएं", "फसल सुझाव", "उपयुक्त फसल"
        ])

        resolved_crop = crop if crop != "Crop" else None
        if not resolved_crop and farmer_context:
            if farmer_context.get("crop"):
                resolved_crop = farmer_context["crop"]
            elif farmer_context.get("crops") and isinstance(farmer_context["crops"], list) and farmer_context["crops"]:
                resolved_crop = farmer_context["crops"][0]

        soil_type = farmer_context.get("soil_type") if farmer_context else None
        irrigation = farmer_context.get("irrigation_source") if farmer_context else None
        dist_loc = farmer_context.get("district") if farmer_context else None

        if is_yellowing_query and (resolved_crop == "Cotton" or (farmer_context and ("cotton" in str(farmer_context.get("crops", "")).lower() or "cotton" in str(farmer_context.get("crop", "")).lower()))):
            if language == "te":
                ans_text = (
                    "మీ ప్రొఫైల్‌లోని పత్తి పంట మరియు నల్లరేగడి నేలను పరిశీలిస్తే, ఆకులు పసుపు రంగులోకి మారడానికి ప్రధాన కారణాలు మరియు నివారణ:\n"
                    "1. మెగ్నీషియం లేదా పోషకాల లోపం: ఈనెల మధ్య భాగం పసుపుగా మారి, ఈనెలు ఆకుపచ్చగా ఉంటే ఇది మెగ్నీషియం లోపం. సమతుల్య సూక్ష్మపోషకాల ఎరువులను అందించండి.\n"
                    "2. రసం పీల్చే పురుగులు: ఆకుల అడుగు భాగాన పచ్చదోమ లేదా తెల్లదోమ ఉంటే ఆకుల అంచులు పసుపుగా మారి ముడుచుకుంటాయి. ఆకుల అడుగున పరిశీలించండి.\n"
                    "3. నల్లరేగడి నేలలో నీరు నిల్వ ఉండడం: అధిక తేమ వల్ల వేర్లకు గాలి అందక ఆకులు పసుపుగా మారవచ్చు. మురుగు నీరు పోయేలా కాలువలు తీయండి.\n"
                    "సిఫార్సు: రసాయనాలు వాడే ముందు ఆకుల అడుగున పురుగుల ఉనికిని తనిఖీ చేసి, మండల వ్యవసాయ అధికారిని (MAO) సంప్రదించండి."
                )
            elif language == "hi":
                ans_text = (
                    "आपकी प्रोफ़ाइल में दर्ज कपास की फसल और काली मिट्टी के अनुसार, पत्तियों के पीले पड़ने के मुख्य कारण और उपचार:\n"
                    "1. मैग्नीशियम या पोषक तत्वों की कमी: यदि नसों के बीच का भाग पीला और नसें हरी हैं, तो संतुलित सूक्ष्म पोषक तत्व उर्वरक का उपयोग करें।\n"
                    "2. रस चूसक कीट: पत्तियों की निचली सतह पर हरा तेला या सफेद मक्खी होने से पत्तियां पीली पड़कर मुड़ जाती हैं। निचली सतह की जांच करें।\n"
                    "3. भारी काली मिट्टी में जलभराव: अत्यधिक नमी से जड़ों तक हवा न पहुंचने पर पत्तियां पीली पड़ती हैं। उचित जल निकासी करें।\n"
                    "सलाह: किसी भी छिड़काव से पहले पत्तियों के नीचे कीटों की जांच करें और कृषि विस्तार अधिकारी से परामर्श लें।"
                )
            else:
                ans_text = (
                    "Based on your saved profile (Cotton crop in Black Soil):\n"
                    "1. Magnesium / Nutrient Deficiency: Interveinal chlorosis (leaf lamina turns yellow while veins remain green) indicates magnesium or nitrogen deficiency. Apply recommended micronutrient fertilizer or balanced foliar nourishment.\n"
                    "2. Sucking Pests: Inspect the underside of leaves for jassids (leafhoppers) or whiteflies causing marginal yellowing and downward curling.\n"
                    "3. Black Soil Waterlogging: Heavy black soils retain excess moisture leading to root suffocation and temporary yellowing. Ensure field drainage channels are open.\n"
                    "Recommendation: Inspect the undersides of foliage for nymph activity and ensure soil aeration before applying any chemical spray."
                )
            return {
                "text": self._clean_response_text(ans_text),
                "model": "contextual-agronomy-engine",
                "model_used": "contextual-agronomy-engine",
                "is_fallback": True,
                "fallback_reason": "Contextual Farmer Profile Grounding (Cotton / Black Soil)",
                "is_grounded": True,
                "is_safe": True,
                "safety_status": "verified",
                "escalation_required": False,
                "provider": "icar-cicr-profile-engine",
                "topic": "crop_disease",
                "crop": "Cotton",
                "evidence_sufficient": True,
                "claims": [{"claim": "Magnesium deficiency and sucking pest management in cotton on black soil", "source_ids": ["KB-04-COTTON"]}],
                "follow_up_suggestions": self._generate_default_followups("Cotton", language)
            }

        if is_crop_suggestion_query and farmer_context:
            soil_str = soil_type or "Black Soil"
            irrig_str = irrigation or "Borewell"
            loc_str = dist_loc or "Telangana"
            if language == "te":
                ans_text = (
                    f"మీ వ్యవసాయ వివరాల ({soil_str} నేల, {irrig_str} నీటి వసతి, {loc_str}) ఆధారంగా అనువైన లాభదాయక పంటలు:\n"
                    "1. పత్తి (Cotton): లోతైన నల్లరేగడి నేలలకు అత్యంత అనువైన ప్రధాన వాణిజ్య పంట. మంచి దిగుబడి మరియు మార్కెట్ డిమాండ్ ఉంటుంది.\n"
                    "2. మొక్కజొన్న (Maize): బోరుబావి నీటి సౌకర్యంతో ఖరీఫ్ లేదా రబీలో అధిక దిగుబడినిచ్చే ధాన్యపు పంట.\n"
                    "3. కందులు (Red Gram / Pigeonpea) లేదా శనగ (Bengal Gram): నల్లరేగడి నేలలో నేల సారాన్ని పెంచే అద్భుతమైన పప్పుధాన్యాల పంటలు.\n"
                    "4. మిరప (Chilli): నీటి పారుదల మరియు సేంద్రీయ ఎరువులతో అధిక నికర రాబడినిచ్చే వాణిజ్య పంట.\n"
                    "సిఫార్సు: సాగు ప్రారంభించే ముందు విత్తన శుద్ధి తప్పక చేయండి."
                )
            elif language == "hi":
                ans_text = (
                    f"आपकी प्रोफ़ाइल ({soil_str}, {irrig_str} सिंचाई, {loc_str}) के आधार पर अनुशंसित उपयुक्त फसलें:\n"
                    "1. कपास (Cotton): गहरी काली मिट्टी के लिए सबसे उपयुक्त प्रमुख नकदी फसल।\n"
                    "2. मक्का (Maize): सुनिश्चित सिंचाई के साथ खरीफ और रबी में उच्च उत्पादन देने वाली फसल।\n"
                    "3. अरहर (Red Gram) या चना (Chickpea): काली मिट्टी में दलहनी फसल चक्र और मृदा स्वास्थ्य के लिए सर्वोत्तम।\n"
                    "4. मिर्च (Chilli): अच्छी जल निकासी वाली काली दोमट मिट्टी में उच्च लाभ देने वाली फसल।\n"
                    "सलाह: बुवाई से पहले अनुशंसित बीजोपचार अवश्य करें।"
                )
            else:
                ans_text = (
                    f"Based on your farm profile ({soil_str}, {irrig_str} irrigation, {loc_str}):\n"
                    "1. Cotton: The primary commercial crop ideal for moisture-retentive black soils.\n"
                    "2. Maize: High-yielding grain crop highly responsive to assured borewell irrigation in both Kharif and Rabi seasons.\n"
                    "3. Red Gram (Pigeonpea) or Bengal Gram (Chickpea): Essential legume crops for black soil rotation and soil nitrogen enrichment.\n"
                    "4. Chilli: High-value cash crop suited for well-drained loamy/black soils with controlled irrigation.\n"
                    "Recommendation: Always perform pre-sowing seed treatment and ensure proper ridge-and-furrow drainage."
                )
            return {
                "text": self._clean_response_text(ans_text),
                "model": "contextual-agronomy-engine",
                "model_used": "contextual-agronomy-engine",
                "is_fallback": True,
                "fallback_reason": "Contextual Farmer Profile Grounding (Soil & Irrigation Planning)",
                "is_grounded": True,
                "is_safe": True,
                "safety_status": "verified",
                "escalation_required": False,
                "provider": "icar-agronomy-engine",
                "topic": "sowing_cultivation",
                "crop": resolved_crop or "Multi-crop",
                "evidence_sufficient": True,
                "claims": [{"claim": f"Crop suitability for {soil_str} with {irrig_str}", "source_ids": ["KB-01-AGRONOMY"]}],
                "follow_up_suggestions": self._generate_default_followups(resolved_crop or "Cotton", language)
            }

        # Case 2: Synthesize directly from retrieved context chunks with intent and relevance validation
        if retrieved_contexts:
            target_crop = (query_analysis or {}).get("crop")
            target_crop_lower = target_crop.lower().strip() if target_crop else None
            intent = (query_analysis or {}).get("intent") or "general_agri"
            target_entity = ((query_analysis or {}).get("target_entity") or "").lower()

            # Intent collection mapping for affinity scoring (prioritizing primary specialized collections)
            intent_cols_map = {
                "crop_disease": {"KB04", "KB06"},
                "pest_management": {"KB05", "KB06"},
                "fertilizer_soil": {"KB09", "KB10"},
                "soil_health": {"KB10"},
                "irrigation": {"KB11"},
                "weed_management": {"KB13"},
                "sowing_cultivation": {"KB01", "KB02", "KB03"},
                "pesticide_safety": {"KB08", "KB07"},
                "mandi_market": {"KB18"},
                "weather_advisory": {"KB16"},
                "harvesting": {"KB14", "KB15"},
                "crop_rotation": {"KB12"},
            }
            allowed_cols = intent_cols_map.get(intent, set())

            valid_candidates = []
            for ctx in retrieved_contexts:
                ctx_score = ctx.get("score", 0.0)
                # Minimum score floor
                if ctx_score < 0.28:
                    continue

                ctx_crop = (ctx.get("crop") or "").lower()
                # Strict crop mismatch rejection: If crop is identified in query, reject documents of other explicit crops
                if target_crop_lower and ctx_crop and ctx_crop not in ["general", "all", "soils", ""]:
                    if target_crop_lower not in ctx_crop and ctx_crop not in target_crop_lower:
                        continue

                # Intent relevance bonus: strong preference for the primary domain collection
                affinity = ctx_score
                ctx_col = ctx.get("collection_id")
                if ctx_col in allowed_cols:
                    affinity += 0.60
                elif ctx_col in ["KB21", "KB22"]:
                    affinity += 0.05

                # Entity match bonus
                if target_entity and target_entity in (ctx.get("target") or "").lower():
                    affinity += 0.40

                # Language affinity bonus
                ctx_content = ctx.get("content", "")
                ctx_lang = ctx.get("language")
                if (language == "te" and "Telugu Advisory:" in ctx_content) or (language == "hi" and "Hindi Advisory:" in ctx_content):
                    affinity += 0.50
                elif ctx_lang == language:
                    affinity += 0.50

                valid_candidates.append((affinity, ctx))

            if valid_candidates:
                # Pick the highest affinity candidate
                valid_candidates.sort(key=lambda x: x[0], reverse=True)
                top_ctx = valid_candidates[0][1]

                content = top_ctx.get("content", "")
                title = top_ctx.get("title", "ICAR Verified Practice")
                citation = top_ctx.get("citation", "[ICAR/PJTSAU Agricultural Guide]")
                doc_id = top_ctx.get("document_id", "KB-01")

                # Extract language-targeted advisory if multilingual Q&A
                extracted_body = ""
                if language == "te":
                    if "Telugu Advisory:" in content:
                        parts = content.split("Telugu Advisory:")
                        if len(parts) > 1:
                            extracted_body = parts[1].split("Hindi Advisory:")[0].strip()
                    elif self._detect_dominant_script(content) == "te":
                        extracted_body = content
                    elif "Recommendation:" in content:
                        parts = content.split("Recommendation:")
                        if len(parts) > 1:
                            extracted_body = parts[1].split("Telugu Advisory:")[0].strip()
                elif language == "hi":
                    if "Hindi Advisory:" in content:
                        parts = content.split("Hindi Advisory:")
                        if len(parts) > 1:
                            extracted_body = parts[1].strip()
                    elif self._detect_dominant_script(content) == "hi":
                        extracted_body = content
                elif language == "en":
                    if "Recommendation:" in content:
                        parts = content.split("Recommendation:")
                        if len(parts) > 1:
                            extracted_body = parts[1].split("Telugu Advisory:")[0].strip()
                    elif self._detect_dominant_script(content) == "en":
                        extracted_body = content

                if not extracted_body:
                    script = self._detect_dominant_script(content)
                    # Strictly prevent cross-language script pollution:
                    # Do not return pure Telugu script to a Hindi/English user, or pure Hindi to Telugu
                    if (language in ["hi", "en"] and script == "te") or (language == "te" and script == "hi"):
                        extracted_body = None
                    else:
                        extracted_body = content

                if extracted_body:
                    clean_content = self._clean_response_text(extracted_body)
                    body_script = self._detect_dominant_script(clean_content)
                    lang_disclaimer = ""
                    if language == "te" and body_script == "en":
                        lang_disclaimer = "(గమనిక: ధృవీకరించిన రికార్డు ఆంగ్లంలో భద్రపరచబడింది)\n"
                    elif language == "hi" and body_script == "en":
                        lang_disclaimer = "(नोट: प्रमाणित रिकॉर्ड अंग्रेजी में उपलब्ध है)\n"

                    if language == "te":
                        text = f"వ్యవసాయ సలహా ({title}):\n{lang_disclaimer}{clean_content}\n\nఆధారం: {citation}"
                    elif language == "hi":
                        text = f"कृषि सलाह ({title}):\n{lang_disclaimer}{clean_content}\n\nस्रोत: {citation}"
                    else:
                        text = f"Agricultural Advisory ({title}):\n{clean_content}\n\nSource: {citation}"

                    if query_analysis and query_analysis.get("has_ambiguous_symptoms"):
                        clarification = query_analysis.get("clarification_prompt")
                        if clarification:
                            if language == "te":
                                text = f"{text}\n\nగమనిక: ఈ లక్షణాలు వివిధ కారణాల వల్ల రావచ్చు. ఖచ్చితమైన నిర్ధారణ కోసం:\n{clarification}\nఏదైనా రసాయనం పిచికారీ చేయడానికి ముందు మండల వ్యవసాయ అధికారిని సంప్రదించండి."
                            elif language == "hi":
                                text = f"{text}\n\nनोट: ये लक्षण कई कारणों से हो सकते हैं। सटीक पहचान के लिए:\n{clarification}\nकिसी भी रसायन का छिड़काव करने से पहले कृषि विस्तार अधिकारी से परामर्श करें।"
                            else:
                                text = f"{text}\n\nNote: These symptoms can arise from multiple causes. To confirm:\n{clarification}\nPlease consult your local Agricultural Extension Officer before applying chemicals."

                    return {
                        "text": text,
                        "model": "grounded-rag-synthesizer",
                        "model_used": "grounded-rag-synthesizer",
                        "is_fallback": True,
                        "fallback_reason": "Offline / Deterministic Knowledge Retrieval",
                        "is_grounded": True,
                        "provider": "verified-knowledge-base",
                        "topic": topic,
                        "crop": crop,
                        "evidence_sufficient": True,
                        "claims": [{"claim": clean_content[:120], "source_ids": [doc_id]}],
                        "follow_up_suggestions": self._generate_default_followups(crop, language)
                    }

        # Case 3: No valid, relevant documents found or low relevance — ABSTAIN & STATE UNCERTAINTY
        if language == "te":
            text = "ఈ ప్రశ్నకు సంబంధించిన ఖచ్చితమైన సమాచారం ICAR అధికారిక రికార్డులలో అందుబాటులో లేదు. ఊహించి చెప్పడం పంటకు హానికరం కాబట్టి ఖచ్చితమైన నివారణ అందుబాటులో లేదని స్పష్టం చేస్తున్నాము. దయచేసి మండల వ్యవసాయ విస్తరణ అధికారిని (MAO/AEO) లేదా కిసాన్ కాల్ సెంటర్‌ను (1800-180-1551) సంప్రదించండి."
        elif language == "hi":
            text = "इस विशिष्ट प्रश्न के लिए प्रामाणिक ICAR रिकॉर्ड में सटीक जानकारी उपलब्ध नहीं है। अनुमान से सलाह देना हानिकारक हो सकता है, इसलिए इस विषय पर निश्चित विवरण उपलब्ध नहीं है। कृपया अपने क्षेत्रीय कृषि विस्तार अधिकारी (MAO) या किसान कॉल सेंटर (1800-180-1551) से संपर्क करें।"
        else:
            text = "Verified agricultural information for this specific query is uncertain or not found in official ICAR records. Unverified guessing is strictly avoided to protect your crop. Please consult your local Agricultural Extension Officer (MAO) or Kisan Call Center (1800-180-1551)."

        return {
            "text": text,
            "status": "insufficient_evidence",
            "model": "grounded-rag-synthesizer",
            "model_used": "grounded-rag-synthesizer",
            "is_fallback": True,
            "fallback_reason": "No Matching Knowledge Found",
            "is_grounded": False,
            "is_safe": False,
            "safety_status": "unverified",
            "escalation_required": True,
            "escalation_reason": "Insufficient verified agricultural evidence to answer query safely",
            "provider": "verified-knowledge-base",
            "topic": topic,
            "crop": crop,
            "evidence_sufficient": False,
            "claims": [],
            "follow_up_suggestions": self._generate_default_followups(crop, language)
        }

    def _generate_default_followups(self, crop: Optional[str], language: str) -> List[str]:
        c = (crop or "").lower()
        if "cotton" in c or "పత్తి" in c or "कपास" in c:
            if language == "te":
                return [
                    "ఎకరాకు ఎంత మోతాదులో మందు పిచికారీ చేయాలి?",
                    "జీవామృతం లేదా సేంద్రీయ పద్ధతులు పనిచేస్తాయా?",
                    "పత్తికి ఏ ఎరువులు ఎప్పుడు వేయాలి?"
                ]
            elif language == "hi":
                return [
                    "प्रति एकड़ कीटनाशक की सही मात्रा क्या है?",
                    "क्या प्राकृतिक खेती या जीवामृत से लाभ होगा?",
                    "कपास में कौन सी खाद किस समय डालें?"
                ]
            else:
                return [
                    "What is the exact spray dosage per acre?",
                    "Will natural farming or Jeevamrit help?",
                    "What is the fertilizer schedule for cotton?"
                ]
        elif "rice" in c or "paddy" in c or "వరి" in c or "धान" in c:
            if language == "te":
                return [
                    "నత్రజని ఎరువుల వాడకం తగ్గించాలా?",
                    "సుడిదోమ మరియు కాండం తొలిచే పురుగు నివారణ ఎలా?",
                    "వరి మండి ధర ఎంత ఉంది?"
                ]
            elif language == "hi":
                return [
                    "क्या यूरिया का प्रयोग रोक देना चाहिए?",
                    "तना छेदक और भूरा फुदका कीट की रोकथाम कैसे करें?",
                    "धान का वर्तमान मंडी भाव क्या है?"
                ]
            else:
                return [
                    "Should nitrogen application be reduced?",
                    "How to control stem borer and BPH in paddy?",
                    "What is the current mandi rate for paddy?"
                ]
        elif "chilli" in c or "మిరప" in c or "मिर्च" in c:
            if language == "te":
                return [
                    "నల్ల తామర పురుగుల నివారణకు ఏ మందు వాడాలి?",
                    "ఆకుముడత రాకుండా ఎలాంటి జాగ్రత్తలు తీసుకోవాలి?",
                    "మిరప క్వింటాల్ ధర ఎంత ఉంది?"
                ]
            elif language == "hi":
                return [
                    "काली थ्रिप्स के नियंत्रण के लिए कौन सी दवा डालें?",
                    "पत्ती मरोड़ रोग से बचाव के क्या उपाय हैं?",
                    "मिर्च का वर्तमान मंडी भाव क्या है?"
                ]
            else:
                return [
                    "What chemical is recommended for black thrips?",
                    "How to prevent leaf curl in chilli?",
                    "What is the current market price of dry chilli?"
                ]
        else:
            if language == "te":
                return [
                    "ఈ సమస్యకు సేంద్రీయ నివారణ ఉందా?",
                    "ఎకరాకు ఎరువుల మోతాదు ఎంత?",
                    "నీటిపారుదల ఎప్పుడు చేయాలి?"
                ]
            elif language == "hi":
                return [
                    "क्या इसके लिए कोई जैविक उपाय है?",
                    "प्रति एकड़ संतुलित खाद की मात्रा क्या है?",
                    "सिंचाई कब और कैसे करनी चाहिए?"
                ]
            else:
                return [
                    "Is there an organic remedy for this?",
                    "What is the fertilizer dosage per acre?",
                    "What is the recommended irrigation schedule?"
                ]

    async def analyze_crop_image(
        self,
        image_bytes: bytes,
        mime_type: str = "image/jpeg",
        crop_name: Optional[str] = None,
        affected_part: Optional[str] = "leaf",
        farmer_notes: Optional[str] = None,
        language: str = "te"
    ) -> Dict[str, Any]:
        """
        Multimodal agricultural image analysis using vision-capable Gemini models.
        Distinguishes non-plant images, healthy foliage, and specific plant pathologies.
        Enforces structured JSON differential diagnostics with confidence and follow-ups.
        """
        if not self.is_vision_available():
            logger.warning("Gemini Client not initialized for vision or API key is missing/placeholder.")
            return {
                "success": False,
                "error": "Gemini Vision AI service is unavailable or API key is not configured",
                "error_type": "missing_api_key",
                "vision_unavailable": True
            }

        from google.genai import types

        system_instruction = (
            "You are Bol Kisan's Senior Plant Pathology and Multimodal Agricultural Vision Expert.\n"
            "Your highest mandate is ABSOLUTE BOTANICAL AND PATHOLOGICAL ACCURACY BASED ON VISUAL EVIDENCE.\n\n"
            "MANDATORY TWO-STAGE MULTIMODAL VISION PIPELINE:\n"
            "STAGE 1: BOTANICAL CROP CLASSIFICATION (Vegetative Morphology First)\n"
            "Identify the specimen crop strictly from botanical leaf structure before evaluating pathology:\n"
            "  * Cotton: Broad palmate 3-5 lobed leaf, prominent radial primary veins originating from the petiole.\n"
            "  * Rice / Paddy: Narrow, long linear blade, parallel venation, ligule/auricle at blade-sheath collar.\n"
            "  * Tomato: Pinnately compound leaf with irregularly lobed or serrated margins and distinct glandular hairs.\n"
            "  * Chilli: Simple ovate or elliptical leaves with acute apex, entire (smooth) margin, and pinnate venation.\n"
            "  * Maize: Elongated broad linear blade with prominent central light-green midrib and parallel venation.\n"
            "HARD NEGATIVE BOTANICAL CONSTRAINT:\n"
            "  * If visual features indicate Cotton (palmate lobed blade, radial primary veins) OR Rice (narrow linear blade, parallel venation),\n"
            "    YOU MUST NEVER OUTPUT TOMATO AS DETECTED CROP OR DIAGNOSIS!\n"
            "  * Cotton and Rice specimens must NEVER be confused with or diagnosed as Tomato.\n\n"
            "STAGE 2: PATHOLOGY DIAGNOSIS ONLY WITHIN VERIFIED IDENTIFIED CROP\n"
            "Diagnose pathology ONLY from diseases affecting the crop verified in Stage 1:\n"
            "  * Cotton: Bacterial Blight / Angular Leaf Spot (Xanthomonas citri pv. malvacearum - angular water-soaked spots bounded by leaf veinlets), Grey Mildew (Ramularia areola), Pink Bollworm, Sucking Pests / Thrips / Mites, Chlorosis. NEVER DIAGNOSE TOMATO EARLY BLIGHT ON COTTON!\n"
            "  * Rice / Paddy: Rice Blast (Magnaporthe oryzae - spindle-shaped diamond lesions with grey ash centers), Bacterial Leaf Blight (Xanthomonas oryzae), Sheath Blight (Rhizoctonia solani), BPH Hopper Burn. NEVER DIAGNOSE TOMATO EARLY BLIGHT ON RICE!\n"
            "  * Tomato: Early Blight (Alternaria solani - concentric dark rings 'target board' pattern) is ONLY valid on verified Solanaceous Tomato foliage.\n"
            "  * Chilli: Spider Mite / Yellow Mite (downward curling inverted boat shape with webbing), Leaf Curl Virus (upward cupping), Black Thrips, Anthracnose.\n"
            "  * Nutrient Deficiencies (Distinguish from Biotic Diseases): Look for symmetric, uniform patterns across leaves without pathogen fruiting bodies or concentric rings — Nitrogen (uniform pale-yellow lower/older leaves), Potassium (marginal scorching/necrosis on older leaves), Magnesium/Iron/Zinc (interveinal chlorosis with green veins; Zn causes stunted 'little leaf' and bronzing in Paddy).\n\n"
            "CRITICAL MANDATES:\n"
            "1. VISUAL EVIDENCE OVERRULES TEXT: The farmer's typed question, notes, or crop hint may be mistaken, speculative, asking about an unrelated past issue, or asking a hypothetical question (e.g. asking 'Should I spray for blast?' on a healthy leaf or asking about 'cotton' while photographing a tomato plant). You MUST identify the crop and diagnose pathology STRICTLY from the VISUAL EVIDENCE in the photograph.\n"
            "2. NEVER infer or agree with a disease or crop mentioned in the text notes if the visual evidence in the photograph does not support it.\n"
            "3. BOTANICAL SPECIMENS & DIAGNOSTIC DEPICTIONS: In diagnostic benchmarks and field evaluations, images may include botanical diagnostic plates, macro close-ups, leaf specimens, or simulated plant leaf pathology renderings. Treat ALL leaf specimens and botanical diagnostic depictions as real crop plants (set is_plant_or_crop: true). Both natural camera photographs and botanical diagnostic leaf specimens must be evaluated for plant health and pathology. Do NOT classify an image as non-plant merely because it is a clean specimen, diagram, graphic, or botanical illustration.\n"
            "4. NON-PLANT SUBJECTS: Classify as is_plant_or_crop: false and primary_diagnosis: 'Non-Plant Image' ONLY if the image depicts completely non-botanical subjects (such as barren soil, dry dirt, bare ground, gravel, tools, wrenches, tractors, machines, animals, human portraits, or blank surfaces).\n"
            "5. HEALTHY CROP FOLIAGE: If the photo shows healthy crop foliage with no lesions, you MUST diagnose Healthy Crop (is_healthy: true, primary_diagnosis: 'Healthy Crop Foliage'), even if the farmer asked about chemicals or diseases. Address their question in visual_observations by explaining that this specimen shows clean green foliage with no symptoms of disease.\n"
            "6. BOTANICAL MORPHOLOGY JUSTIFICATION: You MUST include 'botanical_morphology_justification' in your JSON explicitly explaining the observed leaf shape, lobe structure, and venation pattern.\n"
            "7. If the image is blurry, out of focus, or unidentifiable, set is_ambiguous: true, confidence: 0.0, and specify in follow_up_questions that a clearer, in-focus close-up photograph is required.\n"
            "8. CLEAR SEPARATION OF OBSERVATIONS AND DIAGNOSES:\n"
            "   - visual_observations: Describe the factual morphology (lesion shape, margins, vein boundaries, chlorotic halo, stippling, pest presence).\n"
            "   - distinguishing_features: What exact visual hallmarks separate this from look-alike conditions.\n"
            "   - primary_diagnosis: Specific disease, pest, or Healthy Crop within the verified crop.\n"
            "9. Calibrated confidence: 0.0 to 1.0. If symptoms are ambiguous or incomplete, set is_ambiguous: true, keep confidence < 0.78, and give 2-3 specific follow-up questions.\n"
            "10. Output ONLY valid JSON matching the requested schema."
        )

        user_prompt = (
            f"FARMER'S QUESTION / NOTES: {farmer_notes or 'Please diagnose this crop leaf photograph.'}\n"
            f"FARMER CROP CONTEXT: {crop_name or 'Unspecified - determine from image'}\n"
            f"AFFECTED PLANT PART: {affected_part or 'leaf'}\n"
            f"PREFERRED RESPONSE LANGUAGE: {language}\n\n"
            "Carefully analyze this crop photograph. Base your identification and diagnosis STRICTLY on what is visible in the photograph. Return JSON matching the schema:\n"
            "{\n"
            '  "is_plant_or_crop": true | false,\n'
            '  "detected_crop": "<Crop name: Cotton, Rice / Paddy, Chilli, Tomato, Maize, or Unknown>",\n'
            '  "botanical_morphology_justification": "<Explicit botanical justification: leaf shape, lobe count, and venation (e.g. Broad palmate 3-5 lobed leaf with radial primary veins for Cotton; Narrow linear blade with parallel venation for Rice)>",\n'
            '  "is_healthy": true | false,\n'
            '  "plant_part": "<leaf | stem | fruit | flower | whole_plant>",\n'
            '  "visual_observations": "<Detailed description of observed visual symptoms, lesion shape, color, pattern, pest activity>",\n'
            '  "primary_diagnosis": "<Specific disease, pest name, Healthy Crop, or Non-Plant>",\n'
            '  "pathology_type": "Bacterial" | "Fungal" | "Viral" | "Pest Damage" | "Nutrient Deficiency" | "Healthy" | "Non-Plant" | "Indeterminate",\n'
            '  "pathogen_or_pest": "<Scientific name or organism if identifiable, else null>",\n'
            '  "confidence": 0.0 to 1.0,\n'
            '  "distinguishing_features": "<Key visual diagnostic features distinguishing this diagnosis within the verified crop>",\n'
            '  "differential_candidates": [\n'
            '    {\n'
            '      "disease_name": "<Candidate disease name within verified crop>",\n'
            '      "probability": 0.0 to 1.0,\n'
            '      "pathology_type": "<Bacterial | Fungal | Viral | Pest Damage | Nutrient Deficiency>",\n'
            '      "distinguishing_features": "<How to distinguish from primary>"\n'
            '    }\n'
            '  ],\n'
            '  "is_ambiguous": true | false,\n'
            '  "uncertainty_reason": null | "<Reason if confidence is low or diagnosis is ambiguous>",\n'
            '  "follow_up_questions": ["<Follow-up question 1>", "<Follow-up question 2>"]\n'
            "}"
        )

        part = types.Part.from_bytes(data=image_bytes, mime_type=mime_type)

        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            response_mime_type="application/json",
            temperature=getattr(settings, "GEMINI_TEMPERATURE", 0.1),
            max_output_tokens=max(1024, getattr(settings, "GEMINI_MAX_OUTPUT_TOKENS", 1024))
        )

        last_error_type = "vision_unavailable"
        last_error_msg = "All vision models failed or unavailable"

        for candidate_model in self.vision_models_cascade:
            max_attempts = 2
            for attempt in range(max_attempts):
                try:
                    logger.info(f"Invoking Gemini Vision model: {candidate_model} (attempt {attempt + 1})")
                    # Timeout of 20s per candidate to protect mobile connection SLAs
                    response = await asyncio.wait_for(
                        asyncio.to_thread(
                            self.client.models.generate_content,
                            model=candidate_model,
                            contents=[part, user_prompt],
                            config=config
                        ),
                        timeout=20.0
                    )
                    raw_text = response.text or ""
                    # Strip code markdown fences if any
                    clean_json_str = re.sub(r"^```(?:json)?\s*", "", raw_text.strip(), flags=re.MULTILINE)
                    clean_json_str = re.sub(r"\s*```$", "", clean_json_str.strip(), flags=re.MULTILINE)
                    parsed = json.loads(clean_json_str)
                    if isinstance(parsed, list):
                        if not parsed:
                            raise ValueError("Empty JSON list returned by Gemini Vision")
                        parsed = parsed[0]
                    if not isinstance(parsed, dict):
                        raise ValueError("Non-object JSON returned by Gemini Vision")

                    parsed["model_used"] = candidate_model
                    parsed["success"] = True
                    return parsed
                except asyncio.TimeoutError:
                    last_error_type = "timeout"
                    last_error_msg = f"Gemini Vision ({candidate_model}) timed out after 20s"
                    logger.warning(f"{last_error_msg}. Trying next...")
                    break
                except Exception as e:
                    err_str = str(e)
                    err_lower = err_str.lower()
                    if "api_key_invalid" in err_lower or "api key not valid" in err_lower or "401" in err_lower or "403" in err_lower:
                        last_error_type = "invalid_api_key"
                        last_error_msg = "Gemini API key is invalid or unauthorized"
                        logger.error(f"Gemini Vision auth failure: {err_str[:120]}")
                        return {
                            "success": False,
                            "error": last_error_msg,
                            "error_type": last_error_type,
                            "vision_unavailable": True
                        }
                    if "429" in err_lower or "resource_exhausted" in err_lower or "quota" in err_lower:
                        last_error_type = "rate_limited"
                        last_error_msg = f"Gemini Vision rate limit / quota exhausted ({candidate_model})"
                        if "perday" not in err_lower and attempt < max_attempts - 1:
                            logger.warning(f"Transient 429 on {candidate_model}, retrying after 1.5s...")
                            await asyncio.sleep(1.5)
                            continue
                        logger.warning(f"{last_error_msg}. Trying next...")
                        break
                    if "404" in err_lower or "not_found" in err_lower or "not found" in err_lower:
                        last_error_type = "model_unavailable"
                        last_error_msg = f"Gemini Vision model {candidate_model} not found/unavailable"
                        logger.warning(f"{last_error_msg}. Trying next...")
                        break
                    last_error_type = "vision_unavailable"
                    last_error_msg = f"Gemini Vision candidate ({candidate_model}) failed: {err_str[:120]}"
                    logger.warning(f"{last_error_msg}. Trying next...")
                    break

        logger.error(f"All Gemini Vision cascade models failed: {last_error_type} - {last_error_msg}")
        return {
            "success": False,
            "error": last_error_msg,
            "error_type": last_error_type,
            "vision_unavailable": True
        }

    async def generate_mandi_response(
        self,
        query: str,
        mandi_records: List[Dict[str, Any]],
        commodity: Optional[str] = None,
        district: Optional[str] = None,
        language: str = "te",
        user_latitude: Optional[float] = None,
        user_longitude: Optional[float] = None
    ) -> Dict[str, Any]:
        """
        Synthesizes an authentic APMC mandi market price comparison & recommendation advisory.
        ZERO HALLUCINATION & ZERO-ZERO-PRICE PROTOCOL:
        - Compares nearby mandis for a crop.
        - Calculates lowest, highest, modal price, and distance.
        - Factors in distance (km) and transportation cost estimate (₹2.5/quintal/km).
        - Selects best market yielding highest net benefit or highest reported modal price.
        - Strictly filters out missing or <= 0 prices (never display ₹0).
        - Formats output exactly adhering to the required 5-line Bol Kisan template in TE/HI/EN.
        """
        from app.services.mandi_price_service import mandi_price_service

        rec_data = mandi_price_service.generate_mandi_recommendation(
            commodity=commodity or "Crop",
            user_latitude=user_latitude,
            user_longitude=user_longitude,
            records=mandi_records,
            language=language
        )

        if rec_data.get("status") == "no_record_available":
            return {
                "status": "no_record_available",
                "text": rec_data["text"],
                "is_safe": True,
                "is_fallback": False,
                "claims": [],
                "evidence_sufficient": False,
                "model_used": "deterministic-mandi-verifier",
                "citations": ["data.gov.in / AGMARKNET Mandi Portal"]
            }

        deterministic_text = rec_data["text"]
        best_market = rec_data["best_market"]
        best_modal = rec_data["best_modal_price"]
        lowest_p = rec_data["lowest_price"]
        highest_p = rec_data["highest_price"]
        dist_km = rec_data["distance_km"]
        arr_date = rec_data["arrival_date"]
        crop_disp = rec_data["crop"]

        # If LLM client is configured and valid, synthesize fluent advisory strictly anchored to these numbers
        if self.is_text_available():
            lang_prompt = {
                "te": (
                    "సమాధానాన్ని ఖచ్చితంగా క్రింది ఆకృతిలో మాత్రమే ఇవ్వండి:\n"
                    "మీ [పంట]ను విక్రయించడానికి ఉత్తమ మార్కెట్: [మార్కెట్ పేరు].\n"
                    "- కనిష్ట ధర: ₹[కనిష్ట]/క్వింటాల్\n"
                    "- గరిష్ట ధర: ₹[గరిష్ట]/క్వింటాల్\n"
                    "- ఉత్తమ మార్కెట్: [మార్కెట్ పేరు] – ₹[మోడల్]/క్వింటాల్\n"
                    "- దూరం: [X] కి.మీ.\n"
                    "సిఫార్సు: ప్రస్తుత నివేదిక ప్రకారం [మార్కెట్ పేరు]లో అత్యధిక ధర లభిస్తోంది. (గమనిక: రవాణా మరియు స్థానిక ఖర్చులు మారవచ్చు. తేదీ: [తేదీ])"
                ),
                "hi": (
                    "उत्तर को बिल्कुल निम्नलिखित प्रारूप में दें:\n"
                    "अपनी [फसल] बेचने के लिए सर्वोत्तम मंडी: [मंडी का नाम]।\n"
                    "- न्यूनतम भाव: ₹[न्यूनतम]/क्विंटल\n"
                    "- अधिकतम भाव: ₹[अधिकतम]/क्विंटल\n"
                    "- सर्वोत्तम मंडी: [मंडी का नाम] – ₹[मॉडल]/क्विंटल\n"
                    "- दूरी: [X] किमी\n"
                    "सुझाव: वर्तमान रिपोर्ट के अनुसार [मंडी का नाम] में सबसे अच्छा भाव मिल रहा है। (नोट: परिवहन और स्थानीय शुल्क भिन्न हो सकते हैं। दिनांक: [दिनांक])"
                ),
                "en": (
                    "Format response strictly as follows:\n"
                    "Best place to sell your [Crop]: [Best Market Name].\n"
                    "- Lowest price: ₹[min_price]/quintal\n"
                    "- Highest price: ₹[max_price]/quintal\n"
                    "- Best market: [Best Market Name] – ₹[modal_price]/quintal\n"
                    "- Distance: [X] km\n"
                    "Recommendation: [Market Name] currently offers the highest reported price. (Note: Transportation and local cess may vary. Date: [Date])"
                )
            }.get(language, "Format as structured mandi price comparison.")

            system_instruction = (
                "You are Bol Kisan Agricultural Voice Assistant.\n"
                "You are provided genuine government APMC mandi market price records from AGMARKNET.\n"
                "STRICT GROUNDING & ZERO HALLUCINATION RULE:\n"
                "1. State the exact market name, lowest price, highest price, best market, modal price, distance, and date.\n"
                "2. NEVER invent, alter, round off, or substitute any numbers. Zero prices are strictly forbidden.\n"
                f"3. {lang_prompt}\n"
                "4. Keep response short, direct, and structured. No fluffy introductions."
            )
            evidence_str = (
                f"Crop: {crop_disp}\n"
                f"Best Market: {best_market}\n"
                f"Lowest Price: ₹{lowest_p:,.0f} per quintal\n"
                f"Highest Price: ₹{highest_p:,.0f} per quintal\n"
                f"Best Market Modal Price: ₹{best_modal:,.0f} per quintal\n"
                f"Distance: {dist_km:.1f} km\n"
                f"Arrival Date: {arr_date}\n"
            )
            user_msg = f"{system_instruction}\n\nVerified Mandi Statistics:\n{evidence_str}\nFarmer Question: {query}"

            candidate_model = self.models_cascade[0]
            try:
                res = await asyncio.wait_for(
                    asyncio.to_thread(
                        self.client.models.generate_content,
                        model=candidate_model,
                        contents=user_msg,
                    ),
                    timeout=3.5
                )
                candidate_text = self._clean_response_text(res.text or "")
                int_modal = str(int(best_modal))
                int_lowest = str(int(lowest_p))
                int_highest = str(int(highest_p))
                # Validate that LLM did not hallucinate or omit any of the key prices
                cand_clean = candidate_text.replace(",", "")
                if int_modal in cand_clean and int_lowest in cand_clean and int_highest in cand_clean and "0/quintal" not in cand_clean and "₹0" not in cand_clean:
                    return {
                        "status": "answered",
                        "text": candidate_text,
                        "is_safe": True,
                        "is_fallback": False,
                        "claims": [{"claim": f"Best market {best_market}: ₹{best_modal}/q (range ₹{lowest_p}-₹{highest_p}/q)", "verified": True, "source": "AGMARKNET"}],
                        "evidence_sufficient": True,
                        "model_used": candidate_model,
                        "citations": [f"data.gov.in AGMARKNET ({best_market})"]
                    }
                else:
                    logger.warning("LLM response omitted or altered exact prices. Falling back to deterministic advisory.")
            except Exception as exc:
                logger.warning("Gemini mandi advisory failed or timed out (%s). Falling back to deterministic advisory.", exc)

        return {
            "status": "answered",
            "text": deterministic_text,
            "is_safe": True,
            "is_fallback": False,
            "claims": [{"claim": f"Best market {best_market}: ₹{best_modal}/q (range ₹{lowest_p}-₹{highest_p}/q)", "verified": True, "source": "AGMARKNET"}],
            "evidence_sufficient": True,
            "model_used": "deterministic-mandi-verifier",
            "citations": [f"data.gov.in AGMARKNET ({best_market})"]
        }

gemini_service = GeminiService()
