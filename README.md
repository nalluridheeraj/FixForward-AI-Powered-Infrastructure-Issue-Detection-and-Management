# FixForward – AI-Powered Infrastructure Issue Detection and Management

FixForward is an AI-powered platform that identifies, analyzes, prioritizes, and manages public infrastructure issues using multimodal image recognition, natural language processing, and serverless AWS infrastructure.

## Key Capabilities

- **Multimodal AI Image & Text Triage (Google Gemini API)**:
  - Identifies infrastructure hazards from uploaded photos and descriptions (potholes, damaged roads, overflowing garbage bins, broken streetlights, exposed electrical wires, water leaks, damaged sidewalks).
  - Assesses severity (`Critical`, `High`, `Medium`, `Low`), explains potential public safety risks, and recommends corrective actions.
  - Automatically routes incidents to the responsible municipal maintenance department.
- **Duplicate Report Detection & Clustering**:
  - Combines geospatial proximity (Haversine distance), lexical/category matching, and optional Gemini semantic verification to flag duplicate reports.
  - Supports one-click or automatic duplicate merging while boosting the canonical incident's priority score as corroborating reports arrive.
- **Urgency & Public Impact Prioritization**:
  - Computes a transparent `0–100` priority score (`P1 - Critical` through `P4 - Low`) factoring severity, hazard type, sensitive public zones (`school_zone`, `hospital_corridor`, `transit_hub`, etc.), urgency signals, and duplicate count.
- **Cloud-Native AWS Backend**:
  - **Amazon S3**: Encrypted (`AES256`) image storage with presigned upload and view URLs.
  - **Amazon DynamoDB**: Incident persistence with GSIs (`status-priority-index`, `department-priority-index`) and full audit history.
  - **AWS Lambda + API Gateway**: Serverless HTTP API (`template.yaml` via AWS SAM), plus a local filesystem fallback mode for instant offline testing.
- **Interactive Streamlit Portal & Admin Dashboard**:
  - **Citizen Reporting Portal**: Photo upload, location presets/coordinates, instant AI triage report, and duplicate warnings.
  - **Admin Triage Dashboard**: KPI overview, multi-criteria filtering, priority-sorted queue, status/department/crew assignment, priority overrides, duplicate merging, and audit trail.
  - **Analytics & Hotspots**: Department, severity, category, status breakdowns, and spatial map view.

## Architecture

```text
Streamlit UI (src/fixforward/ui/app.py)
   ├── Local / Direct AWS Mode ──► IssueService (src/fixforward/services/issue_service.py)
   └── API Gateway Mode        ──► API Gateway ──► AWS Lambda (lambda_handler.py) ──► IssueService
                                                                                         ├── GeminiIssueAnalyzer (Google Gemini API)
                                                                                         ├── DuplicateDetector (Geo + NLP + Gemini)
                                                                                         ├── Priority Engine (0-100 P1-P4)
                                                                                         ├── S3ImageService (Amazon S3) / LocalImageStore
                                                                                         └── DynamoDBIssueRepository (Amazon DynamoDB) / LocalIssueRepository
```

## Quick Start (Local Mode)

1. **Create a virtual environment and install dependencies:**

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements-dev.txt
   ```

2. **Configure environment variables (optional for offline demo):**

   ```powershell
   Copy-Item .env.example .env
   # Add your GEMINI_API_KEY in .env to enable live Gemini multimodal analysis
   ```

   > Without `GEMINI_API_KEY`, FixForward uses a deterministic offline heuristic fallback so you can test the entire workflow immediately.

3. **Run the Streamlit application:**

   ```powershell
   streamlit run src/fixforward/ui/app.py
   ```

4. **(Optional) Run the local API Gateway emulator (FastAPI):**

   ```powershell
   $env:PYTHONPATH="src"
   uvicorn fixforward.api.local_api:app --reload --port 8000
   ```

5. **(Optional) Seed sample incidents:**

   ```powershell
   python scripts/seed_demo_data.py
   ```

## Deploying to AWS (SAM)

1. Build and deploy with AWS SAM CLI:

   ```bash
   sam build
   sam deploy --guided --parameter-overrides GeminiApiKey="YOUR_GEMINI_API_KEY"
   ```

2. Point Streamlit at your deployed API Gateway endpoint in `.env`:

   ```env
   FIXFORWARD_STORAGE_MODE=api
   FIXFORWARD_API_BASE_URL=https://<api-id>.execute-api.<region>.amazonaws.com
   ```

## Running Tests

```powershell
pytest -v
```

