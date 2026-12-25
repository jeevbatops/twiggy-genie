# Deployment Guide

## Deployment prerequisites

- A PostgreSQL database reachable from the application host.
- A Python runtime compatible with the dependencies in `requirements.txt`.
- A Gemini API key for live Genie chat.
- HTTPS for public browser and MCP access.
- A persistent deployment environment with the environment variables listed in `.env.example`.

## Deploy

1. Create a PostgreSQL database.
2. Apply `postgres_auth_migration.sql` if upgrading an existing database with the original `users` table.
3. Configure `DATABASE_URL`, `JWT_SECRET`, `GEMINI_API_KEY` and `MCP_ISSUER_URL` in the hosting provider's secret/environment settings.
4. Install dependencies with `pip install -r requirements.txt`.
5. Start the service with:

   ```bash
   uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}
   ```

   If the platform does not expand shell expressions in its start command, configure the port in its process settings and use `uvicorn app.main:app --host 0.0.0.0 --port 8000`.

6. Confirm `/health` returns a healthy response.
7. Confirm `/docs` loads and `/genie` serves the web UI.
8. Generate an evaluator token and test the MCP endpoint from a real MCP client or MCP Inspector.
9. Open the public URL in an incognito/private browser session and test the full sign-in and chat flow.

## Production safety

- Use HTTPS and a strong, unique `JWT_SECRET`.
- Store secrets only in the hosting provider's secret manager.
- Use a least-privilege database user.
- Do not expose PostgreSQL publicly unless required by the provider's networking model.
- Restrict CORS and MCP allowed hosts to the actual deployment domains.
- Configure database backups and application logs.
- Do not use real customer data for the competition demo.

## Deployment status

This guide describes the deployment procedure. It does not assert that a public deployment currently exists or that the live link has passed an incognito test. Record the deployment URL and verification date here after performing those checks.
