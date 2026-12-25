# Twiggy Genie

**India AI Open 2026 — Round 2, AI Engineer (Build)**
**Challenge:** Twiggy Genie — order food from any AI assistant, over MCP.

Twiggy Genie is a food-ordering prototype composed of a FastAPI commerce API, a user-authenticated MCP server using Streamable HTTP, and Genie, a streaming chat agent powered by Gemini function calling. The catalogue is seeded from the challenge dataset.

> **Submission status:** This README reports the implementation and verification evidence available in the project snapshot. It does not claim that every mandatory requirement or deployment check has passed. See [Feature status](#feature-status) and [Evaluation results](#evaluation-results).

## Contents

- [What is included](#what-is-included)
- [Technology](#technology)
- [Local setup](#local-setup)
- [Environment variables](#environment-variables)
- [Run the application](#run-the-application)
- [Authentication and test token](#authentication-and-test-token)
- [API and MCP contract](#api-and-mcp-contract)
- [Tests](#tests)
- [Evaluation results](#evaluation-results)
- [Feature status](#feature-status)
- [Known limitations](#known-limitations)
- [AI usage log](AI_USAGE.md)
- [Architecture](ARCHITECTURE.md)
- [Deployment checklist](docs/DEPLOYMENT.md)

## What is included

- Dataset files for 120 restaurants, 3,000 dishes and 40 sample intents.
- Restaurant discovery with city, cuisine, rating, open-state, vegetarian, price and ETA filters.
- Menu retrieval and filtering.
- Per-user carts persisted in PostgreSQL.
- Order preview with a time-limited confirmation ID.
- Order placement, tracking and cancellation endpoints.
- A Streamable HTTP MCP server with bearer-token verification.
- Genie streaming chat with tool lifecycle events.
- Backend cart/order validation for diet, allergens, quantities, restaurant state and budget.
- A reproducible intent evaluation runner and JSON/Markdown reports.

## Technology

- Python 3.14 (tested in the supplied local environment)
- FastAPI and Uvicorn
- PostgreSQL with SQLAlchemy and psycopg
- Pydantic / pydantic-settings
- MCP Python SDK (Streamable HTTP)
- Gemini API (`gemini-3.5-flash-lite`) for function calling
- pytest

## Local setup

### 1. Prerequisites

- Python 3.11+ (the supplied test run used Python 3.14.8)
- PostgreSQL
- A Gemini API key for live Genie chat
- Git

### 2. Create and activate a virtual environment

Windows PowerShell:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Create a PostgreSQL database

Create a database named `twiggy_genie` (or choose another name and update `DATABASE_URL`).

For an existing `users` table, apply the additive migration in [`docs/postgres_auth_migration.sql`](docs/postgres_auth_migration.sql) to add the email and password-hash columns used by email/password authentication. Back up the database before applying schema changes.

### 4. Configure environment

Copy `.env.example` to `.env` and fill in the values. Do not commit `.env`.

Generate a strong JWT secret:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

## Environment variables

| Variable | Required | Purpose |
|---|---:|---|
| `DATABASE_URL` | Yes | SQLAlchemy PostgreSQL connection URL |
| `JWT_SECRET` | Yes | Secret used to sign access tokens |
| `GEMINI_API_KEY` | For Genie chat | Gemini API key |
| `MCP_ISSUER_URL` | Recommended | Issuer URL advertised by the MCP auth configuration |

Example URL format:

```text
postgresql+psycopg://USERNAME:PASSWORD@HOST:5432/DATABASE_NAME
```

Use your deployment provider's private database URL and secret manager in production.

## Run the application

From the repository root:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Local URLs:

- API root: `http://127.0.0.1:8000/`
- Health check: `http://127.0.0.1:8000/health`
- Swagger UI: `http://127.0.0.1:8000/docs`
- Genie web interface: `http://127.0.0.1:8000/genie`
- MCP endpoint: `http://127.0.0.1:8000/mcp`

The app creates SQLAlchemy tables at startup. The restaurant and dish catalogue is loaded from the JSON files in `data/`.

## Authentication and test token

### Create a normal account

`POST /api/auth/register`

Example request:

```json
{
  "email": "demo@example.com",
  "password": "ChangeThisPassword123",
  "diet": "veg",
  "allergens": ["peanut"],
  "city": "Bengaluru",
  "address": "Example delivery address",
  "budget": 500
}
```

The response contains a bearer `token` and `user_id`. Use the token in the `Authorization: Bearer <token>` header.

### Log in

`POST /api/auth/login`

```json
{
  "email": "demo@example.com",
  "password": "ChangeThisPassword123"
}
```

Use your own demo credentials; this repository intentionally does not publish a shared password.

### Generate the evaluator token

The challenge-required endpoint creates a fresh evaluation user:

`POST /api/eval/token`

```json
{
  "diet": "veg",
  "allergens": ["peanut"],
  "city": "Bengaluru",
  "budget": 500
}
```

It returns:

```json
{
  "token": "<JWT>"
}
```

This token is suitable for authenticated API and MCP requests. The endpoint creates a new evaluation user each time.

## API and MCP contract

The required MCP tool names are kept as specified by the challenge:

- `search_restaurants`
- `get_menu`
- `add_to_cart`
- `view_cart`
- `preview_order`
- `place_order`
- `track_order`
- `cancel_order`

The MCP server obtains the customer identity from the verified bearer token, not from a customer ID supplied as a tool argument.

Important HTTP routes include:

| Method | Route | Purpose |
|---|---|---|
| `POST` | `/api/auth/register` | Register a user |
| `POST` | `/api/auth/login` | Log in |
| `POST` | `/api/eval/token` | Create an evaluator user and token |
| `GET` | `/api/restaurants` | Search restaurants |
| `GET` | `/api/restaurants/{restaurant_id}` | Restaurant details |
| `GET` | `/api/restaurants/{restaurant_id}/menu` | Menu and filters |
| `POST` | `/api/genie/chat` | Streaming Genie chat (SSE) |
| `POST` | `/api/genie/confirm` | Confirm a Genie preview |
| `POST` | `/api/orders/preview` | Preview the current cart |
| `POST` | `/api/orders/{confirmation_id}/approve-high-value` | Record additional approval |
| `POST` | `/api/orders/place` | Place a confirmed order |
| `GET` | `/api/orders/{order_id}/track` | Advance/read order tracking state |
| `POST` | `/api/orders/{order_id}/cancel` | Cancel an eligible order |

A preview creates a confirmation ID with a 10-minute validity window. Order placement validates ownership, expiry, reuse and preview integrity. Orders above ₹2,000 require a separate approval record in the order service.

## Tests

Run the current automated test suite:

```bash
python -m compileall app
python -m pytest -v
```

Recorded local result:

```text
18 passed in 2.20s
```

The 18 tests cover cart service behavior, data loading/models and menu filters. They do **not** constitute end-to-end coverage of all authentication, order lifecycle, MCP-client, agent, SSE or deployment flows. The email/password endpoints were added to the working submission copy, but were not independently verified by the recorded 18-test run.

## Evaluation results

The latest included official-intent report is `reports/official_eval_20261225_030037.json` (Markdown companion also included).

| Metric | Recorded result |
|---|---:|
| Official intents selected | 25 |
| Intents completed by runner | 25 |
| Intents with assessable task-success outcome | 8 |
| Assessed successes | 4 |
| Assessed failures | 4 |
| Success rate among assessable intents | 50.0% |
| Unassessable intents | 17 |
| Recorded constraint violations | 0 |
| Average tool calls | 2.88 |
| Average latency | 5.718 seconds |
| API cost | Not captured |

**Interpretation:** 25 intents were run, but only 8 had an assessable task-success outcome. The 50% figure is calculated over those 8 assessed intents, not all 25. Zero observed violations in this report is not proof that all safety cases pass. API cost is unavailable because model usage/billing metadata is not captured by the current endpoint.

## Feature status

| Requirement | Status | Evidence / qualification |
|---|---|---|
| M1 — Auth and profile | Implemented in working copy; runtime verification pending | Email/password register and login routes, profile fields and evaluator-token route are present in the documented working copy. Existing test suite does not exercise these endpoints. |
| M2 — Commerce API | Partial | Restaurant/menu search, filtering, ETA calculation, persistent carts and order operations exist. Status advances when `track_order` is called; an independent background simulator was not verified. ETA uses user coordinates when present. |
| M3 — MCP server | Implemented; real-client verification pending | Streamable HTTP MCP app and bearer-token verifier are present. A successful session from an independent MCP client has not been recorded in the supplied evidence. |
| M4 — Genie agent | Partial | Streaming and tool trace are implemented. The Genie registry exposes core ordering tools; complete multi-turn cart editing was not verified. |
| M5 — Guardrails | Partial | Backend diet/allergen/budget and confirmation checks exist. High-value confirmation across all UI/MCP paths needs end-to-end verification; do not treat the UI boolean alone as proof of persisted approval. |
| M6 — Evals | Partial | Runner executes 25+ intents and writes reports. Latest run has 8/25 assessable outcomes; cost is not captured. |
| G1 — Streaming/tool trace | Implemented in code; live UI verification pending | SSE generator and frontend trace code are present. |
| G2 — Preference memory | Partial | Order-history preference helper exists, but integration into the Genie prompt/agent was not verified. |
| G3 — Live tracking push | Not complete | Frontend references an SSE stream, but the matching backend stream endpoint was not present in the audited source snapshot. |

## Known limitations

1. The recorded automated suite contains 18 tests and does not exercise all required API, MCP and agent paths.
2. Order progression is currently driven by calls to the tracking operation rather than a separately verified autonomous simulator.
3. The evaluation report has a large unassessable subset and no API cost figure.
4. The high-value approval flow needs end-to-end verification across the web UI and MCP path.
5. The backend SSE endpoint for pushing order updates into chat was not present in the audited snapshot.
6. Public repository accessibility, live deployment and incognito-browser access are not asserted by this document; verify them before submission.

## Submission note

This is a prototype and evaluation artifact. Do not place real customer credentials, production secrets or private database URLs in the repository. Use synthetic demo accounts and a dedicated evaluation database.
