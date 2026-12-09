"""A small client for the Algo Trader Tools API (https://algotradertools.com/docs).

Every request carries the workspace's API key as a Bearer token. The key's scopes decide what it may do: a key
without `copiers:write` gets `insufficient_scope` from the write tools, whatever the plugin sends.
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import Any

import httpx

API_ORIGIN = "https://api.algotradertools.com"
VERSION = "0.1.0"
USER_AGENT = f"algo-trader-tools-dify/{VERSION}"

CONNECT_TIMEOUT = 10.0
# Deleting a copier or removing a follower with close_positions waits for the terminals to close every copy.
READ_TIMEOUT = 90.0
KEY_PREFIX = "att_"


class ApiError(Exception):
    """An RFC 9457 problem the API answered with, or a transport failure."""

    def __init__(
        self,
        status: int,
        code: str,
        detail: str,
        *,
        errors: list[dict[str, Any]] | None = None,
        request_id: str | None = None,
        doc_url: str | None = None,
        retry_after: str | None = None,
    ) -> None:
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail
        self.errors = errors or []
        self.request_id = request_id
        self.doc_url = doc_url
        self.retry_after = retry_after

    def __str__(self) -> str:
        lines = [f"{self.detail} ({self.code}, HTTP {self.status})"]
        for error in self.errors:
            where = error.get("path") or "request"
            lines.append(f"- {where}: {error.get('message') or error.get('code')}")
        if self.retry_after:
            lines.append(f"Retry after {self.retry_after} seconds.")
        if self.doc_url:
            lines.append(f"See {self.doc_url}")
        if self.request_id:
            lines.append(f"Request ID: {self.request_id}")
        return "\n".join(lines)


def _problem(response: httpx.Response) -> ApiError:
    try:
        payload = response.json()
    except ValueError:
        payload = None
    if not isinstance(payload, dict):
        payload = {}
    detail = payload.get("detail") or payload.get("title") or response.reason_phrase or "Request failed"
    return ApiError(
        response.status_code,
        str(payload.get("code") or f"http_{response.status_code}"),
        str(detail),
        errors=[e for e in payload.get("errors") or [] if isinstance(e, dict)],
        request_id=payload.get("request_id") or response.headers.get("x-request-id"),
        doc_url=payload.get("doc_url"),
        retry_after=response.headers.get("retry-after"),
    )


class AlgoTraderToolsClient:
    def __init__(
        self,
        api_key: str,
        *,
        origin: str = API_ORIGIN,
        http: httpx.Client | None = None,
        sleep=time.sleep,
    ) -> None:
        api_key = (api_key or "").strip()
        if not api_key:
            raise ApiError(
                401, "missing_api_key", "No API key is set. Add your Algo Trader Tools API key to the plugin."
            )
        self.api_key = api_key
        self.origin = origin.rstrip("/")
        self._http = http or httpx.Client(timeout=httpx.Timeout(READ_TIMEOUT, connect=CONNECT_TIMEOUT))
        self._sleep = sleep

    def _headers(self, with_body: bool) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        if with_body:
            headers["Content-Type"] = "application/json"
        return headers

    def _send(self, method: str, path: str, *, params: Mapping[str, str], body: Any) -> httpx.Response:
        url = f"{self.origin}{path}"
        # One retry for a dropped connection or an overloaded edge, for reads only: a retried POST /v1/copiers can
        # create a second copier, and a retried close can't be told from the first.
        retryable = method == "GET"
        kwargs: dict[str, Any] = {"params": dict(params), "headers": self._headers(body is not None)}
        if body is not None:
            kwargs["json"] = body
        for attempt in (1, 2):
            try:
                response = self._http.request(method, url, **kwargs)
            except httpx.TimeoutException as exc:
                if retryable and attempt == 1:
                    continue
                raise ApiError(
                    504,
                    "timeout",
                    "Algo Trader Tools did not answer in time. Check the result (for example with a get or list tool) "
                    "before you try again.",
                ) from exc
            except httpx.TransportError as exc:
                if retryable and attempt == 1:
                    self._sleep(1.0)
                    continue
                raise ApiError(503, "network_error", f"Could not reach Algo Trader Tools: {exc}") from exc
            if response.status_code in (502, 503, 504) and retryable and attempt == 1:
                self._sleep(1.0)
                continue
            return response
        raise AssertionError("unreachable")

    def call(
        self, method: str, path: str, *, params: Mapping[str, str] | None = None, body: Any = None
    ) -> dict[str, Any] | None:
        """The operation's JSON answer; None for one without a body (the deletions)."""
        response = self._send(method, path, params=params or {}, body=body)
        if response.status_code >= 400:
            raise _problem(response)
        if response.status_code == 204 or not response.content:
            return None
        try:
            payload = response.json()
        except ValueError as exc:
            raise ApiError(
                response.status_code, "invalid_response", "Algo Trader Tools sent an unreadable answer."
            ) from exc
        if not isinstance(payload, dict):
            raise ApiError(response.status_code, "invalid_response", "Algo Trader Tools sent an unexpected answer.")
        return payload
