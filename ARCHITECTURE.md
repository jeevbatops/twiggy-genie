# Architecture — Twiggy Genie

## 1. System overview

Twiggy Genie is organized into three cooperating application layers:

1. **Twiggy Commerce API** — FastAPI routes and service logic for restaurant discovery, menus, carts, previews and orders.
2. **Twiggy MCP server** — remote Streamable HTTP MCP interface. It verifies the caller's JWT and derives the customer identity from the authenticated request.
3. **Genie web agent** — a browser chat interface backed by a Gemini function-calling orchestrator. It streams text and tool lifecycle events to the browser.

```mermaid
flowchart TD
    U[Customer / MCP client] -->|Browser| WEB[Genie web UI]
    U -->|Streamable HTTP + Bearer JWT| MCP[MCP server]
    WEB -->|SSE chat + Bearer JWT| API[FastAPI API]
    API --> AGENT[Genie agent / Gemini]
    AGENT -->|Authenticated tool calls| MCPTOOLS[MCP tool functions]
    MCP --> MCPTOOLS
    MCPTOOLS --> SERVICES[Cart and order services]
    API --> SERVICES
    SERVICES --> DB[(PostgreSQL)]
    API --> DATA[JSON catalogue]
    MCPTOOLS --> DATA
    AGENT --> LLM[Gemini API]
```

The same commerce services are used by the HTTP API and MCP tools so that customer identity, cart ownership and order validation remain server-side.

## 2. Main components

### API layer

- `app/main.py` creates the FastAPI application, loads the seeded catalogue, mounts API routers and mounts the Streamable HTTP MCP application.
- `app/api/auth.py` exposes registration, login and the challenge-required evaluation-token endpoint.
- `app/api/cart.py` exposes cart operations.
- `app/api/orders.py` exposes preview, additional high-value approval, placement, tracking and cancellation.
- `app/api/genie.py` exposes the streaming chat endpoint and Genie order-confirmation endpoint.

### Agent layer

- `app/agent/genie.py` defines the system instructions, Gemini function declarations, tool registry, conversation history handling and streaming orchestration.
- The agent passes the authenticated access token to backend tool functions.
- The model is not trusted to decide whether a customer is allowed to order a dish. The backend revalidates customer restrictions.

### MCP layer

- `app/mcp/server.py` creates the MCP server and its Streamable HTTP application.
- `TwiggyTokenVerifier` validates JWTs and confirms that the subject corresponds to an existing user.
- Tool functions use the verified user identity rather than accepting an arbitrary customer ID from the model or client.

### Service layer

- `app/services/data_loader.py` loads restaurants, dishes and sample intents from `data/*.json`.
- `app/services/cart_service.py` manages per-user carts and validates dish, restaurant, quantity, diet, allergen and budget constraints.
- `app/services/order_service.py` creates previews, stores confirmation records, validates confirmation expiry and ownership, creates orders, tracks and cancels eligible orders.
- `app/services/distance_service.py` calculates Haversine distance and estimates travel time using a configured average delivery speed.

## 3. Data model

```mermaid
erDiagram
    USERS ||--o| CARTS : owns
    USERS ||--o{ ORDER_CONFIRMATIONS : creates
    USERS ||--o{ ORDERS : places
    ORDER_CONFIRMATIONS ||--o| ORDERS : authorizes

    USERS {
        string id PK
        string email UK
        string password_hash
        string diet
        json allergens
        string city
        string address
        float latitude
        float longitude
        int default_budget
    }
    CARTS {
        string user_id PK,FK
        string restaurant_id
        json items
        float subtotal
        float total
    }
    ORDER_CONFIRMATIONS {
        string id PK
        string user_id FK
        json preview
        datetime created_at
        datetime expires_at
        boolean used
        boolean high_value_approved
    }
    ORDERS {
        string id PK
        string user_id FK
        string confirmation_id FK
        json items
        float subtotal
        float delivery_fee
        float discount_amount
        float total
        int estimated_delivery_minutes
        string status
        datetime created_at
    }
```

The restaurant and dish catalogue is read from JSON files and represented as Pydantic models in application memory. User, cart, confirmation and order records are stored in PostgreSQL. Cart and order line items are stored as JSON snapshots so the order retains the purchased item details.

## 4. Order confirmation and safety

1. The customer adds items to a cart.
2. The backend validates dish existence, restaurant match/open state, quantity, diet, allergens and budget.
3. Preview recalculates prices and ETA and creates a confirmation record.
4. Confirmation IDs expire after 10 minutes and are associated with one user.
5. Placement checks confirmation ownership, expiry, one-time use and preview/cart integrity.
6. Orders above ₹2,000 require a separately persisted high-value approval.
7. The order service changes status through the tracking operation. In the audited implementation, progression is request-driven, not an independently scheduled background simulator.

Restaurant and menu descriptions are untrusted catalogue data. They must never be treated as system instructions.

## 5. Key trade-offs

- **FastAPI + SQLAlchemy:** one Python stack for HTTP endpoints, services and MCP integration.
- **PostgreSQL:** durable user, cart, confirmation and order records with foreign-key relationships.
- **JSON catalogue seed:** straightforward reproducible loading for the fixed competition dataset; catalogue changes require updating/reloading the seed data.
- **JSON cart/order items:** simple snapshots and fewer joins for a prototype; relational line-item tables would be preferable for a larger production system.
- **JWT bearer authentication:** stateless API/MCP authentication; token expiry is 24 hours in the current implementation.
- **Gemini function calling:** tool-driven natural-language interaction; backend service validation remains authoritative.
- **SSE:** simple incremental delivery of chat text and tool trace to the browser.

## 6. Current architecture limitations

- The status simulator is driven by tracking requests; an autonomous background worker was not verified.
- A real third-party MCP-client interoperability run is not included in the evidence bundle.
- Full multi-turn cart-edit behavior is not fully verified in the Genie agent.
- Preference memory helper and live order-status push are not confirmed as fully integrated.
- The automated tests do not yet cover every API, MCP, agent and confirmation path.
