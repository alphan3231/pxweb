import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest

from pxweb import PxWebClient
from pxweb.testing import FakePxWeb

FIXTURES = Path(__file__).parent / "fixtures"
TABLE = "0156101S.px"


def load(name: str) -> Any:
    """Returns the parsed JSON of the fixture file ``name``."""
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def make_fake_server(**overrides: Any) -> FakePxWeb:
    """Returns a fake server answering with responses recorded from SiStat (stations 10,11 x first 2 periods x 13 measures)."""
    return FakePxWeb(
        "Data",
        tables=load("tables.json"),
        metadata={TABLE: load("meta_0156101S.json")},
        data={TABLE: load("data_0156101S.json")},
        **overrides,
    )


@pytest.fixture
def fake_server() -> FakePxWeb:
    """A fake PxWeb server with the recorded SiStat responses."""
    return make_fake_server()


@pytest.fixture
def pxweb_client(fake_server: FakePxWeb) -> Iterator[PxWebClient]:
    """A client talking to ``fake_server``."""
    with PxWebClient("https://example.test/api/v1", "Data", "en", transport=httpx.MockTransport(fake_server)) as client:
        yield client
