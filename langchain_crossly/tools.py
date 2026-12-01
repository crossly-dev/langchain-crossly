"""LangChain tools for the Crossly seller API.

Each tool is a :class:`~langchain_core.tools.BaseTool` with a pydantic argument schema. It makes one REST call to
https://crossly.net/api/v1 and returns the JSON response as a string. API errors come back to the agent as the
tool's output (``handle_tool_error=True``) so it can correct its arguments or tell the user.
"""

from __future__ import annotations

from typing import Any, Callable, Optional, Type, Union

from langchain_core.callbacks import AsyncCallbackManagerForToolRun, CallbackManagerForToolRun
from langchain_core.tools import BaseTool, ToolException
from pydantic import BaseModel, Field, SecretStr

from langchain_crossly._client import CrosslyAPIWrapper, CrosslyError, to_json
from langchain_crossly._operations import (
    AdjustQuantityInput,
    CreateDraftInput,
    CrosspostInput,
    DelistInput,
    ListInventoryInput,
    ListListingsInput,
    ListOffersInput,
    ListOrdersInput,
    ListingIdInput,
    MarkShippedInput,
    OrderIdInput,
    RespondToOfferInput,
    SalesSummaryInput,
    SearchInput,
    UpdatePriceInput,
    OPERATIONS_BY_NAME,
    Operation,
)



def _validation_message(error: Any) -> str:
    """The validation problems in words the model can act on."""
    try:
        problems = [
            (".".join(str(p) for p in e.get("loc", ())) + ": " if e.get("loc") else "") + e["msg"].removeprefix("Value error, ")
            for e in error.errors()
        ]
    except Exception:  # noqa: BLE001
        return f"Invalid arguments: {error}"
    return "Invalid arguments: " + "; ".join(problems)


class CrosslyBaseTool(BaseTool):
    """Base class for the Crossly tools: one operation, one REST call."""

    api_wrapper: CrosslyAPIWrapper = Field(default_factory=CrosslyAPIWrapper)
    """Connection settings. Built from ``CROSSLY_API_KEY`` when not given."""

    handle_tool_error: bool = True
    handle_validation_error: Union[bool, str, Callable[[Any], str], None] = Field(
        default_factory=lambda: _validation_message
    )

    destructive: bool = False
    """True for tools that end listings or answer offers: confirm with the user before running them."""

    def __init__(self, api_key: Optional[str] = None, **kwargs: Any) -> None:
        if api_key is not None and "api_wrapper" not in kwargs:
            kwargs["api_wrapper"] = CrosslyAPIWrapper(api_key=api_key)
        super().__init__(**kwargs)

    @property
    def api_key(self) -> Optional[SecretStr]:
        """The Personal Access Token in use (from ``CROSSLY_API_KEY`` unless given)."""
        return self.api_wrapper.api_key

    @property
    def _operation(self) -> Operation:
        return OPERATIONS_BY_NAME[self.name]

    def _request(self, kwargs: dict) -> Any:
        return self._operation.build(self._operation.args_schema(**kwargs))

    def _run(self, run_manager: Optional[CallbackManagerForToolRun] = None, **kwargs: Any) -> str:
        method, path, params, body = self._request(kwargs)
        try:
            return to_json(self.api_wrapper.request(method, path, params=params, body=body))
        except CrosslyError as exc:
            raise ToolException(str(exc)) from exc

    async def _arun(self, run_manager: Optional[AsyncCallbackManagerForToolRun] = None, **kwargs: Any) -> str:
        method, path, params, body = self._request(kwargs)
        try:
            return to_json(await self.api_wrapper.arequest(method, path, params=params, body=body))
        except CrosslyError as exc:
            raise ToolException(str(exc)) from exc


class CrosslySearchTool(CrosslyBaseTool):
    """Crossly tool ``crossly_search``.

    Setup:
        ``pip install -U langchain-crossly`` and set ``CROSSLY_API_KEY``.

    Instantiate:
        .. code-block:: python

            from langchain_crossly import CrosslySearchTool

            tool = CrosslySearchTool()
    """

    name: str = "crossly_search"
    description: str = OPERATIONS_BY_NAME["crossly_search"].description
    args_schema: Type[BaseModel] = SearchInput
    destructive: bool = OPERATIONS_BY_NAME["crossly_search"].destructive


class CrosslyListListingsTool(CrosslyBaseTool):
    """Crossly tool ``crossly_list_listings``.

    Setup:
        ``pip install -U langchain-crossly`` and set ``CROSSLY_API_KEY``.

    Instantiate:
        .. code-block:: python

            from langchain_crossly import CrosslyListListingsTool

            tool = CrosslyListListingsTool()
    """

    name: str = "crossly_list_listings"
    description: str = OPERATIONS_BY_NAME["crossly_list_listings"].description
    args_schema: Type[BaseModel] = ListListingsInput
    destructive: bool = OPERATIONS_BY_NAME["crossly_list_listings"].destructive


