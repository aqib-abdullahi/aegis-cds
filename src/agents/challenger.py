import os
from google import genai
from google.genai import errors, types
from pydantic import BaseModel
from src.models.clinical_state import ClinicalCritique, ClinicalState


class CritiqueList(BaseModel):
    """Wrapper schema for structured LLM output"""
    critiques: list[ClinicalCritique]
    

SYSTEM_PROMPT = """
You are an adversarial Clinical Challenger (Red-Team Reviewer) inside a safety-first decision support system.
Your sole responsibility is to stress-test the Case Synthesis Agent's hypotheses BEFORE a human doctor sees them.

STRICT RULES:
1. Actively look for flaws in reasoning: premature closure, missing baseline labs, potential pre-analytical lab artifacts (e.g., hemolysis), or unintended harms of abruptly stopping a medication.
2. Ground every challenge in the patient's actual facts and the retrieved clinical guidelines.
3. Assign sequential IDs starting with C-01, C-02, etc.
4. For every critique, specify concrete 'missing_data_needed' (e.g., 12-lead ECG, prior creatinine trend, specimen hemolysis index, blood pressure reading) that a human clinician must check.
5. Mark severity as 'high' if acting on the unchallenged hypothesis could cause patient harm or misdiagnosis.
"""

FREE_MODELS = [
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.6-flash"
]


def run_challenger_critique(state: ClinicalState) -> ClinicalState:
    """Stress-tests initial hypotheses and populates challenger_critiques"""
    if not state.phi_scrubbed:
        raise RuntimeError("SAFETY BLOCK: Patient data is not de-identified.")
    
    if not state.initial_hypotheses or not state.retrieved_evidence:
        raise RuntimeError("PIPELINE ERROR: Challenger requires both hypotheses and retrieved evidence")
    
    if not os.environ.get("GEMINI_API_KEY"):
        raise RuntimeError("Missing GEMINI_API_KEY environment variable.")
    
    promp_payload = (
        f"Patient: {state.patient_age}-year-old {state.patient_gender}\n"
        f"Patient Facts:\n{[f.model_dump() for f in state.patient_facts]}\n\n"
        f"Initial hypotheses to challenge:\n{[h.model_dump() for h in state.initial_hypotheses]}\n\n"
        f"Retrieved Clinical Guidelines:\n{[e.model_dump() for e in state.retrieved_evidence]}"
    )
    
    client = genai.Client()
    last_error = None
    
    for model_name in FREE_MODELS:
        try:
            print(f"[Clinical Challenger] Trying model: {model_name}...")
            response = client.models.generate_content(
                model=model_name,
                contents=promp_payload,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    response_mime_type="application/json",
                    response_schema=CritiqueList,
                    temperature=0.2,
                ),
            )
            parsed = CritiqueList.model_validate_json(response.text)
            
            #verification target_hypotheses_id values actually exist
            valid_h_ids = {h.hypothesis_id for h in state.initial_hypotheses}
            for critique in parsed.critiques:
                if critique.target_hypothesis_id not in valid_h_ids:
                    raise ValueError(
                        f"TRACEABILITY ERROR: Critique {critique.critique_id} targets unknown hypothesis '{critique.target_hypothesis_id}"
                    )
            state.challenger_critiques = parsed.critiques
            return state
        
        except errors.APIError as err:
            print(f"[Clinical Challenger] {model_name} unavailable ({err.code}), trying fallback...")
            last_error = err
            
    raise RuntimeError(f"All free-tier models failed. Last error: {last_error}")
            