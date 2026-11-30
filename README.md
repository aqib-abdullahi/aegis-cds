# 🛡️ Aegis-CDS
### Safety-First Multi-Agent Clinical Decision Support System

<p align="center">
  <strong>Grounded Clinical Reasoning · Adversarial Verification · Human Oversight</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white" />
  <img src="https://img.shields.io/badge/Pydantic-v2-E92063" />
  <img src="https://img.shields.io/badge/HL7-FHIR%20R4-orange" />
  <img src="https://img.shields.io/badge/Architecture-Multi--Agent-purple" />
  <img src="https://img.shields.io/badge/UI-Streamlit-FF4B4B?logo=streamlit&logoColor=white" />
</p>

---

## Overview

**Aegis-CDS** is a safety-first, multi-agent clinical decision-support prototype designed to make AI-assisted clinical reasoning more transparent, traceable, and verifiable.

Built around a zero-budget constraint, it combines **HL7 FHIR R4** data ingestion, **Pydantic v2** clinical state modeling, multi-agent reasoning, evidence retrieval, adversarial critique, deterministic verification, and a human-in-the-loop Streamlit interface.

Every recommendation is expected to trace back to:

- **Patient facts (`F-xx`)** — de-identified clinical observations and history.
- **Clinical evidence (`E-xx` / `PMID-xx`)** — retrieved guidelines and scientific literature.
- **Challenger critiques (`C-xx`)** — identified risks, missing information, and clinical uncertainties.

> **Design principle:** A recommendation should not pass simply because it sounds plausible. Its supporting facts, evidence, and unresolved limitations must be inspectable.

## Architecture and Safety gate Schematic

![Aegis-CDS architecture and safety-gate schematic](docs/images/system_architecture.png)

*The schematic summarizes the ingestion path, multi-agent pipeline, safety gate, and technology stack.*

## Core Capabilities

| Capability | What it does |
|---|---|
| FHIR R4 ingestion | Reads local FHIR bundles and can connect to a HAPI FHIR R4 sandbox. |
| PHI scrubbing | Removes or generalizes patient identifiers during ingestion. |
| Multi-agent reasoning | Separates case analysis, evidence retrieval, clinical challenge, and synthesis. |
| Evidence grounding | Uses curated local guidelines and NIH PubMed E-utilities retrieval. |
| Adversarial review | Challenges assumptions and flags missing baselines, observations, and management tradeoffs. |
| Deterministic safety gate | Checks references and unresolved high-severity critiques before display. |
| Human review | Lets clinicians inspect, accept, or reject recommendations. |

## How the Pipeline Works

1. **Ingestion and de-identification** — parse FHIR R4 resources, scrub identifying details, and create patient facts (`F-xx`).
2. **Case analysis** — identify clinical problems and generate hypotheses (`H-xx`) linked to patient facts.
3. **Evidence retrieval** — retrieve relevant local guideline excerpts and PubMed literature (`E-xx` / `PMID-xx`).
4. **Clinical challenge** — stress-test hypotheses and evidence; record critiques (`C-xx`) and missing-data needs.
5. **Synthesis and verification** — generate recommendations (`R-xx`) and run deterministic validation.
6. **Clinician review** — display passing output for inspection and an explicit accept/reject decision.

## Agent Responsibilities

| Agent | Responsibility | Output |
|---|---|---|
| Case Analyst | Synthesizes clinical risks and hypotheses from the de-identified chart. | `H-xx` |
| Evidence Retriever | Retrieves supporting guideline and literature evidence. | `E-xx` / `PMID-xx` |
| Clinical Challenger | Identifies unsupported assumptions, missing baselines, and management tradeoffs. | `C-xx` |
| Traceability Synthesizer & Safety Gate | Builds the final brief and verifies traceability and critique resolution. | `R-xx` |

## Clinical State & Traceability

A single **Pydantic v2 `ClinicalState`** object carries the state of a pipeline run.

