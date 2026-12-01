"""The Crossly seller operations the tools expose, independent of any agent framework.

Each :class:`Operation` has a tool name, a description written for a model, a pydantic argument schema and a
``build`` function that turns validated arguments into one REST call (method, path, query, JSON body) against
the Crossly seller API (https://crossly.net/api/v1). langchain-crossly and crewai-crossly wrap the same list.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Literal, Optional, Tuple, Type
from urllib.parse import quote

from pydantic import BaseModel, Field, model_validator

Request = Tuple[str, str, Optional[Dict[str, Any]], Any]
"""(method, path, query params, JSON body)."""

Condition = Literal["new", "like_new", "good", "fair", "poor"]


def _id(value: str) -> str:
    return quote(str(value), safe="")


def _csv(values: Optional[List[str]]) -> Optional[str]:
    return ",".join(values) if values else None


def _cents(dollars: Optional[float]) -> Optional[int]:
    return None if dollars is None else int(round(dollars * 100))


@dataclass(frozen=True)
class Operation:
    name: str
    description: str
    args_schema: Type[BaseModel]
    build: Callable[[BaseModel], Request]
    destructive: bool = False
    read_only: bool = False


# ── Arguments ────────────────────────────────────────────────────────────────


class _Page(BaseModel):
    page: int = Field(default=1, ge=1, description="Page number, starting at 1.")
    limit: int = Field(default=25, ge=1, le=100, description="Rows per page (1-100).")


class SearchInput(BaseModel):
    query: str = Field(
        description=(
            "What to look for: a title, brand, SKU, barcode, order number, tracking number, buyer email, "
            "marketplace listing id or a pasted listing URL. Operators such as sku:, order:, buyer:, "
            "tracking: and status: are allowed."
        ),
        max_length=300,
    )
    types: Optional[List[Literal["inventory", "listings", "orders", "sales", "customers", "offers"]]] = Field(
        default=None, description="Only these result groups. Omit to search all of them."
    )
    limit: int = Field(default=5, ge=1, le=50, description="Hits per group (1-50).")


class ListListingsInput(_Page):
    status: Optional[Literal["draft", "active", "sold", "paused", "archived"]] = Field(
        default=None, description='Lifecycle filter. Most questions want "active" (live on a marketplace).'
    )
    platform: Optional[str] = Field(
        default=None,
        description='Only listings on this marketplace, e.g. "ebay", "poshmark", "mercari", "depop", "etsy".',
    )
    sku: Optional[str] = Field(default=None, description="Exact SKU match.")
    sort_by: Optional[Literal["created_at", "updated_at", "price", "days_listed", "views", "likes"]] = Field(
        default=None, description='Sort field (default created_at). "days_listed" with desc = stalest first.'
    )
    sort_order: Optional[Literal["asc", "desc"]] = Field(default=None, description="Sort direction (default desc).")


class ListingIdInput(BaseModel):
    listing_id: str = Field(description="The Crossly listing id (a UUID from crossly_list_listings).")


class CreateDraftInput(BaseModel):
    title: str = Field(description="Item title, used as the default on every marketplace.", max_length=140)
    brand: Optional[str] = Field(default=None, description='Brand or maker, e.g. "Patagonia".')
    size: Optional[str] = Field(default=None, description='Size as the tag reads, e.g. "M" or "10.5".')
    condition: Optional[Condition] = Field(default=None, description="Item condition.")
    colors: Optional[List[str]] = Field(default=None, description='Colors, e.g. ["black", "white"].')
    images: Optional[List[str]] = Field(default=None, description="Public image URLs, cover photo first.")
    sku: Optional[str] = Field(default=None, description="Your SKU for the item.")
    quantity: int = Field(default=1, ge=0, description="Units on hand.")
    cost: Optional[float] = Field(default=None, ge=0, description="What one unit cost you, in dollars.")
    notes: Optional[str] = Field(default=None, description="Private notes (never shown to buyers).")


class UpdatePriceInput(BaseModel):
    listing_id: str = Field(description="The Crossly listing id.")
    price: float = Field(gt=0, description="The new price in the listing's currency, e.g. 24.99 (not cents).")
    platforms: Optional[List[str]] = Field(
        default=None, description='Only reprice on these marketplaces, e.g. ["ebay"]. Omit for every one.'
    )


class CrosspostInput(BaseModel):
    platforms: List[str] = Field(
        min_length=1,
        max_length=15,
        description='Marketplaces to publish to, e.g. ["ebay", "poshmark", "mercari"]. Each must be connected.',
    )
    listing_id: Optional[str] = Field(
        default=None, description="An existing Crossly listing to publish to more marketplaces."
    )
    inventory_item_id: Optional[str] = Field(
        default=None,
        description="A draft item (from crossly_create_draft_listing or crossly_list_inventory) to list.",
    )
    price: Optional[float] = Field(
        default=None, gt=0, description="Asking price in dollars. Required with inventory_item_id."
    )
    description: Optional[str] = Field(
        default=None, description="Listing description. Required with inventory_item_id."
    )
    title: Optional[str] = Field(default=None, description="Listing title; defaults to the item's title.")

    @model_validator(mode="after")
    def _one_source(self) -> "CrosspostInput":
        if bool(self.listing_id) == bool(self.inventory_item_id):
            raise ValueError("Pass exactly one of listing_id or inventory_item_id.")
        if self.inventory_item_id and (self.price is None or not self.description):
            raise ValueError("price and description are required when listing an inventory item.")
        return self


class DelistInput(BaseModel):
    listing_id: str = Field(description="The Crossly listing id.")
    platforms: Optional[List[str]] = Field(
        default=None, description='Only end it on these marketplaces, e.g. ["mercari"]. Omit to end it everywhere.'
    )


class ListInventoryInput(_Page):
    search: Optional[str] = Field(default=None, description="Free-text search over title, brand and SKU.")
    status: Optional[str] = Field(default=None, description='Status filter, e.g. "active" or "sold".')
    sku: Optional[str] = Field(default=None, description="Exact SKU match.")


class AdjustQuantityInput(BaseModel):
    inventory_item_id: str = Field(description="The inventory item id.")
    reason: Literal[
        "received", "found", "returned", "recount", "lost", "damaged", "written_off", "transfer", "correction"
    ] = Field(description="Why the stock changed.")
    delta: Optional[int] = Field(default=None, description="Signed change to available units, e.g. -1 or 3.")
    set_to: Optional[int] = Field(default=None, ge=0, description="The available count to end at.")
    note: Optional[str] = Field(default=None, description="Optional note for the stock ledger.")
    sync_marketplaces: bool = Field(default=True, description="Push the new count to live marketplace listings.")

    @model_validator(mode="after")
    def _one_change(self) -> "AdjustQuantityInput":
        if (self.delta is None) == (self.set_to is None):
            raise ValueError("Pass exactly one of delta or set_to.")
        return self


class ListOrdersInput(_Page):
    status: Optional[str] = Field(
        default=None, description='Order status, e.g. "pending", "paid", "shipped", "delivered", "cancelled".'
    )
    platform: Optional[str] = Field(default=None, description='Only orders from this marketplace, e.g. "ebay".')
    order_number: Optional[str] = Field(default=None, description="Find one order by the number the buyer quotes.")
    updated_since: Optional[str] = Field(
        default=None, description="ISO 8601 time: only orders created or changed since then."
    )


class OrderIdInput(BaseModel):
    order_id: str = Field(description="The Crossly order id (a UUID from crossly_list_orders).")


class MarkShippedInput(BaseModel):
    order_id: str = Field(description="The Crossly order id.")
    tracking_number: Optional[str] = Field(default=None, description="Tracking number for the parcel.")
    carrier: Optional[str] = Field(default=None, description='Carrier, e.g. "USPS", "UPS", "FedEx".')

    @model_validator(mode="after")
    def _tracking_pair(self) -> "MarkShippedInput":
        if bool(self.tracking_number) != bool(self.carrier):
            raise ValueError("Pass tracking_number and carrier together, or neither.")
        return self


class ListOffersInput(BaseModel):
    source: Literal["crossly", "marketplaces"] = Field(
        default="crossly",
        description=(
            '"crossly": offers on your Crossly Shop listings (respond with offer_id). "marketplaces": buyer '
            "conversations on eBay, Poshmark, Mercari, Depop and others that need a reply, including pending "
            "offers (respond with conversation_id)."
        ),
    )
    status: Optional[Literal["pending", "accepted", "declined", "countered", "expired", "withdrawn"]] = Field(
        default="pending", description='Crossly offers only: status filter (default "pending").'
    )
    limit: int = Field(default=25, ge=1, le=100, description="Maximum rows.")


class RespondToOfferInput(BaseModel):
    action: Literal["accept", "decline", "counter"] = Field(description="What to do with the offer.")
    offer_id: Optional[str] = Field(default=None, description="A Crossly Shop offer id (source=crossly).")
    conversation_id: Optional[str] = Field(
        default=None, description="A marketplace conversation id carrying the offer (source=marketplaces)."
    )
    counter_price: Optional[float] = Field(
        default=None, gt=0, description="Your counter price in dollars. Required when action is counter."
    )

    @model_validator(mode="after")
    def _check(self) -> "RespondToOfferInput":
        if bool(self.offer_id) == bool(self.conversation_id):
            raise ValueError("Pass exactly one of offer_id or conversation_id.")
        if self.action == "counter" and self.counter_price is None:
            raise ValueError("counter_price is required to counter.")
        return self


class SalesSummaryInput(BaseModel):
    days: int = Field(default=30, ge=1, le=365, description="Calendar days back, today included (1-365).")
    timezone: Optional[str] = Field(
        default=None, description='IANA time zone for day boundaries, e.g. "America/New_York". Default UTC.'
    )


# ── Requests ─────────────────────────────────────────────────────────────────


def _search(a: SearchInput) -> Request:
    return "GET", "/v1/search", {"q": a.query, "types": _csv(a.types), "limit": a.limit}, None


def _list_listings(a: ListListingsInput) -> Request:
    return (
        "GET",
        "/v1/listings",
        {
            "page": a.page,
            "limit": a.limit,
            "status": a.status,
            "platform": a.platform,
            "sku": a.sku,
            "sortBy": a.sort_by,
            "sortOrder": a.sort_order,
        },
        None,
    )


def _get_listing(a: ListingIdInput) -> Request:
    return "GET", f"/v1/listings/{_id(a.listing_id)}", None, None


def _create_draft(a: CreateDraftInput) -> Request:
    body: Dict[str, Any] = {
        "defaultTitle": a.title,
        "brand": a.brand,
        "size": a.size,
        "condition": a.condition,
        "color": a.colors,
        "images": a.images,
        "sku": a.sku,
        "quantity": a.quantity,
        "costBasisCents": _cents(a.cost),
        "notes": a.notes,
    }
    return "POST", "/v1/inventory", None, {k: v for k, v in body.items() if v is not None}


def _update_price(a: UpdatePriceInput) -> Request:
    body: Dict[str, Any] = {"changes": {"price": a.price}}
    if a.platforms:
        body["platforms"] = a.platforms
    return "PATCH", f"/v1/listings/{_id(a.listing_id)}", None, body


def _crosspost(a: CrosspostInput) -> Request:
    if a.listing_id:
        body = {"listingIds": [a.listing_id], "platforms": a.platforms, "skipListed": True}
        return "POST", "/v1/listings/bulk-crosspost", None, body
    data: Dict[str, Any] = {"price": a.price, "description": a.description}
    if a.title:
        data["title"] = a.title
    return "POST", "/v1/listings", None, {"inventoryItemId": a.inventory_item_id, "platforms": a.platforms, "data": data}


def _delist(a: DelistInput) -> Request:
    return "DELETE", f"/v1/listings/{_id(a.listing_id)}", {"platforms": _csv(a.platforms)}, None


def _list_inventory(a: ListInventoryInput) -> Request:
    return (
        "GET",
        "/v1/inventory",
        {"page": a.page, "limit": a.limit, "search": a.search, "status": a.status, "sku": a.sku},
        None,
    )


def _adjust_quantity(a: AdjustQuantityInput) -> Request:
    body: Dict[str, Any] = {"reason": a.reason, "syncMarketplaces": a.sync_marketplaces}
    if a.delta is not None:
        body["delta"] = a.delta
    if a.set_to is not None:
        body["setTo"] = a.set_to
    if a.note:
        body["note"] = a.note
    return "POST", f"/v1/inventory/{_id(a.inventory_item_id)}/adjust", None, body


def _list_orders(a: ListOrdersInput) -> Request:
    return (
        "GET",
        "/v1/orders",
        {
            "page": a.page,
            "limit": a.limit,
            "status": a.status,
            "platform": a.platform,
            "orderNumber": a.order_number,
            "updatedSince": a.updated_since,
        },
        None,
    )


def _get_order(a: OrderIdInput) -> Request:
    return "GET", f"/v1/orders/{_id(a.order_id)}", None, None


def _mark_shipped(a: MarkShippedInput) -> Request:
    if a.tracking_number:
        body = {"trackingNumber": a.tracking_number, "carrier": a.carrier}
        return "POST", f"/v1/orders/{_id(a.order_id)}/tracking", None, body
    return "POST", "/v1/orders/bulk-mark-shipped", None, {"orderIds": [a.order_id]}


def _list_offers(a: ListOffersInput) -> Request:
    if a.source == "marketplaces":
        return "GET", "/v1/inbox", {"filter": "needs_reply", "limit": a.limit}, None
    return "GET", "/v1/offers", {"status": a.status, "limit": a.limit}, None


def _respond_to_offer(a: RespondToOfferInput) -> Request:
    if a.offer_id:
        body: Dict[str, Any] = {"action": a.action}
        if a.action == "counter":
            body["counterCents"] = _cents(a.counter_price)
        return "POST", f"/v1/offers/{_id(a.offer_id)}/respond", None, body
    body = {"action": a.action}
    if a.action == "counter":
        body["counterAmount"] = a.counter_price
    return "POST", f"/v1/inbox/{_id(str(a.conversation_id))}/offer", None, body


def _sales_summary(a: SalesSummaryInput) -> Request:
    return "GET", "/v1/analytics/summary", {"days": a.days, "tz": a.timezone}, None


# ── The tool set ─────────────────────────────────────────────────────────────

OPERATIONS: List[Operation] = [
    Operation(
        "crossly_search",
        "Search the seller's whole Crossly business at once: inventory, listings, orders, sales, customers and "
        "offers. Exact identifiers (SKU, barcode, order or tracking number, marketplace listing URL) rank first, "
        "then fuzzy title, brand and buyer matches. Use it to find the id of something before acting on it.",
        SearchInput,
        _search,
        read_only=True,
    ),
    Operation(
        "crossly_list_listings",
        "List the seller's listings across every connected marketplace (eBay, Poshmark, Mercari, Depop, Etsy, "
        "Shopify and more), with per-marketplace status and price. Filter by status, marketplace or SKU; paginated.",
        ListListingsInput,
        _list_listings,
        read_only=True,
    ),
    Operation(
        "crossly_get_listing",
        "Get one listing by id with every marketplace copy: its status, price, public URL and any publish error.",
        ListingIdInput,
        _get_listing,
        read_only=True,
    ),
    Operation(
        "crossly_create_draft_listing",
        "Save a new item to Crossly inventory as an unlisted draft. Nothing is published to any marketplace. "
        "Price and description are set when you publish it with crossly_crosspost_listing (pass the returned "
        "inventory item id as inventory_item_id).",
        CreateDraftInput,
        _create_draft,
    ),
    Operation(
        "crossly_update_listing_price",
        "Change a listing's price on every marketplace it is live on, or only on the ones you name. This "
        "updates live listings that buyers can see.",
        UpdatePriceInput,
        _update_price,
    ),
    Operation(
        "crossly_crosspost_listing",
        "Publish an item to one or more marketplaces: an existing listing (listing_id) to more marketplaces, "
        "or a draft inventory item (inventory_item_id, with price and description). This creates public "
        "listings; each marketplace is published by a background job, so check crossly_get_listing for the result.",
        CrosspostInput,
        _crosspost,
    ),
    Operation(
        "crossly_delist_listing",
        "DESTRUCTIVE: end a listing on every marketplace it is live on, or only on the marketplaces you name. "
        "Buyers can no longer purchase it there, and relisting may create a new marketplace listing. Confirm "
        "with the user before calling.",
        DelistInput,
        _delist,
        destructive=True,
    ),
    Operation(
        "crossly_list_inventory",
        "List inventory items (the physical stock behind listings) with quantities, SKUs and where each is "
        "listed. Search by text or exact SKU; paginated.",
        ListInventoryInput,
        _list_inventory,
        read_only=True,
    ),
    Operation(
        "crossly_adjust_inventory_quantity",
        "Change an inventory item's available quantity by a delta or to an exact count, with a reason for the "
        "stock ledger. By default the new count is pushed to its live marketplace listings.",
        AdjustQuantityInput,
        _adjust_quantity,
    ),
    Operation(
        "crossly_list_orders",
        "List orders from every marketplace with sale price, fees, buyer, line items and shipping status. Filter "
        "by status, marketplace, order number or update time; paginated.",
        ListOrdersInput,
        _list_orders,
        read_only=True,
    ),
    Operation(
        "crossly_get_order",
        "Get one order by id: line items, sale price, fees, buyer, ship-to address and tracking.",
        OrderIdInput,
        _get_order,
        read_only=True,
    ),
    Operation(
        "crossly_mark_order_shipped",
        "Mark an order shipped and tell the marketplace. Pass tracking_number and carrier to upload tracking "
        "(recommended); without them the order is only marked shipped.",
        MarkShippedInput,
        _mark_shipped,
    ),
    Operation(
        "crossly_list_offers",
        "List buyer offers waiting for the seller: offers on Crossly Shop listings (source=crossly) or buyer "
        "conversations on the marketplaces that need a reply, including pending offers (source=marketplaces).",
        ListOffersInput,
        _list_offers,
        read_only=True,
    ),
    Operation(
        "crossly_respond_to_offer",
        "DESTRUCTIVE: accept, decline or counter a buyer offer. Accepting can create a binding sale at that "
        "price and a decline cannot be undone. Use offer_id for a Crossly Shop offer or conversation_id for a "
        "marketplace conversation. Confirm with the user before calling.",
        RespondToOfferInput,
        _respond_to_offer,
        destructive=True,
    ),
    Operation(
        "crossly_get_sales_summary",
        "Headline sales numbers for the last N days across every marketplace: number of sales, units sold, "
        "revenue, marketplace fees, net sales and net profit (the *Cents fields are integer cents).",
        SalesSummaryInput,
        _sales_summary,
        read_only=True,
    ),
]

OPERATIONS_BY_NAME: Dict[str, Operation] = {op.name: op for op in OPERATIONS}
