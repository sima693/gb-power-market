"""Small JSON client shared by the collectors."""

import httpx

from app.errors import CollectorError

MAX_PAGES = 50


class JsonClient:
    def __init__(
        self,
        base_url: str,
        timeout: float = 30.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._client = httpx.Client(
            base_url=base_url,
            timeout=timeout,
            transport=transport,
            headers={"Accept": "application/json", "User-Agent": "gb-power-market/0.1"},
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "JsonClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def get_json(self, url: str, params: dict | None = None) -> dict:
        try:
            response = self._client.get(url, params=params)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise CollectorError(f"Request failed: {exc}") from exc
        body = response.json()
        if not isinstance(body, dict):
            raise CollectorError(f"Expected a JSON object from {response.request.url}")
        return body

    def get_paginated(self, url: str, params: dict | None = None) -> dict:
        """Follow Octopus `next` links and return one object with every result."""
        first = self.get_json(url, params=params)
        results = list(first.get("results", []))
        next_url = first.get("next")
        pages = 0
        while next_url:
            pages += 1
            if pages > MAX_PAGES:
                raise CollectorError(f"Pagination exceeded {MAX_PAGES} pages for {url}")
            page = self.get_json(next_url)
            results.extend(page.get("results", []))
            next_url = page.get("next")
        return {**first, "results": results, "next": None}
