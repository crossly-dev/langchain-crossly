"""The Crossly toolkit: every Crossly seller tool, sharing one configured API wrapper."""

from __future__ import annotations

from typing import Any, List, Optional, Sequence

from langchain_core.tools import BaseTool, BaseToolkit
from pydantic import ConfigDict, Field

from langchain_crossly._client import CrosslyAPIWrapper
from langchain_crossly.tools import ALL_TOOLS


class CrosslyToolkit(BaseToolkit):
    """Crossly toolkit: listings, crossposting, inventory, orders, offers and sales for a reseller.

    Setup:
        Install ``langchain-crossly`` and set ``CROSSLY_API_KEY`` to a Crossly Personal Access Token
        (``crossly_pat_…``, from Crossly → Settings → Developer).

        .. code-block:: bash

            pip install -U langchain-crossly
            export CROSSLY_API_KEY="crossly_pat_..."

    Key init args:
        api_wrapper: CrosslyAPIWrapper
            Connection settings; built from the environment when omitted.
        read_only: bool
            Only the tools that read data (no listing, pricing, stock, shipping or offer changes).
        include_destructive: bool
            Include the tools that end listings or answer offers (default True).
        selected_tools: Optional[Sequence[str]]
            Only these tool names, e.g. ``["crossly_list_listings", "crossly_get_order"]``.

    Instantiate:
        .. code-block:: python

            from langchain_crossly import CrosslyToolkit

            toolkit = CrosslyToolkit()

    Tools:
        .. code-block:: python

            tools = toolkit.get_tools()
            for tool in tools:
                print(tool.name)

    Use within an agent:
        .. code-block:: python

            from langchain.agents import create_agent

            agent = create_agent("anthropic:claude-sonnet-4-5", tools)
            agent.invoke({"messages": [("user", "What sold this week, and what is still waiting to ship?")]})
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    api_wrapper: CrosslyAPIWrapper = Field(default_factory=CrosslyAPIWrapper)
    read_only: bool = False
    include_destructive: bool = True
    selected_tools: Optional[Sequence[str]] = None

    def __init__(self, api_key: Optional[str] = None, **kwargs: Any) -> None:
        if api_key is not None and "api_wrapper" not in kwargs:
            kwargs["api_wrapper"] = CrosslyAPIWrapper(api_key=api_key)
        super().__init__(**kwargs)

    def get_tools(self) -> List[BaseTool]:
        """The selected Crossly tools, all sharing this toolkit's API wrapper."""
        tools: List[BaseTool] = []
        for cls in ALL_TOOLS:
            tool = cls(api_wrapper=self.api_wrapper)
            op = tool._operation
            if self.read_only and not op.read_only:
                continue
            if not self.include_destructive and op.destructive:
                continue
            if self.selected_tools is not None and tool.name not in self.selected_tools:
                continue
            tools.append(tool)
        return tools
