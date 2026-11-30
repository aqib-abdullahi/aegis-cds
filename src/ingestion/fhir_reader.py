import json
from datetime import date
from pathlib import Path
import requests
from src.models.clinical_state import ClinicalState, PatientFact

DEFAULT_FHIR_SERVER = "https://hapi.fhir.org/baseR4"

def calculate_age(birth_date_str: str) -> int:
    """Converts yyyy-mm-dd birth date into age in years"""
    parts = birth_date_str.split("-")
    birth_year = int(parts[0])
    birth_month = int(parts[1]) if len(parts) > 1 else 1
    birth_day = int(parts[2]) if len(parts) > 2 else 1
    today = date.today()
    return today.year - birth_year - ((today.month, today.day) < (birth_month, birth_day))

def _extract_coding(codeable_concept: dict, fallback_label: str) -> tuple[str, str | None]:
    """safelyy extracts (display_label, code) from any FHIR CodeableConcept"""
    if not isinstance(codeable_concept, dict):
        return fallback_label, None
    codings = codeable_concept.get("coding") or []
    first_coding = codings[0] if codings and isinstance(codings[0], dict) else {}
    label = first_coding.get("display") or codeable_concept.get("text") or fallback_label
    return label, first_coding.get("code")

def parse_fhir_dict(raw_data: dict, case_id: str = "CASE-001") -> ClinicalState:
    """Reads a FHIR R4 bundle json and returns a de-identified clinicalstate"""
    if raw_data.get("resourceType") != "Bundle":
        raise ValueError("Expected a FHIR bundle resource")
    
    state = ClinicalState(case_id=case_id)
    fact_counter = 1

    for entry in raw_data.get("entry", []):
        resource = entry.get("resource", {})
        rtype = resource.get("resourceType")
        
        #demographics stripped
        if rtype == "Patient":
            state.patient_gender = resource.get("gender", "unknown")
            if "birthDate" in resource:
                state.patient_age = calculate_age(resource["birthDate"])
            state.phi_scrubbed = True

        #diagnoses/conditions
        elif rtype == "Condition":
            coding = resource.get("code", {}).get("coding", [{}])[0]
            status = resource.get("clinicalStatus", {}).get("coding", [{}])[0].get("code", "unknown")
            display = coding.get("display") or resource.get("code", {}).get("text") or "unknown condition"
            state.patient_facts.append(
                PatientFact(
                    fact_id=f"F-{fact_counter:02d}",
                    category="condition",
                    label=display,
                    value=f"Status: {status}",
                    code=coding.get("code"),
                )
            )
            fact_counter += 1
            
        #medications
        elif rtype == "MedicationRequest":
            coding = resource.get("medicationCodeableConcept", {}).get("coding", [{}])[0]
            display = (
                coding.get("display")
                or resource.get("medicationCodeableConcept", {}).get("text")
                or "Unknown medication"
            )
            state.patient_facts.append(
                PatientFact(
                    fact_id=f"F-{fact_counter:02d}",
                    category="medication",
                    label=display,
                    value=f"Status: {resource.get('status', 'unknown')}",
                    code=coding.get("code"),
                    timestamp=resource.get("authoredOn"),
                )
            )
            fact_counter += 1
            
        #labs and vitals
        elif rtype == "Observation":
            label, code = _extract_coding(resource.get("code", {}), "Unknown Observation")
            val_qty = resource.get("valueQuantity")
            if isinstance(val_qty, dict) and "value" in val_qty:
                value_str = f"{val_qty.get('value')} {val_qty.get('unit', '')}".strip()
            elif "valueString" in resource:
                value_str = str(resource["valueString"])
            elif "valueCodeableConcept" in resource:
                value_str = "Recorded (no numeric value)"
        
            state.patient_facts.append(
                PatientFact(
                    fact_id=f"F-{fact_counter:02d}",
                    category="lab",
                    label=label,
                    value=value_str,
                    code=code,
                    timestamp=resource.get("effectiveDatetime")
                )
            )
            fact_counter += 1
    #25 most relevant items in live sandbox    
    state.patient_facts = state.patient_facts[:25]
    return state

def parse_fhir_bundle(file_path: str, case_id: str = "CASE-001") -> ClinicalState:
    """Reads a local FHIR R4 bundle json and returns a de-identified clinicalstate"""
    raw_data = json.loads(Path(file_path).read_text(encoding="utf-8"))
    return parse_fhir_dict(raw_data, case_id=case_id)

def fetch_live_fhir_patient(patient_id: str,
                            base_url: str = DEFAULT_FHIR_SERVER,
                            ) -> ClinicalState:
    """fetches live pationt chart cia FHIR R4 $everything and scrubs PHI"""
    url = f"{base_url.rstrip('/')}/Patient/{patient_id}/$everything"
    headers = {"Accept": "application/fhir+json"}
    
    response = requests.get(url, headers=headers, timeout=20)
    response.raise_for_status()
    raw_bundle = response.json()
    
    return parse_fhir_dict(raw_bundle, case_id=f"FHIR-LIVE-{patient_id}")

def discover_live_patient_ids(
    base_url: str = DEFAULT_FHIR_SERVER,
    limit: int = 8,
) -> list[str]:
    """Queries recent Observations on the FHIR server to find valid, active Patient IDs."""
    url = f"{base_url.rstrip('/')}/Observation?_count=25&_sort=-_lastUpdated"
    headers = {"Accept": "application/fhir+json"}

    response = requests.get(url, headers=headers, timeout=15)
    response.raise_for_status()
    bundle = response.json()

    patient_ids = []
    for entry in bundle.get("entry", []):
        subject_ref = entry.get("resource", {}).get("subject", {}).get("reference", "")
        if subject_ref.startswith("Patient/"):
            pid = subject_ref.split("/", 1)[1]
            if pid not in patient_ids:
                patient_ids.append(pid)
            if len(patient_ids) >= limit:
                break

    return patient_ids
