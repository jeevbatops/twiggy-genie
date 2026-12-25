import ast
from pathlib import Path


GENIE_PATH = (
    Path(__file__).resolve().parents[1]
    / "app"
    / "agent"
    / "genie.py"
)


def _agent_tool_names():
    source = GENIE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)

    function_names = set()
    declaration_names = set()

    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue

        targets = {
            target.id
            for target in node.targets
            if isinstance(target, ast.Name)
        }

        if "FUNCTIONS" in targets:
            function_names = {
                key.value
                for key in node.value.keys
                if isinstance(key, ast.Constant)
                and isinstance(key.value, str)
            }

        if "DECLARATIONS" in targets:
            for item in node.value.elts:
                if not isinstance(item, ast.Call):
                    continue

                name = next(
                    (
                        keyword.value.value
                        for keyword in item.keywords
                        if keyword.arg == "name"
                        and isinstance(keyword.value, ast.Constant)
                    ),
                    None,
                )
                if name:
                    declaration_names.add(name)

    return function_names, declaration_names


def test_agent_function_registry_matches_gemini_declarations():
    function_names, declaration_names = _agent_tool_names()

    assert function_names
    assert function_names == declaration_names


def test_selected_bonus_and_cart_tools_are_exposed():
    function_names, _ = _agent_tool_names()

    assert {
        "update_cart_item",
        "adjust_cart_item",
        "remove_from_cart",
        "get_order_history",
        "reorder_previous_order",
        "discover_food",
        "get_coupon_progress",
    }.issubset(function_names)


def test_agent_cannot_place_orders_directly():
    function_names, declaration_names = _agent_tool_names()

    assert "place_order" not in function_names
    assert "place_order" not in declaration_names
