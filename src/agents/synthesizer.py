import os
from google import genai
from google.genai import errors, types
from src.models.clinical_state import ClinicalState, TraceableBrief
from src.models.safety_gate import validate_traceable_brief


SYSTEM_PROMPT = """
You are the Traceability & Synthesis Agent inside a human-in-the-loop clinical decision support system.
Your job is to reconcile the Case Synthesis hypotheses, Retrieved Evidence, and Challenger Critiques
into a clear, auditable brief for a reviewing physician.

STRICT RULES:
1. Frame all recommendations as clinical considerations and verification steps for human review—NEVER issue directive orders.
2. Output ONE ClinicalRecommendation for EACH critique in Challenger Critiques (e.g., R-01 for C-01, R-02 for C-02, R-03 for C-03).
3. Put the exact critique ID in 'addressed_critique_id' (e.g., "C-01").
4. Every recommendation MUST include at least one valid 'linked_fact_ids' (e.g., ["F-03"]) and at least one valid 'linked_evidence_ids' (e.g., ["E-01"]).
5. Compile a deduplicated 'missing_information_checklist' from the Challenger's missing data items.
"""

PRIMARY_MODEL_CHAIN = [
    "gemini-3.5-flash-lite",
    "gemini-3.6-flash",
    "gemini-3.8-flash",
]

REPAIR_MODEL_CHAIN = [
    "gemini-3.6-flash",
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
]


def run_traceable_synthesis(state: ClinicalState, max_repair_attempts: int = 2) -> ClinicalState:
    """Synthesizes the full multi-agent trace into a validated TraceableBrief with bounded self-repair."""
    if not os.environ.get("GEMINI_API_KEY"):
        raise RuntimeError("Missing GEMINI_API_KEY environment variable.")

    high_critique_ids = [c.critique_id for c in state.challenger_critiques if c.severity == "high"]

    base_prompt = (
        f"Patient: {state.patient_age}-year-old {state.patient_gender}\n"
        f"Patient Facts:\n{[f.model_dump() for f in state.patient_facts]}\n\n"
        f"Initial Hypotheses:\n{[h.model_dump() for h in state.initial_hypotheses]}\n\n"
        f"Retrieved Evidence:\n{[e.model_dump() for e in state.retrieved_evidence]}\n\n"
        f"Challenger Critiques:\n{[c.model_dump() for c in state.challenger_critiques]}\n\n"
        f"CHECKLIST BEFORE RESPONDING: Create one recommendation for each ID in {high_critique_ids} "
        f"and put that exact ID into 'addressed_critique_id'."
    )

    client = genai.Client()
    repair_feedback = ""

    for attempt in range(1, max_repair_attempts + 1):
        prompt_to_send = base_prompt + repair_feedback
        model_chain = PRIMARY_MODEL_CHAIN if attempt == 1 else REPAIR_MODEL_CHAIN
        last_api_error = None

        for model_name in model_chain:
            try:
                print(f"[Traceability Synthesizer] Attempt {attempt} using {model_name}...")
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt_to_send,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_PROMPT,
                        response_mime_type="application/json",
                        response_schema=TraceableBrief,
                        temperature=0.1,
                    ),
                )
                brief = TraceableBrief.model_validate_json(response.text)
                brief.review_status = "pending_human_clinician_review"
                state.final_brief = brief
                break
            except errors.APIError as err:
                print(f"[Traceability Synthesizer] {model_name} unavailable ({err.code}), trying fallback...")
                last_api_error = err
        else:
            raise RuntimeError(f"All free-tier models failed. Last error: {last_api_error}")

        # Run the deterministic safety gate
        try:
            validate_traceable_brief(state)
            print("[Safety Gate] PASSED: All citations verified and high-severity critiques addressed.")
            return state
        except ValueError as gate_err:
            print(f"[Safety Gate] BLOCKED on attempt {attempt}: {gate_err}")
            if attempt == max_repair_attempts:
                raise
            repair_feedback = (
                f"\n\nYOUR PREVIOUS JSON OUTPUT:\n{state.final_brief.model_dump_json(indent=2)}\n\n"
                f"REJECTED BY DETERMINISTIC SAFETY GATE:\n{gate_err}\n"
                f"Update the recommendations so EVERY ID in {high_critique_ids} has its own recommendation with "
                f"'addressed_critique_id' set to that ID, plus valid 'linked_fact_ids' and 'linked_evidence_ids'."
            )

    return state