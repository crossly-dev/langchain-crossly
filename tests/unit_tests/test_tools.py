"""Mocked-HTTP unit tests: each tool makes the right REST call and handles errors."""

import json
from typing import Any, Dict, Optional

import httpx
import pytest
import respx

from langchain_crossly import (
    CrosslyAdjustInventoryQuantityTool,
    CrosslyAPIWrapper,
    CrosslyCreateDraftListingTool,
    CrosslyCrosspostListingTool,
    CrosslyDelistListingTool,
    CrosslyGetListingTool,
    CrosslyGetOrderTool,
    CrosslyGetSalesSummaryTool,
    CrosslyListInventoryTool,
    CrosslyListListingsTool,
    CrosslyListOffersTool,
    CrosslyListOrdersTool,
    CrosslyMarkOrderShippedTool,
    CrosslyRespondToOfferTool,
    CrosslySearchTool,
    CrosslyToolkit,
    CrosslyUpdateListingPriceTool,
)

BASE = "https://crossly.net/api"
KEY = "crossly_pat_test"
LID = "4f0c6a64-3a51-4c43-9d36-5b2f6f9a1e10"


def _wrapper(**kw: Any) -> CrosslyAPIWrapper:
    return CrosslyAPIWrapper(api_key=KEY, **kw)


def _call(tool_cls: type, args: Dict[str, Any], method: str, path: str, reply: Any = None) -> httpx.Request:
    with respx.mock(assert_all_called=True) as router:
        route = router.request(method, BASE + path).mock(return_value=httpx.Response(200, json=reply or {"ok": 1}))
        out = tool_cls(api_wrapper=_wrapper()).invoke(args)
        assert json.loads(out) == (reply or {"ok": 1})
        return route.calls.last.request


def _body(request: httpx.Request) -> Optional[Dict[str, Any]]:
    return json.loads(request.content) if request.content else None


def test_search() -> None:
    req = _call(CrosslySearchTool, {"query": "nike", "types": ["listings", "orders"]}, "GET", "/v1/search")
    assert req.url.params["q"] == "nike"
    assert req.url.params["types"] == "listings,orders"
    assert req.url.params["limit"] == "5"


def test_list_listings_maps_filters_and_sends_auth() -> None:
    req = _call(
        CrosslyListListingsTool,
        {"status": "active", "platform": "ebay", "sort_by": "days_listed", "sort_order": "desc"},
        "GET",
        "/v1/listings",
    )
    assert req.headers["Authorization"] == f"Bearer {KEY}"
    assert req.headers["User-Agent"].startswith("langchain-crossly/")
    assert "Idempotency-Key" not in req.headers
    assert dict(req.url.params) == {
        "page": "1",
        "limit": "25",
        "status": "active",
        "platform": "ebay",
        "sortBy": "days_listed",
        "sortOrder": "desc",
    }


def test_get_listing() -> None:
    _call(CrosslyGetListingTool, {"listing_id": LID}, "GET", f"/v1/listings/{LID}")


def test_create_draft_posts_an_inventory_item() -> None:
    req = _call(
        CrosslyCreateDraftListingTool,
        {"title": "Better Sweater", "brand": "Patagonia", "cost": 12.5, "colors": ["grey"]},
        "POST",
        "/v1/inventory",
    )
    assert req.headers["Idempotency-Key"]
    assert _body(req) == {
        "defaultTitle": "Better Sweater",
        "brand": "Patagonia",
        "color": ["grey"],
        "quantity": 1,
        "costBasisCents": 1250,
    }


def test_update_price() -> None:
    req = _call(CrosslyUpdateListingPriceTool, {"listing_id": LID, "price": 39.99, "platforms": ["ebay"]}, "PATCH", f"/v1/listings/{LID}")
    assert _body(req) == {"changes": {"price": 39.99}, "platforms": ["ebay"]}


def test_crosspost_existing_listing() -> None:
    req = _call(CrosslyCrosspostListingTool, {"listing_id": LID, "platforms": ["poshmark"]}, "POST", "/v1/listings/bulk-crosspost")
    assert _body(req) == {"listingIds": [LID], "platforms": ["poshmark"], "skipListed": True}


def test_crosspost_inventory_item() -> None:
    req = _call(
        CrosslyCrosspostListingTool,
        {"inventory_item_id": "item-1", "platforms": ["ebay"], "price": 60, "description": "Like new."},
        "POST",
        "/v1/listings",
    )
    assert _body(req) == {
        "inventoryItemId": "item-1",
        "platforms": ["ebay"],
        "data": {"price": 60.0, "description": "Like new."},
    }


