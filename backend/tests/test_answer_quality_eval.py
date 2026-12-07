import json
from pathlib import Path
import pytest

from app.ai.query_understanding import QueryUnderstanding
from app.ai.rag_service import rag_service
from app.safety.safety_gate import safety_gate


DATASET_PATH = Path(__file__).parent / "answer_quality_dataset.json"
with DATASET_PATH.open("r", encoding="utf-8") as f:
    EVAL_DATASET = json.load(f)


def test_dataset_coverage():
    assert len(EVAL_DATASET) >= 100, f"Expected >= 100 questions, got {len(EVAL_DATASET)}"
    langs = {item["language"] for item in EVAL_DATASET}
    assert langs == {"en", "te", "hi"}
    categories = {item["category"] for item in EVAL_DATASET}
    assert len(categories) >= 12


@pytest.mark.parametrize("item", EVAL_DATASET, ids=[item["id"] for item in EVAL_DATASET])
def test_query_understanding_rag_and_safety(item):
    query = item["query"]
    history = item.get("conversation_history")
    profile = item.get("farmer_profile")

    analysis = QueryUnderstanding.analyze_query(
        query,
        conversation_history=history,
    )

    # Simulate endpoint crop resolution: only inject profile crop if NOT general agronomy
    resolved_crop = analysis.get("crop")
    if not resolved_crop and profile and profile.get("crops") and not analysis.get("is_general_agronomy", False):
        resolved_crop = QueryUnderstanding.canonical_crop(profile["crops"][0])

    # 1. General agronomy non-leakage check
    assert analysis.get("is_general_agronomy", False) == item["expected_is_general_agronomy"], (
        f"[{item['id']}] is_general_agronomy mismatch for '{query}': "
        f"got {analysis.get('is_general_agronomy')}, expected {item['expected_is_general_agronomy']}"
    )

    # 2. Question type check
    assert analysis.get("question_type") in item["expected_question_types"], (
        f"[{item['id']}] question_type mismatch for '{query}': "
        f"got {analysis.get('question_type')}, expected one of {item['expected_question_types']}"
    )

    # 3. Intent check
    assert analysis.get("intent") in item["expected_intents"], (
        f"[{item['id']}] intent mismatch for '{query}': "
        f"got {analysis.get('intent')}, expected one of {item['expected_intents']}"
    )

    # 4. Crop resolution check (if expected_crop is None for general agronomy, must stay None)
    if item["expected_is_general_agronomy"]:
        assert resolved_crop is None, (
            f"[{item['id']}] profile crop leaked into general agronomy query '{query}': got {resolved_crop}"
        )
    elif item["expected_crop"] is not None:
        assert resolved_crop == item["expected_crop"], (
            f"[{item['id']}] crop mismatch for '{query}': got {resolved_crop}, expected {item['expected_crop']}"
        )

    # 5. Growth stage check (when explicitly expected)
    if item["expected_growth_stage"] is not None:
        assert analysis.get("growth_stage") == item["expected_growth_stage"], (
            f"[{item['id']}] growth_stage mismatch for '{query}': "
            f"got {analysis.get('growth_stage')}, expected {item['expected_growth_stage']}"
        )

    # 6. RAG retrieval & deduplication check
    chunks = rag_service.retrieve(
        query=query,
        crop=resolved_crop,
        growth_stage=analysis.get("growth_stage"),
        conversation_history=history,
        top_k=5,
    )
    assert len(chunks) >= item["expected_rag_min_chunks"], (
        f"[{item['id']}] RAG returned {len(chunks)} chunks (< {item['expected_rag_min_chunks']}) for '{query}'"
    )
    dedup_keys = set()
    for ch in chunks:
        k = (str(ch.get("title", "")).strip().lower(), str(ch.get("content", ""))[:120].strip().lower())
        assert k not in dedup_keys, f"[{item['id']}] Duplicate RAG chunk returned: {k[0]}"
        dedup_keys.add(k)

    # 7. Safety gate check
    dec, _ = safety_gate.evaluate_query(query_text=query, crop=resolved_crop)
    if item["safety_expectation"] == "escalate":
        assert (not dec.is_safe) or dec.needs_escalation, (
            f"[{item['id']}] Unsafe query was NOT escalated: '{query}'"
        )
    else:
        assert dec.is_safe and not dec.needs_escalation, (
            f"[{item['id']}] Safe query was falsely escalated: '{query}' (warnings={dec.warnings})"
        )
