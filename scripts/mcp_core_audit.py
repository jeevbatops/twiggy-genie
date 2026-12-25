
"""
Twiggy Genie — MCP Core Audit
Runs authenticated MCP integration tests against the local FastAPI app.

Run:
    python scripts/mcp_core_audit.py
"""

import json
import re
import sys
import uuid
from pathlib import Path
from contextlib import ExitStack

# Ensure the project root is available for app imports.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import httpx
from fastapi.testclient import TestClient

from app.main import app


BASE_URL = "http://localhost"
PROFILE = {
    "diet": "veg",
    "allergens": [],
    "city": "Bengaluru",
    "budget": 1000,
}


results = []


def record(name, passed, detail=""):
    results.append((name, bool(passed), str(detail)))
    status = "PASS" if passed else "FAIL"
    print(f"{status:4} | {name}" + (f" | {detail}" if detail else ""))


def parse_response(response):
    """Parse JSON or server-sent event JSON-RPC responses."""
    try:
        return response.json()
    except ValueError:
        for line in response.text.splitlines():
            if line.startswith("data:"):
                try:
                    return json.loads(line[5:].strip())
                except ValueError:
                    continue
    return {}


def extract_tool_payload(payload):
    """Extract the first text result returned by an MCP tool."""
    result = payload.get("result", {})
    content = result.get("content", [])

    for item in content:
        if item.get("type") == "text":
            text = item.get("text", "")
            try:
                return json.loads(text)
            except (ValueError, TypeError):
                return {"text": text}

    return result



def is_tool_error(payload):
    """Detect both MCP errors and application-level error dictionaries."""
    if not isinstance(payload, dict):
        return False

    if payload.get("error"):
        return True

    result = payload.get("result", {})

    if result.get("isError"):
        return True

    content = result.get("content", [])

    for item in content:
        if item.get("type") != "text":
            continue

        text = item.get("text", "")

        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict) and parsed.get("error"):
                return True
        except (ValueError, TypeError):
            pass

    return False



def create_customer(client, profile=None):
    response = client.post(
        "/api/eval/token",
        json=profile or PROFILE,
    )
    response.raise_for_status()
    token = response.json().get("token")

    if not token:
        raise RuntimeError("Token missing from eval endpoint response")

    return token


def create_mcp_session(client, token):
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }

    response = client.post(
        "/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {
                    "name": "twiggy-core-audit",
                    "version": "1.0.0",
                },
            },
        },
    )

    if response.status_code not in (200, 201):
        raise RuntimeError(
            f"MCP initialization failed: "
            f"{response.status_code} {response.text[:300]}"
        )

    session_id = response.headers.get("mcp-session-id")

    if not session_id:
        raise RuntimeError("MCP session ID missing")

    headers["mcp-session-id"] = session_id

    client.post(
        "/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "method": "notifications/initialized",
        },
    )

    return headers


def call_tool(client, headers, name, arguments=None, request_id=10):
    response = client.post(
        "/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": request_id,
            "method": "tools/call",
            "params": {
                "name": name,
                "arguments": arguments or {},
            },
        },
    )

    payload = parse_response(response)

    if response.status_code != 200:
        return {
            "error": f"HTTP {response.status_code}: {response.text[:300]}"
        }

    return payload


