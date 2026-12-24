import asyncio
import ipaddress
import socket

import httpx
import trafilatura

from app.ingestion.errors import IngestionError

MAX_REDIRECTS = 5
MAX_BYTES = 10 * 1024 * 1024
MAX_SECONDS = 60


async def _public_ip(url: httpx.URL) -> str:
    """Resolve the URL's host, refusing private, loopback and other non-public addresses."""
    if url.scheme not in ("http", "https") or not url.host:
        raise IngestionError("Only http and https web addresses can be added.")
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(
            url.host, None, type=socket.SOCK_STREAM
        )
    except (socket.gaierror, UnicodeError) as exc:
        raise IngestionError("That web address could not be found.") from exc
    addresses = [info[4][0] for info in infos]
    for address in addresses:
        ip = ipaddress.ip_address(address)
        ip = getattr(ip, "ipv4_mapped", None) or ip
        if not ip.is_global or ip.is_multicast:
            raise IngestionError("That address is on a private network, so it can't be added.")
    return addresses[0]


async def _fetch_public(address: str) -> str:
    """GET a public web page, checking every redirect and connecting only to the checked IP."""
    try:
        url = httpx.URL(address)
        async with (
            asyncio.timeout(MAX_SECONDS),
            httpx.AsyncClient(timeout=20, trust_env=False) as client,
        ):
            for _ in range(MAX_REDIRECTS + 1):
                ip = await _public_ip(url)
                request = client.build_request(
                    "GET",
                    url.copy_with(host=ip),
                    headers={
                        "Host": url.netloc.decode(),
                        "User-Agent": "Mozilla/5.0 (compatible; Scholar study app)",
                        # A small compressed reply can unpack to gigabytes before a size check.
                        "Accept-Encoding": "identity",
                    },
                    extensions={"sni_hostname": url.host},
                )
                response = await client.send(request, stream=True)
                try:
                    if response.is_redirect:
                        url = url.join(response.headers["location"])
                        continue
                    if response.status_code != 200:
                        raise IngestionError(
                            f"The website refused the request (error {response.status_code}). "
                            "Try saving the page as a PDF and uploading that."
                        )
                    if response.headers.get("content-encoding", "identity").lower() != "identity":
                        raise IngestionError(
                            "That website only sends compressed pages, which can't be added. "
                            "Try saving the page as a PDF and uploading that."
                        )
                    body = b""
                    async for part in response.aiter_raw():
                        body += part
                        if len(body) > MAX_BYTES:
                            raise IngestionError("That page is too large to add.")
                    return body.decode(response.encoding or "utf-8", errors="replace")
                finally:
                    await response.aclose()
    except (httpx.HTTPError, httpx.InvalidURL, TimeoutError) as exc:
        raise IngestionError("That web page could not be loaded.") from exc
    raise IngestionError("That web address redirects too many times.")


async def extract_url(url: str) -> dict:
    """Fetch a public web page and return its title, main text and estimated page count."""
    html = await _fetch_public(url)
    text = await asyncio.to_thread(trafilatura.extract, html, include_tables=True)
    if not text:
        raise IngestionError("No readable text was found on that page.")
    meta = await asyncio.to_thread(trafilatura.extract_metadata, html)
    word_count = len(text.split())
    return {
        "title": meta.title if meta and meta.title else url,
        "text": text,
        "word_count": word_count,
        "page_count": max(1, word_count // 300),
    }
