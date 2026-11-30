import json
from datetime import datetime
import streamlit as st

from src.ingestion.fhir_reader import (
    DEFAULT_FHIR_SERVER,
    discover_live_patient_ids,
    fetch_live_fhir_patient,
    parse_fhir_bundle
)
from src.agents.case_analyst import run_case_synthesis
from src.agents.evidence_retriever import run_evidence_retrieval
from src.agents.challenger import run_challenger_critique
from src.agents.synthesizer import run_traceable_synthesis


st.set_page_config(
    page_title="Aegis-CDS: Safety-first clinical Decision Support",
    page_icon="",
    layout="wide",
)

#header
st.title("Aegis-CDS: Multi-agent clinical Decision Support")
st.caption(
    "Safet-first multi-agent clinical reasoning/FHIR R4 compatibility/"
    "verification with human-in-the-loop audit"
)

#sidebar
with st.sidebar:
    st.header("1. EHR / FHIR Data Source")
    source_mode = st.radio(
        "Select Patient Record Source:",
        ["Local synthetic bundle (Hyperkalemia Trap)", "Live HAPI FHIR R4 Sandbox"]
    )
    
    fhir_server = DEFAULT_FHIR_SERVER
    live_patient_id = "example"
    
    # if source_mode == "Live HAPI FHIR R4 Sandbox":
    #     fhir_server = st.text_input("FHIR R4 Base URL", value=DEFAULT_FHIR_SERVER)
    #     live_patient_id = st.text_input(
    #         "FHIR Patient ID",
    #         value="example"            ,
    #         help="Try 'example' or any valid Patient ID on hapi.fhir.org/baseR4",
    #     )
    
    if source_mode == "Live HAPI FHIR R4 Sandbox":
        fhir_server = st.text_input("FHIR R4 Base URL", value=DEFAULT_FHIR_SERVER)

        if st.button("Find Active Patients on Server", use_container_width=True):
            try:
                found_ids = discover_live_patient_ids(fhir_server.strip())
                st.session_state.discovered_ids = found_ids
                if found_ids:
                    st.success(f"Found {len(found_ids)} active patients!")
                else:
                    st.warning("No linked patients returned; try entering an ID manually.")
            except Exception as err:
                st.error(f"Discovery failed: {err}")

        discovered = st.session_state.get("discovered_ids", [])
        if discovered:
            live_patient_id = st.selectbox("Select Discovered Patient ID", discovered)
        else:
            live_patient_id = st.text_input(
                "Or Enter FHIR Patient ID",
                value="",
                placeholder="Click 'Find Active Patients' above",
            )

    run_btn = st.button("Run Analysis", type="primary", use_container_width=True)
    
    st.divider()
    st.markdown("Active Safety Guardrails:")
    st.markdown("Deterministic PHI Scrubbing")
    st.markdown("Vetted Guideline Grounding")
    st.markdown("Red-Team Challenger Critique")
    st.markdown("Zero-Orphan Citation Gate")
    
#session state init
if "clinical_state" not in st.session_state:
    st.session_state.clinical_state = None
if "clinician_decisions" not in st.session_state:
    st.session_state.clinician_decisions = {}

#pipeline execution
if run_btn:
    st.session_state.clinician_decisions = {}
    with st.status("Running Aegis-CDS multi-agent pipeline...", expanded=True) as status:
        try:
            if source_mode == "Local synthetic bundle (hyperkalemia trap)":
                st.write("Ingesting local FHIR R4 bundle and scrubbing PHI...")
                state = parse_fhir_bundle("data/sample_patient.json", case_id="CASE-001")
            else:
                st.write(f"fetching live Patient/{live_patient_id}/$everything from {fhir_server}...")
                state = fetch_live_fhir_patient(live_patient_id.strip(), base_url=fhir_server.strip())
                
            st.write("Agent 1 (Case Analyst): Synthesizing clinical hypotheses...")
            state = run_case_synthesis(state)
            
            st.write("Agent 2 (Evidence Retriever): matching vetted clinical guidelines...")
            state = run_evidence_retrieval(state)
            
            st.write("Agent 3 (Clinical Challenger): Stress-testing reasoning & checking gaps...")
            state = run_challenger_critique(state)

            st.write("Agent 4 (Synthesizer and Safety Gate): Reconciling & verifying citations...")
            state = run_traceable_synthesis(state)

            st.session_state.clinical_state = state
            status.update(label="Analysis Complete and Safety Gate Passed!", state="complete", expanded=False)
        
        except Exception as exc:
            status.update(label="Pipeline Halted", state="error", expanded=True)
            st.error(f"Execution blocked: {exc}")
            
