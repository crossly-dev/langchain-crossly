"""langchain-tests standard integration tests against the live Crossly API.

Only the read-only tools run here (nothing is created, changed or delisted). Skipped unless CROSSLY_API_KEY is
set to a Crossly Personal Access Token.
"""

import os
from typing import Any, Dict, Type

import pytest
from langchain_core.tools import BaseTool
from langchain_tests.integration_tests import ToolsIntegrationTests

from langchain_crossly import (
    CrosslyGetSalesSummaryTool,
    CrosslyListInventoryTool,
    CrosslyListListingsTool,
    CrosslyListOffersTool,
    CrosslyListOrdersTool,
    CrosslySearchTool,
)

pytestmark = pytest.mark.skipif(
    not os.environ.get("CROSSLY_API_KEY"), reason="CROSSLY_API_KEY is not set"
)

READ_ONLY_EXAMPLES: Dict[Type[BaseTool], Dict[str, Any]] = {
    CrosslySearchTool: {"query": "shirt", "limit": 2},
    CrosslyListListingsTool: {"limit": 2},
    CrosslyListInventoryTool: {"limit": 2},
    CrosslyListOrdersTool: {"limit": 2},
    CrosslyListOffersTool: {"limit": 2},
    CrosslyGetSalesSummaryTool: {"days": 7},
}


def _suite(tool_cls: Type[BaseTool], example: Dict[str, Any]) -> type:
    class Suite(ToolsIntegrationTests):
        @property
        def tool_constructor(self) -> Type[BaseTool]:
            return tool_cls

        @property
        def tool_invoke_params_example(self) -> dict:
            return example

    Suite.__name__ = Suite.__qualname__ = f"Test{tool_cls.__name__}Integration"
    return Suite


for _cls, _example in READ_ONLY_EXAMPLES.items():
    _suite_cls = _suite(_cls, _example)
    globals()[_suite_cls.__name__] = _suite_cls
