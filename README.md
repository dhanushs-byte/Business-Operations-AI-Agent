# Week 8 Day 4 – Business Operations AI Agent

A runnable implementation of both uploaded assignment PDFs: six tools + agent core, human-in-the-loop approvals, resumable state, audit trail, history endpoints, tests, and PDF export.

## 1. Setup (Windows PowerShell / VS Code)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

SQLite is the default, so the project runs without installing PostgreSQL. It seeds sample March sales (North 180000, South 142000, West 160000) and one CRM customer. For PostgreSQL, create a database, set `DATABASE_URL` in `.env` to `postgresql://username:password@localhost:5432/ops_agent`, then run the app. The sales tool uses fixed parameterized SQL templates and never accepts SQL from the model.

## 2. Start the API

```powershell
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs. Use POST `/runs` with `{"goal":"Summarise March sales and draft an email to the sales head"}`. The agent runs the read-only sales query, pauses before the email action, and returns a `pending_action_id`. POST `/actions/{id}/approve` or `/actions/{id}/reject` with `{"reviewer":"Priya","reason":"Reviewed"}`. The agent resumes from saved state. GET `/runs` lists history; GET `/runs/{id}` returns the detailed audit trail.

## 3. Run the demos and tests

```powershell
python run_demo.py
pytest -v
```

The demo shows one approved run and one rejected run. It also exports a PDF under `reports/`. The six tools are independently tested in `tests/test_tools.py`; security, agent approval, and API history are covered in other test files.

## 4. Five sample goals

1. `Summarise March sales by region`
2. `What is our leave policy?`
3. `What is today's USD/INR rate?`
4. `Summarise March sales and draft an email to the sales head`
5. `Update the CRM customer record`

The planner is deterministic so the capstone can be demonstrated without an LLM key. Replace `app/planner.py` with an LLM planner when connecting a model; keep the same output contract: a list of `{tool, arguments}` objects. Tool schemas and risk levels are in `tools/registry.py`.

## 5. Architecture

- `tools/business_tools.py`: six tool implementations. `query_sales_db` only supports month and optional region filters; no raw SQL input.
- `tools/registry.py`: tool descriptions, JSON schemas, risk levels, approval flags.
- `app/agent.py`: run loop, iteration/token limits, state persistence, pause/resume, review decision.
- `app/security.py`: input/output checks and redaction before audit storage.
- `app/audit.py`: step, guard, and approval audit writes.
- `app/main.py`: FastAPI endpoints.
- `app/pdf_export.py`: optional PDF audit report.

## 6. Database tables

`sales`, `crm_customers`, `runs`, `pending_actions`, `agent_steps`, `guard_events`, `approvals`.
`pending_actions.state_json` stores the full serialized agent state needed to resume. Audit text is redacted for email addresses, phone-like values, and credential patterns. This is a teaching/demo guard, not a substitute for a production DLP system.

## 7. Important behavior

- `draft_email` creates a mock draft only; it does not send a real email.
- `update_crm` is a write action and requires reviewer approval.
- Rejected actions are recorded as rejected in the run results; the agent continues to the next planned step.
- The token count is an approximate local estimate, not provider billing tokens.
- Public exchange-rate calls require internet access; failure is returned safely as unavailable.
- The app uses SQLite by default for easy local setup and supports PostgreSQL through `DATABASE_URL`.