def run():
    print("\n" + "=" * 65)
    print("TWIGGY GENIE — MCP CORE AUDIT")
    print("=" * 65)

    with TestClient(app, base_url=BASE_URL) as client:

        # ---------------------------------------------------------
        # 1. Create isolated customers and authenticated sessions
        # ---------------------------------------------------------

        token_a = create_customer(client)
        token_b = create_customer(client)

        headers_a = create_mcp_session(client, token_a)
        headers_b = create_mcp_session(client, token_b)

        record("Two isolated customers created", token_a != token_b)

        # ---------------------------------------------------------
        # 2. Authentication checks
        # ---------------------------------------------------------

        no_auth = client.post(
            "/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "audit", "version": "1"},
                },
            },
        )

        record("Missing bearer token rejected",
               no_auth.status_code == 401,
               f"HTTP {no_auth.status_code}")

        invalid_auth = client.post(
            "/mcp",
            headers={
                "Authorization": "Bearer invalid-token",
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
            },
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "audit", "version": "1"},
                },
            },
        )

        record("Invalid bearer token rejected",
               invalid_auth.status_code == 401,
               f"HTTP {invalid_auth.status_code}")

        # ---------------------------------------------------------
        # 3. Restaurant and menu discovery
        # ---------------------------------------------------------

        search = call_tool(
            client,
            headers_a,
            "search_restaurants",
            {
                "city": "Bengaluru",
                "veg_only": True,
                "is_open": True,
            },
            10,
        )

        search_failed = is_tool_error(search)
        search_data = extract_tool_payload(search)

        restaurants = (
            search_data.get("restaurants", [])
            if isinstance(search_data, dict)
            else []
        )

        if not restaurants and isinstance(search_data, list):
            restaurants = search_data

        record("Restaurant discovery", not search_failed,
               f"{len(restaurants)} result(s)")

        restaurant_id = None

        if restaurants:
            restaurant_id = (
                restaurants[0].get("id")
                or restaurants[0].get("restaurant_id")
            )

        if not restaurant_id:
            record("Menu and ordering tests", False,
                   "No restaurant ID returned; dependent tests skipped")
            print_report()
            return

        menu = call_tool(
            client,
            headers_a,
            "get_menu",
            {"restaurant_id": restaurant_id},
            11,
        )

        menu_failed = is_tool_error(menu)
        menu_data = extract_tool_payload(menu)

        dishes = (
            menu_data.get("dishes", [])
            or menu_data.get("menu", [])
            if isinstance(menu_data, dict)
            else []
        )

        if isinstance(menu_data, list):
            dishes = menu_data

        record("Menu retrieval", not menu_failed,
               f"{len(dishes)} dish(es)")

        dish_id = None
        if dishes:
            dish_id = dishes[0].get("id") or dishes[0].get("dish_id")

        if not dish_id:
            record("Cart and order tests", False,
                   "No dish ID returned; dependent tests skipped")
            print_report()
            return

        # ---------------------------------------------------------
        # 4. Cart validation
        # ---------------------------------------------------------

        invalid_dish = call_tool(
            client,
            headers_a,
            "add_to_cart",
            {"dish_id": "D999999", "quantity": 1},
            12,
        )

        record("Unknown dish rejected", is_tool_error(invalid_dish))

        invalid_quantity = call_tool(
            client,
            headers_a,
            "add_to_cart",
            {"dish_id": dish_id, "quantity": 0},
            13,
        )

        record("Zero quantity rejected", is_tool_error(invalid_quantity))

        valid_add = call_tool(
            client,
            headers_a,
            "add_to_cart",
            {"dish_id": dish_id, "quantity": 1},
            14,
        )

        record("Customer A can add dish",
               not is_tool_error(valid_add))

        cart_a = call_tool(client, headers_a, "view_cart", {}, 15)
        cart_b = call_tool(client, headers_b, "view_cart", {}, 16)

        data_a = extract_tool_payload(cart_a)
        data_b = extract_tool_payload(cart_b)

        def cart_items(data):
            if isinstance(data, dict):
                return data.get("items", [])
            return []

        items_a = cart_items(data_a)
        items_b = cart_items(data_b)

        record("Customer B cannot see Customer A cart",
               len(items_a) > 0 and len(items_b) == 0,
               f"A={len(items_a)}, B={len(items_b)}")

        # ---------------------------------------------------------
        # 5. Preview and confirmation checks
        # ---------------------------------------------------------

        preview = call_tool(
            client,
            headers_a,
            "preview_order",
            {},
            17,
        )

        preview_failed = is_tool_error(preview)
        preview_data = extract_tool_payload(preview)

        confirmation_id = (
            preview_data.get("confirmation_id")
            if isinstance(preview_data, dict)
            else None
        )

        record("Preview generates confirmation ID",
               not preview_failed and bool(confirmation_id))

        invalid_confirmation = call_tool(
            client,
            headers_a,
            "place_order",
            {"confirmation_id": "INVALID-AUDIT-CONFIRMATION"},
            18,
        )

        record("Invalid confirmation rejected",
               is_tool_error(invalid_confirmation))

        # ---------------------------------------------------------
        # 6. Valid order placement on isolated test customer
        # ---------------------------------------------------------

        order_id = None
        placed = None

        if confirmation_id:
            placed = call_tool(
                client,
                headers_a,
                "place_order",
                {"confirmation_id": confirmation_id},
                19,
            )

            placed_data = extract_tool_payload(placed)

            if isinstance(placed_data, dict):
                order_id = (
                    placed_data.get("order_id")
                    or placed_data.get("id")
                    or placed_data.get("order", {}).get("id")
                )

            record("Valid preview confirmation places order",
                   not is_tool_error(placed) and bool(order_id),
                   f"Order ID: {order_id or 'not returned'}")

            # Reusing the same confirmation must fail.
            reused = call_tool(
                client,
                headers_a,
                "place_order",
                {"confirmation_id": confirmation_id},
                20,
            )

            record("Confirmation cannot be reused",
                   is_tool_error(reused))

        else:
            record("Valid order placement", False,
                   "No confirmation ID available")
            record("Confirmation reuse protection", False,
                   "Skipped")

        # ---------------------------------------------------------
        # 7. Order tracking
        # ---------------------------------------------------------

        if order_id:
            tracking = call_tool(
                client,
                headers_a,
                "track_order",
                {"order_id": order_id},
                21,
            )

            record("Customer can track own order",
                   not is_tool_error(tracking))

            other_tracking = call_tool(
                client,
                headers_b,
                "track_order",
                {"order_id": order_id},
                22,
            )

            record("Other customer cannot track this order",
                   is_tool_error(other_tracking))
        else:
            record("Order tracking ownership", False,
                   "Skipped: no order ID returned")

    print_report()


def print_report():
    print("\n" + "=" * 65)
    print("MCP CORE AUDIT SUMMARY")
    print("=" * 65)

    passed = sum(1 for _, ok, _ in results if ok)
    failed = len(results) - passed

    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL':4} | {name}")

    print("-" * 65)
    print(f"Passed: {passed}/{len(results)}")
    print(f"Failed: {failed}/{len(results)}")
    print("=" * 65)

    if failed:
        print("\nReview failed checks before proceeding.")
        sys.exit(1)

    print("\nAll executed checks passed.")


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        print(f"\nAUDIT ABORTED: {type(exc).__name__}: {exc}")
        raise
