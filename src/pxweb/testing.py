"""An in-memory PxWeb v1 server for tests, used with :class:`httpx.MockTransport`.

>>> fake = FakePxWeb("Data", tables=[...], metadata={"T.px": meta}, data={"T.px": jsonstat})
>>> client = PxWebClient("https://example.test/api/v1", "Data", "en", transport=httpx.MockTransport(fake))
"""

from __future__ import annotations

import copy
import json
from collections.abc import Mapping, Sequence
from itertools import product
from typing import Any

import httpx


class FakePxWeb:
    """Serves recorded responses and records every request in :attr:`requests`.

    ``tables`` is the database's table listing, ``metadata`` maps a table id to its metadata response, and
    ``data`` maps a table id to a full json-stat2 response. A data query is answered by slicing that response
    to the query's ``item`` and ``top`` selections; Variables left out of the query are returned in full.
    """

    def __init__(
        self,
        database: str,
        tables: Sequence[Mapping[str, Any]],
        metadata: Mapping[str, Mapping[str, Any]],
        data: Mapping[str, Mapping[str, Any]],
        *,
        max_cells: int = 50_000_000,
        max_calls: int = 500,
        time_window: int = 10,
    ):
        """Creates a fake serving ``database``, with the given limits in its ``?config`` response."""
        self.database = database
        self.tables = tables
        self.metadata = dict(metadata)
        self.data = dict(data)
        self.requests: list[httpx.Request] = []
        self.config = {"maxValues": max_cells, "maxCells": max_cells, "maxCalls": max_calls, "timeWindow": time_window}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        """Returns the recorded response for ``request`` (or a 400 if it matches nothing) and records the request."""
        self.requests.append(request)
        if request.url.query == b"config":
            return httpx.Response(200, json=self.config)
        last = request.url.path.rstrip("/").rsplit("/", 1)[-1]
        if last == self.database and request.method == "GET":
            return httpx.Response(200, json=self.tables)
        if last in self.metadata:
            if request.method == "GET":
                return httpx.Response(200, json=self.metadata[last])
            if last in self.data:
                return httpx.Response(200, json=slice_jsonstat(self.data[last], json.loads(request.content)))
        return httpx.Response(400, text="Bad Request")


def slice_jsonstat(full: Mapping[str, Any], body: Mapping[str, Any]) -> dict[str, Any]:
    """Returns the answer to the PxWeb query ``body``, sliced from the complete json-stat2 dataset ``full``."""
    dimension_ids, sizes = full["id"], full["size"]
    category_codes = [
        sorted(full["dimension"][dimension_id]["category"]["index"], key=full["dimension"][dimension_id]["category"]["index"].get)
        for dimension_id in dimension_ids
    ]
    selected_codes: dict[int, list[str]] = {}
    for item in body["query"]:
        selection = item["selection"]
        position = dimension_ids.index(item["code"])
        selected_codes[position] = (
            category_codes[position][: int(selection["values"][0])] if selection["filter"] == "top" else selection["values"]
        )
    kept_codes = [selected_codes.get(position, category_codes[position]) for position in range(len(dimension_ids))]
    strides = [1] * len(dimension_ids)
    for position in range(len(dimension_ids) - 2, -1, -1):
        strides[position] = strides[position + 1] * sizes[position + 1]

    values = [
        full["value"][sum(category_codes[position].index(code) * strides[position] for position, code in enumerate(combination))]
        for combination in product(*kept_codes)
    ]
    sliced: dict[str, Any] = copy.deepcopy(dict(full))
    sliced["size"] = [len(codes) for codes in kept_codes]
    for position, dimension_id in enumerate(dimension_ids):
        category = sliced["dimension"][dimension_id]["category"]
        category["index"] = {code: index for index, code in enumerate(kept_codes[position])}
        category["label"] = {code: category["label"][code] for code in kept_codes[position]}
    sliced["value"] = values
    return sliced
