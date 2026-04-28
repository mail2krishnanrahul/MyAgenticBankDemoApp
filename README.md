# AgenticBank — Autonomous Institution Architecture POC

A demonstrable Python implementation of the 6-layer Agentic Enterprise Banking Architecture.
Stateless agents, policy-as-code, real decision traces, and a three-line governance loop — all visible in a live dashboard.

---

## Quick Start

### 1. Set your Anthropic API key

Edit `.env` and replace the placeholder:

```
ANTHROPIC_API_KEY=sk-ant-...
DATABASE_URL=postgresql+asyncpg://postgres@localhost:5432/agentic_bank
```

### 2. Seed the database

```bash
py seed.py
```

### 3. Start the server

```bash
py -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 4. Open the dashboard

```
http://localhost:8000
```

Click **"+ New Workflow"** to launch a pre-built demo scenario.

---

## Demo Scenarios

| Scenario | Customer | Loan | Expected |
|---|---|---|---|
| DEMO-001 | Sarah Mitchell | $650k home loan | APPROVE |
| DEMO-002 | David Walsh | $420k home loan | DECLINE |
| DEMO-003 | Alexandra Petrov | $2.5M loan (PEP) | ESCALATE |
| DEMO-004 | James Nguyen | $480k (self-employed) | APPROVE |
| KYC Screening | Various | Onboarding | PASS/ESCALATE |

---

## Architecture

### 6 Layers

| Layer | What it does |
|---|---|
| L1 Customer Experience | `LoanAdvisorAgent` — goal-oriented orchestrator, synthesises all findings |
| L2 Domain Mesh | 6 specialist agents: Origination, Document Verify, Credit, KYC, Sanctions, AML |
| L3 Durable State | PostgreSQL (`agentic_bank`) — ledger, registry, audit log |
| L4 Data Platform | Mock data + structured documents (simplified for POC) |
| L5 Governance | `ValidatorAgent` (2nd line) + `AuditorAgent` (3rd line) |
| L6 Foundation | FastAPI + asyncio + PostgreSQL — cloud-agnostic |

### 4 Principles in Action

1. **Agents Everywhere** — 8 agents across CX, lending, compliance, and governance
2. **Ledger Principle** — agents are stateless; all state lives in PostgreSQL
3. **Policies as Executable Prompts** — YAML policies compiled into Claude system prompts
4. **Closed Governance Loop** — traces → validation → audit → policy refinement → repeat

---

## Pages

| URL | What you see |
|---|---|
| `/` | Dashboard — workflow runs, live stats, real-time agent event feed |
| `/workflows/{id}` | Step-by-step pipeline visualiser with clickable traces |
| `/governance` | Validator results, audit findings, governance loop health |
| `/policies` | Active policies and their compiled system prompts |

---

## Loan Origination Pipeline

```
Customer Application
  L1: LoanAdvisorAgent          (CX orchestrator)
    L2: LoanOriginationAgent    (eligibility: LVR, DTI, credit score)
    L2: DocumentVerificationAgent (ID, payslips, bank statements)
    L2: CreditAssessmentAgent   (risk band, conditions)
    L2: KYCAgent                (identity + risk classification)
    L2: SanctionsAgent          (OFAC/UN/DFAT screening)
    L2: AMLAgent                (transaction pattern analysis)
  Final Decision: APPROVE / DECLINE / ESCALATE_TO_HUMAN
  L5: ValidatorAgent            (2nd line — runs async after decision)
  L5: AuditorAgent              (3rd line — on-demand via /governance)
```

Every agent call produces a **DecisionTrace** — the full inputs, chain-of-thought reasoning from Claude, confidence score, and structured output — stored permanently in PostgreSQL.

---

## Tech Stack

- **Python 3.9+** + **FastAPI** + **asyncio**
- **Anthropic Claude API** (`claude-sonnet-4-6`) for agent reasoning
- **PostgreSQL** (`agentic_bank` database)
- **SQLAlchemy 2.0** async ORM
- **HTMX + Tailwind CSS** for the dashboard (no build step)
- **Server-Sent Events** for real-time agent activity streaming
- **YAML policies** compiled into LLM system prompts at runtime