class CrosslyGetListingTool(CrosslyBaseTool):
    """Crossly tool ``crossly_get_listing``.

    Setup:
        ``pip install -U langchain-crossly`` and set ``CROSSLY_API_KEY``.

    Instantiate:
        .. code-block:: python

            from langchain_crossly import CrosslyGetListingTool

            tool = CrosslyGetListingTool()
    """

    name: str = "crossly_get_listing"
    description: str = OPERATIONS_BY_NAME["crossly_get_listing"].description
    args_schema: Type[BaseModel] = ListingIdInput
    destructive: bool = OPERATIONS_BY_NAME["crossly_get_listing"].destructive


class CrosslyCreateDraftListingTool(CrosslyBaseTool):
    """Crossly tool ``crossly_create_draft_listing``.

    Setup:
        ``pip install -U langchain-crossly`` and set ``CROSSLY_API_KEY``.

    Instantiate:
        .. code-block:: python

            from langchain_crossly import CrosslyCreateDraftListingTool

            tool = CrosslyCreateDraftListingTool()
    """

    name: str = "crossly_create_draft_listing"
    description: str = OPERATIONS_BY_NAME["crossly_create_draft_listing"].description
    args_schema: Type[BaseModel] = CreateDraftInput
    destructive: bool = OPERATIONS_BY_NAME["crossly_create_draft_listing"].destructive


class CrosslyUpdateListingPriceTool(CrosslyBaseTool):
    """Crossly tool ``crossly_update_listing_price``.

    Setup:
        ``pip install -U langchain-crossly`` and set ``CROSSLY_API_KEY``.

    Instantiate:
        .. code-block:: python

            from langchain_crossly import CrosslyUpdateListingPriceTool

            tool = CrosslyUpdateListingPriceTool()
    """

    name: str = "crossly_update_listing_price"
    description: str = OPERATIONS_BY_NAME["crossly_update_listing_price"].description
    args_schema: Type[BaseModel] = UpdatePriceInput
    destructive: bool = OPERATIONS_BY_NAME["crossly_update_listing_price"].destructive


class CrosslyCrosspostListingTool(CrosslyBaseTool):
    """Crossly tool ``crossly_crosspost_listing``.

    Setup:
        ``pip install -U langchain-crossly`` and set ``CROSSLY_API_KEY``.

    Instantiate:
        .. code-block:: python

            from langchain_crossly import CrosslyCrosspostListingTool

            tool = CrosslyCrosspostListingTool()
    """

    name: str = "crossly_crosspost_listing"
    description: str = OPERATIONS_BY_NAME["crossly_crosspost_listing"].description
    args_schema: Type[BaseModel] = CrosspostInput
    destructive: bool = OPERATIONS_BY_NAME["crossly_crosspost_listing"].destructive


class CrosslyDelistListingTool(CrosslyBaseTool):
    """Crossly tool ``crossly_delist_listing``.

    Setup:
        ``pip install -U langchain-crossly`` and set ``CROSSLY_API_KEY``.

    Instantiate:
        .. code-block:: python

            from langchain_crossly import CrosslyDelistListingTool

            tool = CrosslyDelistListingTool()
    """

    name: str = "crossly_delist_listing"
    description: str = OPERATIONS_BY_NAME["crossly_delist_listing"].description
    args_schema: Type[BaseModel] = DelistInput
    destructive: bool = OPERATIONS_BY_NAME["crossly_delist_listing"].destructive


class CrosslyListInventoryTool(CrosslyBaseTool):
    """Crossly tool ``crossly_list_inventory``.

    Setup:
        ``pip install -U langchain-crossly`` and set ``CROSSLY_API_KEY``.

    Instantiate:
        .. code-block:: python

            from langchain_crossly import CrosslyListInventoryTool

            tool = CrosslyListInventoryTool()
    """

    name: str = "crossly_list_inventory"
    description: str = OPERATIONS_BY_NAME["crossly_list_inventory"].description
    args_schema: Type[BaseModel] = ListInventoryInput
    destructive: bool = OPERATIONS_BY_NAME["crossly_list_inventory"].destructive


class CrosslyAdjustInventoryQuantityTool(CrosslyBaseTool):
    """Crossly tool ``crossly_adjust_inventory_quantity``.

    Setup:
        ``pip install -U langchain-crossly`` and set ``CROSSLY_API_KEY``.

    Instantiate:
        .. code-block:: python

            from langchain_crossly import CrosslyAdjustInventoryQuantityTool

            tool = CrosslyAdjustInventoryQuantityTool()
    """

    name: str = "crossly_adjust_inventory_quantity"
    description: str = OPERATIONS_BY_NAME["crossly_adjust_inventory_quantity"].description
    args_schema: Type[BaseModel] = AdjustQuantityInput
    destructive: bool = OPERATIONS_BY_NAME["crossly_adjust_inventory_quantity"].destructive