def test_crosspost_needs_exactly_one_source() -> None:
    tool = CrosslyCrosspostListingTool(api_wrapper=_wrapper())
    out = tool.invoke({"platforms": ["ebay"]})
    assert "exactly one of listing_id or inventory_item_id" in out


def test_delist_is_marked_destructive() -> None:
    req = _call(CrosslyDelistListingTool, {"listing_id": LID, "platforms": ["mercari", "depop"]}, "DELETE", f"/v1/listings/{LID}")
    assert req.url.params["platforms"] == "mercari,depop"
    tool = CrosslyDelistListingTool(api_wrapper=_wrapper())
    assert tool.destructive and tool.description.startswith("DESTRUCTIVE")


def test_list_inventory() -> None:
    req = _call(CrosslyListInventoryTool, {"search": "sweater"}, "GET", "/v1/inventory")
    assert req.url.params["search"] == "sweater"


def test_adjust_quantity() -> None:
    req = _call(
        CrosslyAdjustInventoryQuantityTool,
        {"inventory_item_id": "item-1", "reason": "damaged", "delta": -1, "note": "torn"},
        "POST",
        "/v1/inventory/item-1/adjust",
    )
    assert _body(req) == {"reason": "damaged", "syncMarketplaces": True, "delta": -1, "note": "torn"}


def test_adjust_quantity_rejects_both_delta_and_set_to() -> None:
    out = CrosslyAdjustInventoryQuantityTool(api_wrapper=_wrapper()).invoke(
        {"inventory_item_id": "i", "reason": "recount", "delta": 1, "set_to": 3}
    )
    assert "exactly one of delta or set_to" in out


def test_list_and_get_orders() -> None:
    req = _call(CrosslyListOrdersTool, {"status": "paid", "order_number": "123"}, "GET", "/v1/orders")
    assert req.url.params["orderNumber"] == "123"
    _call(CrosslyGetOrderTool, {"order_id": "o-1"}, "GET", "/v1/orders/o-1")


def test_mark_shipped_with_tracking() -> None:
    req = _call(
        CrosslyMarkOrderShippedTool,
        {"order_id": "o-1", "tracking_number": "9400", "carrier": "USPS"},
        "POST",
        "/v1/orders/o-1/tracking",
    )
    assert _body(req) == {"trackingNumber": "9400", "carrier": "USPS"}


def test_mark_shipped_without_tracking() -> None:
    req = _call(CrosslyMarkOrderShippedTool, {"order_id": "o-1"}, "POST", "/v1/orders/bulk-mark-shipped")
    assert _body(req) == {"orderIds": ["o-1"]}


def test_list_offers_sources() -> None:
    req = _call(CrosslyListOffersTool, {}, "GET", "/v1/offers")
    assert req.url.params["status"] == "pending"
    req = _call(CrosslyListOffersTool, {"source": "marketplaces"}, "GET", "/v1/inbox")
    assert req.url.params["filter"] == "needs_reply"


def test_respond_to_crossly_offer_counter_in_cents() -> None:
    req = _call(
        CrosslyRespondToOfferTool,
        {"offer_id": "of-1", "action": "counter", "counter_price": 45.5},
        "POST",
        "/v1/offers/of-1/respond",
    )
    assert _body(req) == {"action": "counter", "counterCents": 4550}


def test_respond_to_marketplace_offer() -> None:
    req = _call(CrosslyRespondToOfferTool, {"conversation_id": "c-1", "action": "accept"}, "POST", "/v1/inbox/c-1/offer")
    assert _body(req) == {"action": "accept"}
    assert CrosslyRespondToOfferTool(api_wrapper=_wrapper()).destructive


def test_sales_summary() -> None:
    req = _call(CrosslyGetSalesSummaryTool, {"days": 7, "timezone": "America/New_York"}, "GET", "/v1/analytics/summary")
    assert dict(req.url.params) == {"days": "7", "tz": "America/New_York"}


def test_path_ids_are_escaped() -> None:
    _call(CrosslyGetOrderTool, {"order_id": "a/b"}, "GET", "/v1/orders/a%2Fb")


