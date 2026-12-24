"""Checks for the app's trust boundaries: fetched URLs and requests from other sites."""
import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

from app.ingestion.errors import IngestionError
from app.ingestion.url_extractor import _public_ip
from app.main import app


@pytest.mark.parametrize("url", [
    "http://127.0.0.1:8000/", "http://localhost/", "http://10.0.0.5/", "http://192.168.1.1/",
    "http://169.254.169.254/latest/meta-data/", "http://[::1]/", "http://[::ffff:127.0.0.1]/",
    "http://0.0.0.0/", "http://2130706433/", "file:///etc/passwd",
])
def test_non_public_addresses_are_refused(url):
    with pytest.raises(IngestionError):
        asyncio.run(_public_ip(httpx.URL(url)))


def test_public_address_is_allowed():
    assert asyncio.run(_public_ip(httpx.URL("http://93.184.215.14/"))) == "93.184.215.14"


@pytest.mark.parametrize("origin,refused", [
    ("https://evil.example", True), ("null", True), ("http://localhost.evil.example", True),
    ("http://localhost:3000", False), (None, False),
])
def test_cross_site_writes_are_refused(origin, refused):
    headers = {"origin": origin} if origin else {}
    # No lifespan: an empty body fails validation (422) before touching the database.
    response = TestClient(app).post("/goals", content=b"{}", headers=headers)
    assert response.status_code == (403 if refused else 422)


def test_compressed_pages_are_refused_before_unpacking(monkeypatch):
    import gzip
    import httpx
    from app.ingestion import url_extractor

    def reply(request):
        assert request.headers["accept-encoding"] == "identity"
        return httpx.Response(
            200, headers={"content-encoding": "gzip"}, stream=httpx.ByteStream(gzip.compress(b"0" * 10**7))
        )

    async def public(_):
        return "93.184.216.34"

    client = httpx.AsyncClient
    monkeypatch.setattr(url_extractor, "_public_ip", public)
    monkeypatch.setattr(
        url_extractor.httpx, "AsyncClient", lambda **_: client(transport=httpx.MockTransport(reply))
    )
    with pytest.raises(IngestionError, match="compressed"):
        asyncio.run(url_extractor._fetch_public("https://example.com"))


@pytest.mark.parametrize("headers, status", [
    ({"host": "localhost:8000"}, 200),
    ({"host": "backend:8000", "x-forwarded-host": "localhost:3000"}, 200),
    ({"host": "evil.example"}, 403),
    ({"host": "backend:8000", "x-forwarded-host": "evil.example"}, 403),
])
def test_only_local_host_names_are_answered(headers, status):
    assert TestClient(app).get("/openapi.json", headers=headers).status_code == status
