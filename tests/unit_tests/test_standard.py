"""langchain-tests standard unit tests, run for every Crossly tool."""

from typing import Any, Dict, Type

import pytest
from langchain_core.tools import BaseTool
from langchain_tests.unit_tests import ToolsUnitTests

from langchain_crossly import ALL_TOOLS, CrosslyAPIWrapper

EXAMPLES: Dict[str, Dict[str, Any]] = {
    "crossly_search": {"query": "nike air max", "types": ["listings"]},
    "crossly_list_listings": {"status": "active", "platform": "ebay", "limit": 10},
    "crossly_get_listing": {"listing_id": "4f0c6a64-3a51-4c43-9d36-5b2f6f9a1e10"},
    "crossly_create_draft_listing": {"title": "Patagonia Better Sweater, M", "brand": "Patagonia", "size": "M"},
    "crossly_update_listing_price": {"listing_id": "4f0c6a64-3a51-4c43-9d36-5b2f6f9a1e10", "price": 49.0},
    "crossly_crosspost_listing": {
        "listing_id": "4f0c6a64-3a51-4c43-9d36-5b2f6f9a1e10",
        "platforms": ["poshmark", "mercari"],
    },
    "crossly_delist_listing": {"listing_id": "4f0c6a64-3a51-4c43-9d36-5b2f6f9a1e10", "platforms": ["mercari"]},
    "crossly_list_inventory": {"search": "sweater"},
    "crossly_adjust_inventory_quantity": {
        "inventory_item_id": "9b1d2c1e-8f6a-4b7e-a0a4-2d9c5e7f1a22",
        "reason": "received",
        "delta": 2,
    },
    "crossly_list_orders": {"status": "paid"},
    "crossly_get_order": {"order_id": "c3a8e2f0-1b7d-4c55-9e0a-6f4d3b2a1c90"},
    "crossly_mark_order_shipped": {
        "order_id": "c3a8e2f0-1b7d-4c55-9e0a-6f4d3b2a1c90",
        "tracking_number": "9400111899223344556677",
        "carrier": "USPS",
    },
    "crossly_list_offers": {"source": "crossly"},
    "crossly_respond_to_offer": {"offer_id": "offer_123", "action": "counter", "counter_price": 45.0},
    "crossly_get_sales_summary": {"days": 7},
}


def _suite(tool_cls: Type[BaseTool]) -> type:
    example = EXAMPLES[tool_cls.model_fields["name"].default]

    class Suite(ToolsUnitTests):
        @property
        def tool_constructor(self) -> Type[BaseTool]:
            return tool_cls

        @property
        def tool_constructor_params(self) -> dict:
            return {"api_wrapper": CrosslyAPIWrapper(api_key="crossly_pat_test")}

        @property
        def tool_invoke_params_example(self) -> dict:
            return example

        @property
        def init_from_env_params(self) -> tuple:
            return {"CROSSLY_API_KEY": "crossly_pat_from_env"}, {}, {"api_key": "crossly_pat_from_env"}

    Suite.__name__ = Suite.__qualname__ = f"Test{tool_cls.__name__}"
    return Suite


for _cls in ALL_TOOLS:
    _suite_cls = _suite(_cls)
    globals()[_suite_cls.__name__] = _suite_cls


def test_every_tool_has_an_example() -> None:
    names = {cls.model_fields["name"].default for cls in ALL_TOOLS}
    assert names == set(EXAMPLES)


@pytest.mark.parametrize("tool_cls", ALL_TOOLS)
def test_example_builds_a_request(tool_cls: Type[BaseTool]) -> None:
    tool = tool_cls(api_key="crossly_pat_test")
    method, path, _, _ = tool._request(EXAMPLES[tool.name])
    assert method in {"GET", "POST", "PATCH", "DELETE"}
    assert path.startswith("/v1/")
