"""Client for one PxWeb API v1 database.

Pass the server's API root (for example, ``https://host/App/api/v1``) as
``api_root``, and pass the language and database separately as ``lang``
and ``database``. The client appends those two segments to the API root.
"""

from __future__ import annotations

from collections.abc import Mapping
from importlib.metadata import version
from types import TracebackType
from typing import Any
from urllib.parse import quote

import httpx

from . import query as query_module
from .jsonstat import to_records
from .models import ServerLimits, TableInfo, TableMetadata
from .session import Session

USER_AGENT = f"pxweb-python/{version('pxweb-client')}"


class PxWebClient:
    """A client for one PxWeb v1 database: lists its tables, reads their metadata and fetches data as records."""

    def __init__(
        self,
        api_root: str,
        database: str,
        lang: str,
        *,
        timeout: float = 30.0,
        retries: int = 3,
        transport: httpx.BaseTransport | None = None,
        user_agent: str = USER_AGENT,
    ):
        """Creates a client for ``database`` in language ``lang``; makes no request until first used.

        Applications built on this client should pass their own ``user_agent`` so server operators can tell them apart.

        :param api_root: The part of the URL before the language, e.g. ``https://host/App/api/v1``.
        :param database: The database to read tables from.
        :param lang: The language code of the API, e.g. ``en``.
        :param timeout: Seconds before a request times out.
        :param retries: How many times a transient failure is retried.
        :param transport: An alternative httpx transport, e.g. :class:`httpx.MockTransport` in tests.
        :param user_agent: The ``User-Agent`` header to send.
        """
        self.api_root = api_root.rstrip("/")
        self.database = database
        self.lang = lang
        self.retries = retries
        self._http = httpx.Client(timeout=timeout, transport=transport, headers={"User-Agent": user_agent})
        self._session = Session(self._http, f"{self.api_root}/{lang}/?config", retries=retries)
        self._meta: dict[str, TableMetadata] = {}

    # -- plumbing -----------------------------------------------------------

    @property
    def base_url(self) -> str:
        """Returns the URL of the database, e.g. ``https://host/App/api/v1/en/Data``."""
        return f"{self.api_root}/{self.lang}/{self.database}"

    def close(self) -> None:
        """Closes the underlying HTTP connections."""
        self._http.close()

    def __enter__(self) -> PxWebClient:
        """Returns this client, so it can be used in a ``with`` block."""
        return self

    def __exit__(
        self, exception_type: type[BaseException] | None, exception: BaseException | None, traceback: TracebackType | None
    ) -> None:
        """Closes the client when the ``with`` block ends."""
        self.close()

    def _build_url(self, path: str = "") -> str:
        """Returns the URL of ``path`` within the database, with each segment percent-encoded."""
        path = "/".join(quote(segment) for segment in path.strip("/").split("/") if segment)
        return f"{self.base_url}/{path}" if path else self.base_url

    # -- API ----------------------------------------------------------------

    @property
    def limits(self) -> ServerLimits:
        """Returns the server's cell limit and rate limit, read from ``?config`` on first use (defaults if unavailable)."""
        return self._session.limits

    def _post_query(self, table: str, query: list[dict[str, Any]]) -> dict[str, Any]:
        """Posts a raw PxWeb query (list of ``{"code", "selection"}``) and returns the json-stat2 dataset."""
        body = {"query": query, "response": {"format": "json-stat2"}}
        dataset: dict[str, Any] = self._session.send("POST", self._build_url(table), json=body).json()
        return dataset

    def tables(self, path: str = "") -> list[TableInfo]:
        """Returns the tables (and folders) at ``path`` within the database.

        :param path: A folder within the database; empty for the top level.
        """
        return [TableInfo.from_json(entry) for entry in self._session.send("GET", self._build_url(path)).json()]

    def metadata(self, table: str) -> TableMetadata:
        """Returns the table's variables and values, fetched once and cached on the client.

        :param table: The table id, e.g. ``0156101S.px``.
        """
        if table not in self._meta:
            self._meta[table] = TableMetadata.from_json(self._session.send("GET", self._build_url(table)).json())
        return self._meta[table]

    def get_records(
        self, table: str, selections: Mapping[str, query_module.Selection] | None = None, *, codes: bool = False
    ) -> list[dict[str, Any]]:
        """Returns the table's data as a list of records, one per cell.

        Variables not mentioned in ``selections`` are fully selected. Queries over the server's cell limit
        are split and the results merged.

        :param table: The table id.
        :param selections: Maps a variable (code or label, case-insensitive) to a value code or label,
            a list of them, a glob pattern (``"20*"``, ``"*"``), or ``"top:N"``.
        :param codes: Also add a ``<variable>_code`` column holding each value's code.
        :raises QueryError: If a selection matches no variable or value, or is ambiguous.
        :raises APIError: If the server returns an error.
        """
        resolved = query_module.resolve(self.metadata(table), selections)
        records: list[dict[str, Any]] = []
        for chunk in query_module.split(resolved, self.limits.cell_limit):
            records.extend(to_records(self._post_query(table, [resolved_variable.to_json() for resolved_variable in chunk]), codes=codes))
        return records
