# Twiggy Genie

**India AI Open 2026 --- Round 2, AI Engineer (Build)**\
**Challenge:** Twiggy Genie --- order food from any AI assistant, over
MCP.

Twiggy Genie is a food-ordering prototype composed of a FastAPI commerce
API, a user-authenticated MCP server using Streamable HTTP, and Genie, a
streaming chat agent powered by Gemini function calling. The catalogue
is seeded from the challenge dataset.

> **Submission status:** This README reports the implementation and
> verification evidence available in the project snapshot. It does not
> claim that every mandatory requirement or deployment check has passed.
> See [Feature status](#feature-status), [Evaluation
> results](#evaluation-results), and [Live
> deployment](#live-deployment).

## Contents

-   [What is included](#what-is-included)
-   [Technology](#technology)
-   [Live deployment](#live-deployment)
-   [Local setup](#local-setup)
-   [Environment variables](#environment-variables)
-   [Run the application](#run-the-application)
-   [Authentication and test token](#authentication-and-test-token)
-   [API and MCP contract](#api-and-mcp-contract)
-   [Tests](#tests)
-   [Evaluation results](#evaluation-results)
-   [Feature status](#feature-status)
-   [Known limitations](#known-limitations)
-   [AI usage log](AI_USAGE.md)
-   [Architecture](ARCHITECTURE.md)
-   [Deployment details](docs/DEPLOYMENT.md)

## What is included

-   Dataset files for 120 restaurants, 3,000 dishes and 40 sample
    intents.
-   Restaurant discovery with city, cuisine, rating, open-state,
    vegetarian, price and ETA filters.
-   Menu retrieval and filtering.
-   Per-user carts persisted in PostgreSQL.
-   Order preview with a time-limited confirmation ID.
-   Order placement, tracking and cancellation endpoints.
-   A Streamable HTTP MCP server with bearer-token verification.
-   Genie streaming chat with tool lifecycle events.
-   Backend cart/order validation for diet, allergens, quantities,
    restaurant state and budget.
-   A reproducible intent evaluation runner and JSON/Markdown reports.

## Technology

-   Python 3.14 (tested in the supplied local environment)
-   FastAPI and Uvicorn
-   PostgreSQL with SQLAlchemy and psycopg
-   Pydantic / pydantic-settings
-   MCP Python SDK (Streamable HTTP)
-   Gemini API (`gemini-3.5-flash-lite`) for function calling
-   pytest
-   Render (web service) and Neon (PostgreSQL hosting)

## Live deployment

  -----------------------------------------------------------------------------------------
  Resource                            URL
  ----------------------------------- -----------------------------------------------------
  Genie customer interface            https://twiggy-genie-ojym.onrender.com/

  API documentation (Swagger)         https://twiggy-genie-ojym.onrender.com/docs

  OpenAPI schema                      https://twiggy-genie-ojym.onrender.com/openapi.json

  Health check                        https://twiggy-genie-ojym.onrender.com/health

  Remote MCP endpoint                 `https://twiggy-genie-ojym.onrender.com/mcp`
  -----------------------------------------------------------------------------------------

**Hosting:** Render Free Web Service\
**Database:** Neon PostgreSQL Free plan\
**Deployment branch:** `main`\
**GitHub repository:** https://github.com/jeevbatops/twiggy-genie

The deployed root URL (`/`) serves the Genie customer-facing interface.
The `/docs` route serves the API documentation, `/health` is the health
check, and `/mcp` is the remote Streamable HTTP MCP endpoint.

### Deployment verification observed

The following were observed in the deployment logs/browser checks:

-   Render completed the build and started the FastAPI application.
-   Render reported the service as live.
-   The deployed `/` route returned the Genie HTML interface.
-   `/docs`, `/openapi.json`, and `/health` returned HTTP 200.
-   `/health` returned `{"status":"healthy"}`.
-   An unauthenticated browser request to `/mcp` returned HTTP 401.

A `401` from an unauthenticated browser request is consistent with an
authentication-protected endpoint. It does **not**, by itself, prove
that an independent MCP client can establish a session or invoke tools.
Authenticated MCP interoperability remains to be verified.

### Free-tier availability

This project is hosted using free plans. Render Free web services may
spin down after inactivity, and the first request after idle time can
take longer while the service wakes. Neon Free compute may suspend when
idle and is subject to plan limits. Free-tier policies and quotas can
change; uninterrupted availability is not guaranteed.

## Local setup

### 1. Prerequisites

-   Python 3.11+ (the supplied test run used Python 3.14.8)
-   PostgreSQL
-   A Gemini API key for live Genie chat
-   Git

### 2. Create and activate a virtual environment

Windows PowerShell:

``` powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

macOS/Linux:

``` bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Create a PostgreSQL database

Create a database named `twiggy_genie` (or choose another name and
update `DATABASE_URL`).

For an existing `users` table, apply the additive migration in
[`docs/postgres_auth_migration.sql`](docs/postgres_auth_migration.sql)
to add the email and password-hash columns used by email/password
authentication. Back up the database before applying schema changes.

### 4. Configure environment

Copy `.env.example` to `.env` and fill in the values. Do not commit
`.env`.

Generate a strong JWT secret:

``` bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

## Environment variables

  ------------------------------------------------------------------------
  Variable                                  Required Purpose
  --------------------- ---------------------------- ---------------------
  `DATABASE_URL`                                 Yes SQLAlchemy PostgreSQL
                                                     connection URL

  `JWT_SECRET`                                   Yes Secret used to sign
                                                     access tokens

  `GEMINI_API_KEY`                    For Genie chat Gemini API key

  `MCP_ISSUER_URL`                  Yes for MCP auth Issuer URL used by
                                       configuration MCP authentication
                                                     settings
  ------------------------------------------------------------------------

Example database URL format:

``` text
postgresql+psycopg://USERNAME:PASSWORD@HOST:5432/DATABASE_NAME
```

For deployment, configure these values in the hosting provider's
environment-variable settings. Use the database connection URL intended
for application connections. Never put actual credentials, API keys, JWT
secrets, or database URLs in this README or in Git.

## Run the application

From the repository root:

``` bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Local URLs:

-   Customer-facing Genie interface: `http://127.0.0.1:8000/`
-   Health check: `http://127.0.0.1:8000/health`
-   Swagger UI: `http://127.0.0.1:8000/docs`
-   OpenAPI schema: `http://127.0.0.1:8000/openapi.json`
-   MCP endpoint: `http://127.0.0.1:8000/mcp`

The deployed root route serves the same Genie interface. The application
creates SQLAlchemy tables at startup. The restaurant and dish catalogue
is loaded from the JSON files in `data/`.

## Authentication and test token

### Create a normal account

`POST /api/auth/register`

Example request:

``` json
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

The response contains a bearer `token` and `user_id`. Use the token in
the `Authorization: Bearer <token>` header.

### Log in

`POST /api/auth/login`

``` json
{
  "email": "demo@example.com",
  "password": "ChangeThisPassword123"
}
```

Use your own demo credentials; this repository intentionally does not
publish a shared password.

### Generate the evaluator token

The challenge-required endpoint creates a fresh evaluation user:

`POST /api/eval/token`

``` json
{
  "diet": "veg",
  "allergens": ["peanut"],
  "city": "Bengaluru",
  "budget": 500
}
```

It returns:

``` json
{
  "token": "<JWT>"
}
```

This token is intended for authenticated API and MCP requests. The
endpoint creates a new evaluation user each time. Do not publish real
user credentials or generated tokens in this repository.

## API and MCP contract

The required MCP tool names are kept as specified by the challenge:

-   `search_restaurants`
-   `get_menu`
-   `add_to_cart`
-   `view_cart`
-   `preview_order`
-   `place_order`
-   `track_order`
-   `cancel_order`

The MCP server obtains the customer identity from the verified bearer
token, not from a customer ID supplied as a tool argument.

Important HTTP routes include:

  ----------------------------------------------------------------------------------------------------
  Method                  Route                                                Purpose
  ----------------------- ---------------------------------------------------- -----------------------
  `POST`                  `/api/auth/register`                                 Register a user

  `POST`                  `/api/auth/login`                                    Log in

  `POST`                  `/api/eval/token`                                    Create an evaluator
                                                                               user and token

  `GET`                   `/api/restaurants`                                   Search restaurants

  `GET`                   `/api/restaurants/{restaurant_id}`                   Restaurant details

  `GET`                   `/api/restaurants/{restaurant_id}/menu`              Menu and filters

  `POST`                  `/api/genie/chat`                                    Streaming Genie chat
                                                                               (SSE)

  `POST`                  `/api/genie/confirm`                                 Confirm a Genie preview

  `POST`                  `/api/orders/preview`                                Preview the current
                                                                               cart

  `POST`                  `/api/orders/{confirmation_id}/approve-high-value`   Record additional
                                                                               approval

  `POST`                  `/api/orders/place`                                  Place a confirmed order

  `GET`                   `/api/orders/{order_id}/track`                       Advance/read order
                                                                               tracking state

  `POST`                  `/api/orders/{order_id}/cancel`                      Cancel an eligible
                                                                               order
  ----------------------------------------------------------------------------------------------------

A preview creates a confirmation ID with a 10-minute validity window.
Order placement validates ownership, expiry, reuse and preview
integrity. Orders above ₹2,000 require a separate approval record in the
order service.

## Tests

Run the current automated test suite:

``` bash
python -m compileall app
python -m pytest -v
```

Recorded local result:

``` text
18 passed in 2.20s
```

The 18 tests cover cart service behavior, data loading/models and menu
filters. They do **not** constitute end-to-end coverage of all
authentication, order lifecycle, MCP-client, agent, SSE or deployment
flows. The email/password endpoints were added to the working submission
copy, but were not independently verified by the recorded 18-test run.

## Evaluation results

The latest included official-intent report is
`reports/official_eval_20261225_030037.json` (Markdown companion also
included).

  Metric                                           Recorded result
  ---------------------------------------------- -----------------
  Official intents selected                                     25
  Intents completed by runner                                   25
  Intents with assessable task-success outcome                   8
  Assessed successes                                             4
  Assessed failures                                              4
  Success rate among assessable intents                      50.0%
  Unassessable intents                                          17
  Recorded constraint violations                                 0
  Average tool calls                                          2.88
  Average latency                                    5.718 seconds
  API cost                                            Not captured

**Interpretation:** 25 intents were run, but only 8 had an assessable
task-success outcome. The 50% figure is calculated over those 8 assessed
intents, not all 25. Zero observed violations in this report is not
proof that all safety cases pass. API cost is unavailable because model
usage/billing metadata is not captured by the current endpoint.

## Feature status

  -----------------------------------------------------------------------
  Requirement             Status                  Evidence /
                                                  qualification
  ----------------------- ----------------------- -----------------------
  M1 --- Auth and profile Implemented in working  Email/password register
                          copy; runtime           and login routes,
                          verification pending    profile fields and
                                                  evaluator-token route
                                                  are present in the
                                                  documented working
                                                  copy. Existing test
                                                  suite does not exercise
                                                  these endpoints.

  M2 --- Commerce API     Partial                 Restaurant/menu search,
                                                  filtering, ETA
                                                  calculation, persistent
                                                  carts and order
                                                  operations exist.
                                                  Status advances when
                                                  `track_order` is
                                                  called; an independent
                                                  background simulator
                                                  was not verified. ETA
                                                  uses user coordinates
                                                  when present.

  M3 --- MCP server       Implemented;            Streamable HTTP MCP app
                          real-client             and bearer-token
                          verification pending    verifier are present. A
                                                  successful session from
                                                  an independent MCP
                                                  client has not been
                                                  recorded in the
                                                  supplied evidence.

  M4 --- Genie agent      Partial                 Streaming and tool
                                                  trace are implemented.
                                                  The Genie registry
                                                  exposes core ordering
                                                  tools; complete
                                                  multi-turn cart editing
                                                  was not verified.

  M5 --- Guardrails       Partial                 Backend
                                                  diet/allergen/budget
                                                  and confirmation checks
                                                  exist. High-value
                                                  confirmation across all
                                                  UI/MCP paths needs
                                                  end-to-end
                                                  verification; do not
                                                  treat the UI boolean
                                                  alone as proof of
                                                  persisted approval.

  M6 --- Evals            Partial                 Runner executes 25+
                                                  intents and writes
                                                  reports. Latest run has
                                                  8/25 assessable
                                                  outcomes; cost is not
                                                  captured.

  G1 --- Streaming/tool   Implemented in code;    SSE generator and
  trace                   live UI verification    frontend trace code are
                          pending                 present.

  G2 --- Preference       Partial                 Order-history
  memory                                          preference helper
                                                  exists, but integration
                                                  into the Genie
                                                  prompt/agent was not
                                                  verified.

  G3 --- Live tracking    Not complete            Frontend references an
  push                                            SSE stream, but the
                                                  matching backend stream
                                                  endpoint was not
                                                  present in the audited
                                                  source snapshot.
  -----------------------------------------------------------------------

## Known limitations

1.  The recorded automated suite contains 18 tests and does not exercise
    all required API, MCP and agent paths.
2.  Order progression is currently driven by calls to the tracking
    operation rather than a separately verified autonomous simulator.
3.  The evaluation report has a large unassessable subset and no API
    cost figure.
4.  The high-value approval flow needs end-to-end verification across
    the web UI and MCP path.
5.  The backend SSE endpoint for pushing order updates into chat was not
    present in the audited snapshot.
6.  Authenticated MCP tool discovery/execution and complete production
    ordering have not yet been verified end to end.
7.  Free hosting does not guarantee uninterrupted availability.

## Submission note

This is a prototype and evaluation artifact. Do not place real customer
credentials, production secrets or private database URLs in the
repository. Use synthetic demo accounts and a dedicated evaluation
database.

## Latest implementation update — 26 December 2026

This section supersedes earlier feature-status and test-count snapshots above where they differ.

### M4 — Genie tool integration

The Genie function registry now exposes the cart-editing, order-history/reorder and selected bonus-discovery tools:

- `update_cart_item` and `adjust_cart_item` for exact-quantity and delta-based edits.
- `remove_from_cart` for explicit item removal.
- `get_order_history` and `reorder_previous_order`; reordering restores a cart and never places an order.
- `discover_food` for customer-provided mood, weather and occasion context.
- `get_coupon_progress` for backend-sourced coupon progress.

Agent instructions require authoritative backend validation, prohibit inferred weather claims and invented coupon terms, and keep recommendations separate from cart mutations. A quantity adjustment cannot silently remove an item; explicit removal uses `remove_from_cart`.

### M5 — High-value approval

Orders above ₹2,000 require a separate, persisted approval associated with the valid confirmation. The MCP interface exposes `approve_high_value_order`; `place_order` does not accept a model-supplied `high_value_confirmed` Boolean. Genie itself does not invoke `place_order`; checkout remains behind the application confirmation flow.

### Verification snapshot

- M4 and M5 implementation changes are merged into `main`.
- Render deployment is live; the deployed `/health` endpoint returned HTTP 200 with `{"status":"healthy"}`.
- Local focused tests: 15 passed.
- Local full test suite: 23 passed.
- These local tests were run against the M4 feature commit before it was merged.
- Authenticated live MCP `tools/list` verification remains a separate integration check; service health alone does not establish MCP tool interoperability.
- No Gemini API calls or real order placements were used for the M4/M5 implementation checks.

The older feature-status table and evaluation report above describe an earlier project snapshot; use this update for the M4/M5 implementation and test status. Other requirements retain their previously documented qualifications.
