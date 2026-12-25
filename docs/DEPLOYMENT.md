# Deployment --- Twiggy Genie

## Live deployment

  ----------------------------------------------------------------------------
  Component               Provider                Plan
  ----------------------- ----------------------- ----------------------------
  FastAPI application,    Render                  Free Web Service
  Genie UI and MCP                                
  endpoint                                        

  PostgreSQL database     Neon                    Free plan

  Source repository       GitHub                  `jeevbatops/twiggy-genie`,
                                                  branch `main`
  ----------------------------------------------------------------------------

### Public URLs

-   Genie customer interface: https://twiggy-genie-ojym.onrender.com/
-   API documentation: https://twiggy-genie-ojym.onrender.com/docs
-   OpenAPI schema: https://twiggy-genie-ojym.onrender.com/openapi.json
-   Health check: https://twiggy-genie-ojym.onrender.com/health
-   MCP endpoint: `https://twiggy-genie-ojym.onrender.com/mcp`

The deployed root route (`/`) serves the customer-facing Genie
interface. `/docs` serves the FastAPI Swagger documentation, `/health`
is the health endpoint, and `/mcp` is the remote Streamable HTTP MCP
endpoint.

## Render web-service configuration

-   Repository: `https://github.com/jeevbatops/twiggy-genie`
-   Branch: `main`
-   Runtime: Python 3
-   Root directory: repository root (leave blank)
-   Build command:

``` bash
pip install -r requirements.txt
```

-   Start command:

``` bash
uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

-   Compute plan: Free

## Environment variables

Configure the following in the Render service's Environment settings.
Actual values must remain private and must not be committed to Git.

  -----------------------------------------------------------------------
  Variable                            Purpose
  ----------------------------------- -----------------------------------
  `DATABASE_URL`                      Neon PostgreSQL connection URL

  `JWT_SECRET`                        Secret used to sign and validate
                                      JWTs

  `GEMINI_API_KEY`                    Credential for the configured
                                      Gemini API model

  `MCP_ISSUER_URL`                    Public application URL used by MCP
                                      authentication settings
  -----------------------------------------------------------------------

The deployed `MCP_ISSUER_URL` is the public application origin:

``` text
https://twiggy-genie-ojym.onrender.com
```

Use the database URL format expected by the installed PostgreSQL driver
and SQLAlchemy configuration. The example format in the project is
`postgresql+psycopg://...`.

## Neon PostgreSQL

The deployed application uses a Neon PostgreSQL database. The Neon
connection dialog was configured with connection pooling enabled. Store
the connection string only in Render's `DATABASE_URL` environment
variable.

Never include the database connection string, password, role
credentials, API key or JWT secret in this document or in the
repository. If a credential is exposed, rotate it.

## Deployment workflow

1.  Push the required changes to the GitHub `main` branch.
2.  Render detects the new commit and starts a deployment.
3.  Render installs dependencies using the build command.
4.  Render starts FastAPI using the start command.
5.  Check the deployment logs for `Application startup complete` and
    `Your service is live`.
6.  Verify the public health endpoint and open the Genie interface.

## Operational checks and observed status

The following were observed during the deployment session:

  Check                        Observed result
  ---------------------------- --------------------------------------------------------
  Render build                 Successful
  FastAPI startup              `Application startup complete`
  Render service               Reported live
  `GET /`                      HTTP 200; browser displayed Genie onboarding interface
  `GET /docs`                  HTTP 200
  `GET /openapi.json`          HTTP 200
  `GET /health`                HTTP 200; body `{"status":"healthy"}`
  Unauthenticated `GET /mcp`   HTTP 401

An unauthenticated browser request returning `401` is consistent with an
authentication-protected endpoint. It does **not** by itself prove that
an independent MCP client can establish a session or invoke tools.

## Free-tier limitations

This deployment uses free plans for demonstration and evaluation.

-   Render Free web services may spin down after inactivity. The first
    request after idle time can be delayed while the service wakes.
-   Neon Free compute may suspend when idle and is subject to plan usage
    limits.
-   Free-tier policies, quotas and availability can change; check the
    providers' current plan terms.
-   Continuous uptime is not guaranteed on free plans. Availability
    through a particular evaluation deadline cannot be guaranteed.

## Verification still pending

The following have not yet been verified in the deployment session:

-   Authenticated MCP tool discovery and execution from an independent
    MCP client/Inspector.
-   End-to-end customer registration and login against the deployed
    database.
-   Complete Genie chat, cart, preview and order-confirmation flows in
    production.
-   Order tracking updates across the full lifecycle in the hosted
    environment.

Do not describe these as passed until they have been tested.
