"""A small HTTP client for the Crossly seller REST API (https://crossly.net/api/v1).

Every call sends the Personal Access Token as a bearer token, a ``langchain-crossly/<version>`` User-Agent and,
for writes, an ``Idempotency-Key`` that stays the same across retries of that call. 429 responses are retried for
every method (honouring ``Retry-After``); 5xx and network errors only for reads.
"""

from __future__ import annotations

import asyncio
import email.utils
import json
import os
import time
import uuid
from typing import Any, Dict, Mapping, Optional

import httpx
from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

from ._version import PACKAGE, __version__

DEFAULT_BASE_URL = "https://crossly.net/api"
API_KEY_ENV = "CROSSLY_API_KEY"
BASE_URL_ENV = "CROSSLY_BASE_URL"

_READS = frozenset(("GET", "HEAD"))
_TRANSIENT = frozenset((500, 502, 503, 504))
_MAX_RETRY_WAIT = 10.0


class CrosslyError(Exception):
    """A failed Crossly API call (or missing configuration), with a message an agent can act on."""

    def __init__(self, message: str, status: Optional[int] = None, code: Optional[str] = None) -> None:
        super().__init__(message)
        self.status = status
        self.code = code


def _retry_after(value: Optional[str]) -> Optional[float]:
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        when = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    return max(0.0, when.timestamp() - time.time())


def _clean(params: Optional[Mapping[str, Any]]) -> Optional[Dict[str, Any]]:
    """Drop unset values and render booleans the way the API's query parser reads them."""
    if not params:
        return None
    out: Dict[str, Any] = {}
    for key, value in params.items():
        if value is None:
            continue
        out[key] = ("true" if value else "false") if isinstance(value, bool) else value
    return out or None


def _error(response: httpx.Response) -> CrosslyError:
    try:
        payload = response.json()
    except ValueError:
        payload = None
    code = message = correlation = None
    if isinstance(payload, dict):
        err = payload.get("error")
        if isinstance(err, dict):
            code, message = err.get("code"), err.get("message")
        elif isinstance(err, str):
            message = err
        message = message or payload.get("message")
        correlation = payload.get("correlationId")
    text = f"Crossly API error {response.status_code}"
    if code:
        text += f" {code}"
    text += f": {message or response.reason_phrase or 'request failed'}"
    if response.status_code == 401:
        text += " (check that CROSSLY_API_KEY is a valid crossly_pat_ token)"
    if correlation:
        text += f" [correlationId {correlation}]"
    return CrosslyError(text, status=response.status_code, code=code)


def _result(response: httpx.Response) -> Any:
    if response.status_code >= 400:
        raise _error(response)
    if not response.content:
        return {"ok": True, "status": response.status_code}
    try:
        return response.json()
    except ValueError:
        return {"ok": True, "status": response.status_code, "body": response.text}


class CrosslyAPIWrapper(BaseModel):
    """Configuration and transport for the Crossly seller API.

    ``api_key`` defaults to the ``CROSSLY_API_KEY`` environment variable (a Personal Access Token,
    ``crossly_pat_…``, from Crossly → Settings → Developer). It is read when the wrapper is built and checked
    when a tool runs, so a toolkit can be constructed before the key is configured.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    api_key: Optional[SecretStr] = Field(default=None)
    base_url: str = Field(default=DEFAULT_BASE_URL)
    timeout: float = Field(default=30.0)
    max_retries: int = Field(default=2)
    user_agent: str = Field(default=f"{PACKAGE}/{__version__}")

    @model_validator(mode="before")
    @classmethod
    def _from_env(cls, values: Any) -> Any:
        if not isinstance(values, dict):
            return values
        values = dict(values)
        if not values.get("api_key") and os.environ.get(API_KEY_ENV):
            values["api_key"] = os.environ[API_KEY_ENV]
        if not values.get("base_url") and os.environ.get(BASE_URL_ENV):
            values["base_url"] = os.environ[BASE_URL_ENV]
        return values

    def _headers(self, method: str, idempotency_key: Optional[str]) -> Dict[str, str]:
        if self.api_key is None or not self.api_key.get_secret_value():
            raise CrosslyError(
                f"No Crossly API key. Set the {API_KEY_ENV} environment variable to a Personal Access Token "
                "(crossly_pat_…, from Crossly → Settings → Developer) or pass api_key."
            )
        headers = {
            "Authorization": f"Bearer {self.api_key.get_secret_value()}",
            "Accept": "application/json",
            "User-Agent": self.user_agent,
        }
        if method not in _READS:
            headers["Idempotency-Key"] = idempotency_key or str(uuid.uuid4())
        return headers

    def _url(self, path: str) -> str:
        return self.base_url.rstrip("/") + path

    def _wait(self, method: str, attempt: int, response: Optional[httpx.Response]) -> Optional[float]:
        """Seconds to wait before retrying, or None when the call must not be retried."""
        if attempt >= self.max_retries:
            return None
        if response is None:
            retryable = method in _READS
        elif response.status_code == 429:
            retryable = True
        else:
            retryable = method in _READS and response.status_code in _TRANSIENT
        if not retryable:
            return None
        hinted = _retry_after(response.headers.get("Retry-After")) if response is not None else None
        return min(_MAX_RETRY_WAIT, hinted if hinted is not None else 0.5 * (2**attempt))

    def request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[Mapping[str, Any]] = None,
        body: Any = None,
    ) -> Any:
        """Call the API and return the decoded JSON. Raises CrosslyError on an error response."""
        headers = self._headers(method, None)
        attempt = 0
        with httpx.Client(timeout=self.timeout) as client:
            while True:
                response: Optional[httpx.Response] = None
                try:
                    response = client.request(
                        method, self._url(path), params=_clean(params), json=body, headers=headers
                    )
                except httpx.HTTPError as exc:
                    wait = self._wait(method, attempt, None)
                    if wait is None:
                        raise CrosslyError(f"Could not reach the Crossly API: {exc}") from exc
                else:
                    wait = self._wait(method, attempt, response) if response.status_code >= 429 else None
                    if wait is None:
                        return _result(response)
                time.sleep(wait)
                attempt += 1

    async def arequest(
        self,
        method: str,
        path: str,
        *,
        params: Optional[Mapping[str, Any]] = None,
        body: Any = None,
    ) -> Any:
        """Async :meth:`request`."""
        headers = self._headers(method, None)
        attempt = 0
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            while True:
                response: Optional[httpx.Response] = None
                try:
                    response = await client.request(
                        method, self._url(path), params=_clean(params), json=body, headers=headers
                    )
                except httpx.HTTPError as exc:
                    wait = self._wait(method, attempt, None)
                    if wait is None:
                        raise CrosslyError(f"Could not reach the Crossly API: {exc}") from exc
                else:
                    wait = self._wait(method, attempt, response) if response.status_code >= 429 else None
                    if wait is None:
                        return _result(response)
                await asyncio.sleep(wait)
                attempt += 1


def to_json(value: Any) -> str:
    """Compact JSON for a tool's string output."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)
