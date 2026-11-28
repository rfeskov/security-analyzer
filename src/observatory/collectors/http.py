from __future__ import annotations

import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlsplit

import httpx
from tenacity import Retrying, retry_if_exception_type, stop_after_attempt, wait_exponential

from observatory import __version__
from observatory.errors import CollectionError


class TransientHTTPError(Exception):
    pass


@dataclass(frozen=True)
class HttpResult:
    content: bytes
    data: Any
    status_code: int
    url: str
    etag: str | None
    links: dict[str, dict[str, str]]


class HttpClient:
    def __init__(
        self,
        *,
        timeout_seconds: float,
        retry_attempts: int,
        github_token: str | None = None,
        max_rate_limit_wait_seconds: float = 900,
    ) -> None:
        self.retry_attempts = retry_attempts
        self.max_rate_limit_wait_seconds = max_rate_limit_wait_seconds
        self.github_token = github_token
        self.client = httpx.Client(
            timeout=httpx.Timeout(timeout_seconds),
            headers={"User-Agent": f"opensource-security-observatory/{__version__}"},
            follow_redirects=True,
        )

    def close(self) -> None:
        self.client.close()

    def __enter__(self) -> HttpClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def get(
        self,
        url: str,
        *,
        params: dict[str, str | int] | None = None,
        allowed_statuses: tuple[int, ...] = (200,),
    ) -> HttpResult:
        for rate_attempt in range(self.retry_attempts):
            try:
                response = self._request_with_retries(url, params)
            except (httpx.HTTPError, TransientHTTPError) as exc:
                raise CollectionError(f"HTTP request failed: {url}: {exc}") from exc
            if response.status_code in {403, 429} and self._is_rate_limited(response):
                if rate_attempt + 1 >= self.retry_attempts:
                    break
                wait_seconds = self._retry_delay(response, rate_attempt)
                if wait_seconds > self.max_rate_limit_wait_seconds:
                    raise CollectionError(
                        f"Rate limit requires waiting {wait_seconds:.0f}s; "
                        "rerun later with --resume"
                    )
                time.sleep(max(wait_seconds, 0))
                continue
            if response.status_code not in allowed_statuses:
                raise CollectionError(
                    f"Unexpected HTTP {response.status_code} for {response.url}: "
                    f"{response.text[:300]}"
                )
            try:
                data = response.json() if response.content.strip() else None
            except json.JSONDecodeError as exc:
                if response.status_code != 200 and response.status_code in allowed_statuses:
                    data = None
                else:
                    raise CollectionError(f"Invalid JSON from {response.url}") from exc
            return HttpResult(
                content=response.content,
                data=data,
                status_code=response.status_code,
                url=str(response.url),
                etag=response.headers.get("etag"),
                links={key or "": value for key, value in response.links.items()},
            )
        raise CollectionError(f"Rate limit retries exhausted for {url}")

    def _request_with_retries(
        self,
        url: str,
        params: dict[str, str | int] | None,
    ) -> httpx.Response:
        retryer = Retrying(
            stop=stop_after_attempt(self.retry_attempts),
            wait=wait_exponential(multiplier=0.2, max=5),
            retry=retry_if_exception_type((httpx.TransportError, TransientHTTPError)),
            reraise=True,
        )
        return retryer(self._send, url, params)

    def _send(
        self,
        url: str,
        params: dict[str, str | int] | None,
    ) -> httpx.Response:
        headers = {"Accept": "application/json"}
        if urlsplit(url).hostname == "api.github.com":
            headers["Accept"] = "application/vnd.github+json"
            headers["X-GitHub-Api-Version"] = "2026-03-10"
            if self.github_token:
                headers["Authorization"] = f"Bearer {self.github_token}"
        response = self.client.get(url, params=params, headers=headers)
        if response.status_code >= 500:
            raise TransientHTTPError(f"HTTP {response.status_code}")
        return response

    @staticmethod
    def _is_rate_limited(response: httpx.Response) -> bool:
        return (
            response.status_code == 429
            or response.headers.get("x-ratelimit-remaining") == "0"
            or "retry-after" in response.headers
        )

    @staticmethod
    def _retry_delay(response: httpx.Response, attempt: int) -> float:
        retry_after = response.headers.get("retry-after")
        if retry_after:
            try:
                return float(retry_after)
            except ValueError:
                try:
                    return max(
                        0.0,
                        (parsedate_to_datetime(retry_after) - datetime.now(UTC)).total_seconds(),
                    )
                except (TypeError, ValueError):
                    pass
        reset = response.headers.get("x-ratelimit-reset")
        if reset:
            try:
                return max(0.0, float(reset) - datetime.now(UTC).timestamp())
            except ValueError:
                pass
        return min(2.0**attempt, 30.0)