#main screen clinical workstation
state = st.session_state.clinical_state

if state is None:
    st.info("select a FHIR data source in the sidebar and click 'Run Analysis' to begin")
else:
    left_col, right_col = st.columns([1, 1.5], gap="large")
    
    #left panel: scrubbed EHR chart
    with left_col:
        st.subheader("patient chart (de-identified)")
        c1, c2, c3 = st.columns(3)
        c1.metric("CASE ID", state.case_id)
        c2.metric("Age/Sex", f"{state.patient_age or '?'}y / {state.patient_gender or '?'}")
        c3.metric("PHI Scrubbed", "YES" if state.phi_scrubbed else "NO")
        
        if not state.patient_facts:
            st.warning("No clinical facts (condictions, medication, observations) found in this FHIR bundle.")
        else:
            fact_lookup = {f.fact_id: f for f in state.patient_facts}
            for category_name, title in [
                ("condition", "Active conditions"),
                ("medication", "medications"),
                ("lab", "labs and observations")
            ]:
                items = [f for f in state.patient_facts if f.category == category_name]
                if items:
                    st.markdown(f"**{title}**")
                    for item in items:
                        code_tag = f" '{item.code}'" if item.code else ""
                        st.markdown(f"'[{item.fact_id}]' {item.label}{code_tag}  {item.value}")
                        
    #right panel: traceable decision supporrt and human review
    with right_col:
        st.subheader("Traceable Clinical Recommendations")            
        
        brief = state.final_brief
        if brief and brief.safety_gate_passed:
            st.success("DETERMINISTIC SAFETY GATE PASSED: All claims verified against facts adn guidelines")
            st.markdown(f"Executive Summary: {brief.clinical_summary}")
            
            evidence_lookup = {e.evidence_id: e for e in state.retrieved_evidence}
            critique_lookup = {c.critique_id: c for c in state.challenger_critiques}
            fact_lookup = {f.fact_id: f for f in state.patient_facts}
            
            for rec in brief.recommendations:
                with st.container(border=True):
                    top_r1, top_r2 = st.columns([3, 1])
                    top_r1.markdown(f"'{rec.recommendation_id}' : {rec.proposed_action}")
                    top_r2.caption(f"Priority: '{rec.priority}'")
                    st.write(rec.rationale)
                    
                    with st.expander("View Traceabilityy Receipts (Facts, Guidelines and Challenger Critique)"):
                        st.markdown("1. Linked Patient facts: ")
                        for fid in rec.linked_fact_ids:
                            f_obj = fact_lookup.get(fid)
                            if f_obj:
                                st.markdown(f"- '[{fid}]' {f_obj.label}: '{f_obj.value}'")
                                
                        st.markdown("2. Linked Clinical Evidence: ")
                        for eid in rec.linked_evidence_ids:
                            e_obj = evidence_lookup.get(eid)
                            if e_obj:
                                st.markdown(f"- '{eid}' {e_obj.source}: \"{e_obj.excerpt}\"*")
                                
                        
                        st.markdown("3. Challenger Objection Resolved: ")
                        c_id = getattr(rec, "addressed_critique_id", None) or getattr(rec, "addressed_critique_ids", None)
                        if isinstance(c_id, list):
                            c_id = c_id[0] if c_id else None
                        c_obj = critique_lookup.get(c_id)
                        if c_obj:
                            st.warning(
                                f"'[{c_obj.critique_id}]' ({c_obj.critique_type}; Severity: {c_obj.severity.upper()}):"
                            )
                    
                    #human in the loop buttons
                    b1, b2, b3 = st.columns([1, 1, 2])
                    if b1.button("Accept", key=f"acc_{rec.recommendation_id}"):
                        st.session_state.clinician_decisions[rec.recommendation_id] = {
                            "decision": "ACCEPTED",
                            "timestamp": datetime.now().isoformat(),
                        }
                    if b2.button("Reject", key=f"rej_{rec.recommendation_id}"):
                        st.session_state.clinician_decisions[rec.recommendation_id] = {
                            "decision": "REJECTED",
                            "timestamp": datetime.now().isoformat(),
                        }
                    decision = st.session_state.clinician_decisions.get(rec.recommendation_id)
                    if decision:
                        b3.info(f"Clinician status: {decision['decision']}")
                    
            #missing data checklist
            if brief.missing_information_checklist:
                st.markdown("Missing Clinical Information Checklist")
                for item in brief.missing_information_checklist:
                    st.checkbox(item, key=f"chk_{item}")
                    
            
            #full multi agent audit log
            with st.expander("Multi-Agent Audit Log (JSON)"):
                st.code(state.model_dump_json(indent=2), language="json")