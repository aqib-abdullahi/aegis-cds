from src.ingestion.fhir_reader import parse_fhir_bundle
from src.agents.case_analyst import run_case_synthesis
from src.agents.evidence_retriever import run_evidence_retrieval
from src.agents.challenger import run_challenger_critique
from src.agents.synthesizer import run_traceable_synthesis


def run_aegis_pipeline(fhir_bundle_path: str, case_id: str = "CASE-001"):
    print(f"Starting aegis-CDS pipeline for {case_id} ...")
    state = parse_fhir_bundle(fhir_bundle_path, case_id=case_id)
    state = run_case_synthesis(state)
    state = run_evidence_retrieval(state)
    state = run_challenger_critique(state)
    state = run_traceable_synthesis(state)
    return state


if __name__ == "__main__":
    final_stage = run_aegis_pipeline("data/sample_patient.json")
    print("\n ... Final Traceable Brief For Human Cinician Review ...")
    print(final_stage.final_brief.model_dump_json(indent=2))