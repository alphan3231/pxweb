import json
from typing import Any

import httpx
import pytest

from pxweb import APIError, PxWebClient, QueryError, ServerLimits
from pxweb.testing import FakePxWeb

from .conftest import make_fake_server

TABLE = "0156101S.px"
STATION = "METEOROLOGICAL STATION"


def bodies(fake_server: FakePxWeb) -> list[dict[str, Any]]:
    """Returns the JSON bodies of the POST requests ``fake_server`` received."""
    return [json.loads(request.content) for request in fake_server.requests if request.method == "POST"]


def test_labels_and_top_and_unmentioned_variables_selected_explicitly(pxweb_client: PxWebClient, fake_server: FakePxWeb) -> None:
    records = pxweb_client.get_records(TABLE, {"meteorological station": ["Ljubljana, Bežigrad", "11"], "PERIOD, YEAR": "top:2"})

    (body,) = bodies(fake_server)
    selections_by_variable = {query_item["code"]: query_item["selection"] for query_item in body["query"]}
    assert selections_by_variable["METEOROLOŠKA POSTAJA"] == {"filter": "item", "values": ["10", "11"]}
    assert selections_by_variable["OBDOBJE, LETO"] == {"filter": "top", "values": ["2"]}
    # MEASURE has elimination=True; omitting it would silently drop it, so it must be sent.
    assert selections_by_variable["MERITVE"]["values"] == [str(i) for i in range(13)]
    assert body["response"] == {"format": "json-stat2"}

    assert len(records) == 2 * 2 * 13
    (record,) = [
        record
        for record in records
        if record[STATION] == "Maribor, Tabor" and record["PERIOD, YEAR"] == "1981-1990" and record["MEASURE"] == "January"
    ]
    assert record["value"] == -0.9


def test_codes_columns(pxweb_client: PxWebClient) -> None:
    records = pxweb_client.get_records(TABLE, {STATION: "10", "PERIOD, YEAR": "1981-1990", "MEASURE": "January"}, codes=True)
    assert records == [
        {
            STATION: "Ljubljana, Bežigrad",
            f"{STATION}_code": "10",
            "PERIOD, YEAR": "1981-1990",
            "PERIOD, YEAR_code": "1981-1990",
            "MEASURE": "January",
            "MEASURE_code": "1",
            "value": -1.1,
        }
    ]


def test_glob_pattern(pxweb_client: PxWebClient, fake_server: FakePxWeb) -> None:
    pxweb_client.get_records(TABLE, {STATION: ["Ljubljana*", "Maribor*"], "PERIOD, YEAR": "19*", "MEASURE": "0"})
    selections_by_variable = {query_item["code"]: query_item["selection"]["values"] for query_item in bodies(fake_server)[0]["query"]}
    assert selections_by_variable["METEOROLOŠKA POSTAJA"] == ["10", "11"]
    assert selections_by_variable["OBDOBJE, LETO"] == ["1981-1990", "1991-2000"]


def test_unknown_variable_lists_choices(pxweb_client: PxWebClient) -> None:
    with pytest.raises(QueryError, match="Available: 'METEOROLOGICAL STATION'"):
        pxweb_client.get_records(TABLE, {"REGION": "x"})


def test_unknown_value_lists_choices(pxweb_client: PxWebClient) -> None:
    with pytest.raises(QueryError, match="'Ljubljana' is not a value of 'METEOROLOGICAL STATION'.*Bilje"):
        pxweb_client.get_records(TABLE, {STATION: "Ljubljana"})


def test_large_query_is_split_and_merged() -> None:
    fake_server = make_fake_server(max_cells=30)
    with PxWebClient("https://example.test/api/v1", "Data", "en", transport=httpx.MockTransport(fake_server)) as pxweb_client:
        records = pxweb_client.get_records(TABLE, {STATION: ["10", "11"], "PERIOD, YEAR": ["1981-1990", "1991-2000"]})
    assert len(records) == 52
    assert len(bodies(fake_server)) == 2  # 52 cells, limit 30 -> split on a 2-value dimension
    assert all(len(query_item["selection"]["values"]) <= 13 for body in bodies(fake_server) for query_item in body["query"])


def test_metadata_is_fetched_once(pxweb_client: PxWebClient, fake_server: FakePxWeb) -> None:
    pxweb_client.get_records(TABLE, {STATION: "10", "PERIOD, YEAR": "top:1"})
    pxweb_client.get_records(TABLE, {STATION: "11", "PERIOD, YEAR": "top:1"})
    pxweb_client.metadata(TABLE)
    assert sum(request.method == "GET" and request.url.path.endswith(TABLE) for request in fake_server.requests) == 1


def test_api_error(pxweb_client: PxWebClient) -> None:
    with pytest.raises(APIError) as error_info:
        pxweb_client.metadata("NOPE.px")
    assert error_info.value.status_code == 400


@pytest.mark.parametrize(
    ("variable", "values"),
    [
        ("meteoroloska postaja", "10"),  # Variable code without accents
        (STATION, ["ljubljana, bezigrad", "ljubljana, bez*"]),  # Value label and glob without accents
    ],
)
def test_selection_matches_without_accents(
    pxweb_client: PxWebClient, fake_server: FakePxWeb, variable: str, values: str | list[str]
) -> None:
    pxweb_client.get_records(TABLE, {variable: values, "PERIOD, YEAR": "1981-1990", "MEASURE": "0"})
    selections_by_variable = {query_item["code"]: query_item["selection"]["values"] for query_item in bodies(fake_server)[0]["query"]}
    assert selections_by_variable["METEOROLOŠKA POSTAJA"] == ["10"]


def test_limits_are_typed(pxweb_client: PxWebClient) -> None:
    assert pxweb_client.limits == ServerLimits(cell_limit=50_000_000, max_calls=500, time_window=10.0)


def test_constructing_a_client_makes_no_request(fake_server: FakePxWeb) -> None:
    with PxWebClient("https://example.test/api/v1", "Data", "en", transport=httpx.MockTransport(fake_server)):
        pass
    assert fake_server.requests == []


def test_user_agent_defaults_to_pxweb_and_can_be_overridden(fake_server: FakePxWeb) -> None:
    transport = httpx.MockTransport(fake_server)
    with PxWebClient("https://example.test/api/v1", "Data", "en", transport=transport) as default_client:
        default_client.tables()
    with PxWebClient("https://example.test/api/v1", "Data", "en", transport=transport, user_agent="my-app/1.0") as default_client:
        default_client.tables()
    user_agents = [request.headers["User-Agent"] for request in fake_server.requests if request.url.query != b"config"]
    assert user_agents[0].startswith("pxweb-python/") and user_agents[1:] == ["my-app/1.0"]
