from src.models.clinical_state import ClinicalState


def validate_traceable_brief(state: ClinicalState) -> None:
    """
    deterministic safety validator which raises ValueError and blocks output
    if any claim lacks valid traceability or ignores a high-severity challenger critique.
    """
    if not state.phi_scrubbed:
        raise ValueError("SAFETY GATE FAILED: Patient PHI wasn't scrubbed.")
    if not state.final_brief or not state.final_brief.recommendations:
        raise ValueError("SAFETY GATE FAILED: Final brief contains no recommendations.")
    
    valid_facts = {f.fact_id for f in state.patient_facts}
    valid_evidence = {e.evidence_id for e in state.retrieved_evidence}
    valid_critiques = {c.critique_id for c in state.challenger_critiques}
    high_severity_critiques = {
        c.critique_id for c in state.challenger_critiques if c.severity  == "high"
    }
    
    addressed_critiques = set()
    
    for rec in state.final_brief.recommendations:
        #every recommendation has to cite at least one fact and one guide and also one guideline
        if not rec.linked_fact_ids:
            raise ValueError(f"SAFETY GATE FAILED: {rec.recommendation_id} has no linked patient facts")
        if not rec.linked_evidence_ids:
            raise ValueError(f"SAFETY GATE FAILED: {rec.recommendation_id} has no linked clinical evidence")
        
        #every cited ID must evidently exist in the state to avoid hallucination
        for fid in rec.linked_fact_ids:
            if fid not in valid_facts:
                raise ValueError(f"SAFETY GATE FAILED: {rec.recommendation_id} cites non-existent fact '{fid}'.")
            
        for eid in rec.linked_evidence_ids:
            if eid not in valid_evidence:
                raise ValueError(f"SAFETY GATE FAILED: {rec.recommendation_id} cites non-existent evidence '{eid}'.")
        
        cid = rec.addressed_critique_ids            
        if cid not in valid_critiques:
            raise ValueError(f"SAFETY GATE FAILED: {rec.recommendation_id} cites non-existent critique '{cid}'.")
        addressed_critiques.add(cid)
            
    #every high-severity challenger objection must be addressed explicitly
    unaddressed_high = high_severity_critiques - addressed_critiques
    if unaddressed_high:
        raise ValueError(
            f"SAFETY GATE FAILED: High-severity challenger critiques were ignored: {sorted(unaddressed_high)}"
        )
    
    state.final_brief.safety_gate_passed = True