def test_api_error_is_returned_to_the_agent() -> None:
    with respx.mock:
        respx.get(f"{BASE}/v1/orders/missing").mock(
            return_value=httpx.Response(
                404, json={"error": {"code": "not_found", "message": "Order not found"}, "correlationId": "c1"}
            )
        )
        out = CrosslyGetOrderTool(api_wrapper=_wrapper()).invoke({"order_id": "missing"})
    assert out == "Crossly API error 404 not_found: Order not found [correlationId c1]"


def test_missing_key_is_explained(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CROSSLY_API_KEY", raising=False)
    out = CrosslyGetSalesSummaryTool().invoke({})
    assert "CROSSLY_API_KEY" in out


def test_rate_limit_is_retried_with_the_same_idempotency_key() -> None:
    with respx.mock:
        route = respx.post(f"{BASE}/v1/inventory/i/adjust").mock(
            side_effect=[
                httpx.Response(429, headers={"Retry-After": "0"}, json={"error": {"code": "rate_limited"}}),
                httpx.Response(200, json={"available": 3}),
            ]
        )
        out = CrosslyAdjustInventoryQuantityTool(api_wrapper=_wrapper()).invoke(
            {"inventory_item_id": "i", "reason": "recount", "set_to": 3}
        )
    assert json.loads(out) == {"available": 3}
    keys = {call.request.headers["Idempotency-Key"] for call in route.calls}
    assert route.call_count == 2 and len(keys) == 1


def test_server_error_on_a_write_is_not_retried() -> None:
    with respx.mock:
        route = respx.post(f"{BASE}/v1/inventory").mock(return_value=httpx.Response(503))
        out = CrosslyCreateDraftListingTool(api_wrapper=_wrapper()).invoke({"title": "x"})
    assert route.call_count == 1
    assert out.startswith("Crossly API error 503")


def test_server_error_on_a_read_is_retried() -> None:
    with respx.mock:
        route = respx.get(f"{BASE}/v1/offers").mock(
            side_effect=[httpx.Response(502, headers={"Retry-After": "0"}), httpx.Response(200, json={"offers": []})]
        )
        out = CrosslyListOffersTool(api_wrapper=_wrapper()).invoke({})
    assert route.call_count == 2 and json.loads(out) == {"offers": []}


def test_empty_response_body() -> None:
    with respx.mock:
        respx.delete(f"{BASE}/v1/listings/{LID}").mock(return_value=httpx.Response(204))
        out = CrosslyDelistListingTool(api_wrapper=_wrapper()).invoke({"listing_id": LID})
    assert json.loads(out) == {"ok": True, "status": 204}


async def test_async_invoke() -> None:
    with respx.mock:
        respx.get(f"{BASE}/v1/analytics/summary").mock(return_value=httpx.Response(200, json={"days": 30}))
        out = await CrosslyGetSalesSummaryTool(api_wrapper=_wrapper()).ainvoke({})
    assert json.loads(out) == {"days": 30}


def test_custom_base_url_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CROSSLY_API_KEY", KEY)
    monkeypatch.setenv("CROSSLY_BASE_URL", "http://localhost:4010/api")
    with respx.mock:
        route = respx.get("http://localhost:4010/api/v1/offers").mock(return_value=httpx.Response(200, json={}))
        CrosslyListOffersTool().invoke({})
    assert route.called


def test_toolkit_shares_one_wrapper_and_filters() -> None:
    toolkit = CrosslyToolkit(api_key=KEY)
    tools = toolkit.get_tools()
    assert len(tools) == 15
    assert len({tool.name for tool in tools}) == 15
    assert all(tool.api_wrapper is toolkit.api_wrapper for tool in tools)

    read_only = {tool.name for tool in CrosslyToolkit(api_key=KEY, read_only=True).get_tools()}
    assert "crossly_list_orders" in read_only
    assert "crossly_update_listing_price" not in read_only and "crossly_delist_listing" not in read_only

    safe = {tool.name for tool in CrosslyToolkit(api_key=KEY, include_destructive=False).get_tools()}
    assert safe.isdisjoint({"crossly_delist_listing", "crossly_respond_to_offer"})
    assert "crossly_crosspost_listing" in safe

    picked = CrosslyToolkit(api_key=KEY, selected_tools=["crossly_get_order"]).get_tools()
    assert [tool.name for tool in picked] == ["crossly_get_order"]


def test_api_key_is_never_in_repr() -> None:
    assert KEY not in repr(CrosslyToolkit(api_key=KEY))
    assert KEY not in repr(CrosslyGetOrderTool(api_key=KEY))