| State component | Purpose |
|---|---|
| `patient_facts` | Extracted, de-identified clinical facts. |
| `initial_hypotheses` | Hypotheses linked to supporting fact IDs. |
| `retrieved_evidence` | Evidence records and their linked hypotheses. |
| `challenger_critiques` | Critiques, severity, target hypotheses, and missing-data requirements. |
| `final_brief` | Recommendations, supporting references, missing-information checklist, and review decision. |
| `phi_scrubbed` | Explicit indication that the ingestion scrubbing step has run. |

The intended traceability chain is:

`F-xx` → `H-xx` → (`E-xx` + `C-xx`) → `R-xx` → clinician decision

## Deterministic Safety Gate

The safety gate uses Python validation rather than relying solely on an LLM to approve its own output.

Before a brief can reach the review interface, the implementation checks:

1. **PHI status** — the state indicates that PHI scrubbing has been performed.
2. **Fact references** — every cited `F-xx` identifier exists.
3. **Evidence references** — cited evidence IDs are known and verified.
4. **Critique resolution** — high-severity critiques have been addressed.

A failed check blocks the output and surfaces a validation error. Passing these checks means the configured checks succeeded; it does **not** prove that a recommendation is clinically correct.

## Technology Stack

- **Python** — application logic and orchestration
- **Pydantic v2** — typed clinical state and validation
- **HL7 FHIR R4** — clinical data interoperability
- **Google Gemini** — language-model reasoning
- **NIH PubMed E-utilities** — literature retrieval
- **Streamlit** — clinician review and audit interface
- **JSON** — local guideline storage
- **Pytest** — automated testing

The configured model fallback chain is:

`gemini-3.5-flash-lite` → `gemini-3.6-flash` → `gemini-3.8-flash`

Confirm these model identifiers and availability against the API configuration used by your deployment.

## Repository Structure

```text
aegis-cds/
├── app.py
├── data/
│   └── clinical_guidelines.json
├── src/
│   ├── ingestion/
│   │   └── fhir_reader.py
│   ├── models/
│   │   └── clinical_state.py
│   └── agents/
├── tests/
├── docs/
│   └── images/
│       └── aegis-overview.png
├── requirements.txt
└── README.md
```

*The `agents/` directory is shown at a high level; keep this tree aligned with the files actually present in your repository.*

## Getting Started

### Requirements

- Python 3.10+
- pip
- A Google Gemini API key
- Internet access for live PubMed and FHIR retrieval

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/aegis-cds.git
cd aegis-cds
```

### 2. Create and activate a virtual environment

```bash
python -m venv venv
```

**Linux / macOS**

```bash
source venv/bin/activate
```

**Windows PowerShell**

```powershell
venv\\Scripts\\Activate.ps1
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure the Gemini API key

**Linux / macOS**

```bash
export GEMINI_API_KEY="your_api_key_here"
```

**Windows PowerShell**

```powershell
$env:GEMINI_API_KEY="your_api_key_here"
```

### 5. Run the application

```bash
streamlit run app.py --logger.level=error
```

## Clinician Review Workflow

1. Select a local FHIR R4 bundle or connect to the public HAPI FHIR R4 sandbox.
2. Inspect the de-identified chart, extracted conditions, labs, and observations.
3. Expand recommendation receipts to inspect linked facts, evidence, critiques, and missing information.
4. Record an accept/reject decision in the clinician review interface.
5. Inspect or export the JSON audit record.

## Safety, Privacy & Limitations

Aegis-CDS is a prototype for engineering, research, and educational demonstration. It is **not a certified or regulated medical device** and must not be used as a substitute for professional medical judgment, diagnosis, or treatment.

PHI scrubbing during ingestion does not by itself guarantee that sensitive information is removed from every downstream prompt, log, or external service. Real-world use would require additional privacy, security, clinical validation, and regulatory safeguards.

## Project Direction

Aegis explores how AI systems can be designed to expose the basis and limitations of their conclusions—not merely generate plausible answers.

The project focuses on:

- Traceable AI-generated reasoning
- Multi-agent orchestration
- Adversarial evaluation
- Deterministic safeguards around probabilistic systems
- Structured clinical knowledge representation
- Human-centered decision support

---

<p align="center">
  <strong>Trust through traceability, verification, and human oversight.</strong>
</p>
