"""The base class of every tool: one API operation, called with the workspace's API key."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from .client import AlgoTraderToolsClient, ApiError
from .operations import OPERATIONS
from .params import ParameterError, split
from .summary import describe

#: What a tool answers for an operation that succeeds without a body (the deletions, 204).
DELETED = {"deleted": True}


class AlgoTraderToolsError(Exception):
    """What a tool call failed on, worded for the person or model that made the call."""


class OperationTool(Tool):
    """Subclasses name their operation; the request, the errors and the messages are the same for all."""

    operation: str = ""

    def api(self) -> AlgoTraderToolsClient:
        return AlgoTraderToolsClient(self.runtime.credentials.get("api_key", ""))

    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        operation = OPERATIONS[self.operation]
        try:
            path, query, body = split(operation, tool_parameters)
            result = self.api().call(operation.method, path, params=query, body=body)
        except (ParameterError, ApiError) as exc:
            raise AlgoTraderToolsError(str(exc)) from None
        result = DELETED if result is None else result
        yield self.create_text_message(describe(self.operation, result))
        yield self.create_json_message(result)
        # Each top-level field as its own variable, for the nodes after this one.
        for name, value in result.items():
            if value is not None:
                yield self.create_variable_message(name, value)