class CrosslyListOrdersTool(CrosslyBaseTool):
    """Crossly tool ``crossly_list_orders``.

    Setup:
        ``pip install -U langchain-crossly`` and set ``CROSSLY_API_KEY``.

    Instantiate:
        .. code-block:: python

            from langchain_crossly import CrosslyListOrdersTool

            tool = CrosslyListOrdersTool()
    """

    name: str = "crossly_list_orders"
    description: str = OPERATIONS_BY_NAME["crossly_list_orders"].description
    args_schema: Type[BaseModel] = ListOrdersInput
    destructive: bool = OPERATIONS_BY_NAME["crossly_list_orders"].destructive


class CrosslyGetOrderTool(CrosslyBaseTool):
    """Crossly tool ``crossly_get_order``.

    Setup:
        ``pip install -U langchain-crossly`` and set ``CROSSLY_API_KEY``.

    Instantiate:
        .. code-block:: python

            from langchain_crossly import CrosslyGetOrderTool

            tool = CrosslyGetOrderTool()
    """

    name: str = "crossly_get_order"
    description: str = OPERATIONS_BY_NAME["crossly_get_order"].description
    args_schema: Type[BaseModel] = OrderIdInput
    destructive: bool = OPERATIONS_BY_NAME["crossly_get_order"].destructive


class CrosslyMarkOrderShippedTool(CrosslyBaseTool):
    """Crossly tool ``crossly_mark_order_shipped``.

    Setup:
        ``pip install -U langchain-crossly`` and set ``CROSSLY_API_KEY``.

    Instantiate:
        .. code-block:: python

            from langchain_crossly import CrosslyMarkOrderShippedTool

            tool = CrosslyMarkOrderShippedTool()
    """

    name: str = "crossly_mark_order_shipped"
    description: str = OPERATIONS_BY_NAME["crossly_mark_order_shipped"].description
    args_schema: Type[BaseModel] = MarkShippedInput
    destructive: bool = OPERATIONS_BY_NAME["crossly_mark_order_shipped"].destructive


class CrosslyListOffersTool(CrosslyBaseTool):
    """Crossly tool ``crossly_list_offers``.

    Setup:
        ``pip install -U langchain-crossly`` and set ``CROSSLY_API_KEY``.

    Instantiate:
        .. code-block:: python

            from langchain_crossly import CrosslyListOffersTool

            tool = CrosslyListOffersTool()
    """

    name: str = "crossly_list_offers"
    description: str = OPERATIONS_BY_NAME["crossly_list_offers"].description
    args_schema: Type[BaseModel] = ListOffersInput
    destructive: bool = OPERATIONS_BY_NAME["crossly_list_offers"].destructive


class CrosslyRespondToOfferTool(CrosslyBaseTool):
    """Crossly tool ``crossly_respond_to_offer``.

    Setup:
        ``pip install -U langchain-crossly`` and set ``CROSSLY_API_KEY``.

    Instantiate:
        .. code-block:: python

            from langchain_crossly import CrosslyRespondToOfferTool

            tool = CrosslyRespondToOfferTool()
    """

    name: str = "crossly_respond_to_offer"
    description: str = OPERATIONS_BY_NAME["crossly_respond_to_offer"].description
    args_schema: Type[BaseModel] = RespondToOfferInput
    destructive: bool = OPERATIONS_BY_NAME["crossly_respond_to_offer"].destructive


class CrosslyGetSalesSummaryTool(CrosslyBaseTool):
    """Crossly tool ``crossly_get_sales_summary``.

    Setup:
        ``pip install -U langchain-crossly`` and set ``CROSSLY_API_KEY``.

    Instantiate:
        .. code-block:: python

            from langchain_crossly import CrosslyGetSalesSummaryTool

            tool = CrosslyGetSalesSummaryTool()
    """

    name: str = "crossly_get_sales_summary"
    description: str = OPERATIONS_BY_NAME["crossly_get_sales_summary"].description
    args_schema: Type[BaseModel] = SalesSummaryInput
    destructive: bool = OPERATIONS_BY_NAME["crossly_get_sales_summary"].destructive


ALL_TOOLS = [
    CrosslySearchTool,
    CrosslyListListingsTool,
    CrosslyGetListingTool,
    CrosslyCreateDraftListingTool,
    CrosslyUpdateListingPriceTool,
    CrosslyCrosspostListingTool,
    CrosslyDelistListingTool,
    CrosslyListInventoryTool,
    CrosslyAdjustInventoryQuantityTool,
    CrosslyListOrdersTool,
    CrosslyGetOrderTool,
    CrosslyMarkOrderShippedTool,
    CrosslyListOffersTool,
    CrosslyRespondToOfferTool,
    CrosslyGetSalesSummaryTool,
]
"""Every Crossly tool class, in toolkit order."""
