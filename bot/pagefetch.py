"""Polite, safe fetching of public web pages (faculty profiles).

Users supply the links, so this module is written like an SSRF-hardened fetcher:

* only http and https, no credentials in the URL, host names only (no IP literals);
* the host is resolved once, every address must be public (no private, loopback, link-local,
  reserved or multicast ranges), and the connection is pinned to the checked address, so DNS
  rebinding cannot swap in an internal one;
* redirects are followed by hand (at most 3) and each hop is checked again;
* robots.txt is honoured; a server error on robots.txt means "do not fetch";
* small timeouts, a hard size limit, HTML content types only, no cookies, no authentication;
* one request at a time, with a gap between requests to the same host.

It never attempts to get around logins, CAPTCHAs, rate limits or robots rules. If a page refuses
us, the answer is an error message and the user types the details in.
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

USER_AGENT = "DaneshvarBot/0.3 (+https://github.com/eulercodes/DaneshvarBot; faculty page lookup)"
MAX_BYTES = 1_500_000
MAX_REDIRECTS = 3
ALLOWED_PORTS = {None, 80, 443, 8080, 8443}
HOST_GAP_SECONDS = 1.0
ROBOTS_TTL = 3600
HTML_TYPES = ("text/html", "application/xhtml+xml")

Resolver = Callable[[str, int], Awaitable[list[str]]]


class FetchError(Exception):
    """The page could not be fetched; the message is safe to show to the user."""


@dataclass
class FetchedPage:
    url: str
    html: str


def check_url(url: str) -> tuple[str, str, int]:
    """Validate the shape of a URL. Returns (scheme, hostname, port) or raises FetchError."""
    parts = urlsplit((url or "").strip())
    if parts.scheme not in {"http", "https"}:
        raise FetchError("Only http and https links can be opened.")
    if parts.username or parts.password:
        raise FetchError("Links with a username or password are not allowed.")
    host = (parts.hostname or "").lower().rstrip(".")
    try:
        port = parts.port
    except ValueError as exc:
        raise FetchError("That link has an invalid port.") from exc
    if not host or "." not in host or " " in host:
        raise FetchError("That does not look like a public web address.")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise FetchError("Links to IP addresses are not allowed. Use the site's name.")
    if port not in ALLOWED_PORTS:
        raise FetchError("That port is not allowed.")
    return parts.scheme, host, port or (443 if parts.scheme == "https" else 80)


def is_public_ip(value: str) -> bool:
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


async def system_resolver(host: str, port: int) -> list[str]:
    loop = asyncio.get_running_loop()
    infos = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    seen: list[str] = []
    for info in infos:
        addr = info[4][0]
        if addr not in seen:
            seen.append(addr)
    return seen


class PageFetcher:
    def __init__(
        self,
        resolver: Resolver = system_resolver,
        transport: httpx.AsyncBaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._resolver = resolver
        self._client = httpx.AsyncClient(
            transport=transport,
            timeout=httpx.Timeout(10.0),
            follow_redirects=False,
            headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
            # no cookie persistence: every request is independent
            cookies=None,
        )
        self._clock = clock
        self._lock = asyncio.Lock()
        self._last_by_host: dict[str, float] = {}
        self._robots: dict[str, tuple[float, RobotFileParser | None, bool]] = {}

    async def close(self) -> None:
        await self._client.aclose()

    async def _public_address(self, host: str, port: int) -> str:
        try:
            addrs = await self._resolver(host, port)
        except OSError as exc:
            raise FetchError("I could not find that website.") from exc
        if not addrs:
            raise FetchError("I could not find that website.")
        if not all(is_public_ip(a) for a in addrs):
            raise FetchError("That address is not a public website, so I will not open it.")
        return addrs[0]

    async def _request(self, url: str, max_bytes: int) -> httpx.Response:
        """One GET to a checked, pinned address. The caller handles redirects."""
        scheme, host, port = check_url(url)
        ip = await self._public_address(host, port)
        gap = HOST_GAP_SECONDS - (self._clock() - self._last_by_host.get(host, -1e9))
        if gap > 0:
            await asyncio.sleep(gap)
        literal = f"[{ip}]" if ":" in ip else ip
        parts = urlsplit(url)
        target = f"{scheme}://{literal}:{port}{parts.path or '/'}" + (
            f"?{parts.query}" if parts.query else ""
        )
        headers = {"Host": host if port in (80, 443) else f"{host}:{port}"}
        extensions = {"sni_hostname": host} if scheme == "https" else {}
        try:
            async with self._client.stream("GET", target, headers=headers, extensions=extensions) as resp:
                self._last_by_host[host] = self._clock()
                body = bytearray()
                if resp.status_code < 300 or resp.status_code >= 400:
                    async for chunk in resp.aiter_bytes():
                        body.extend(chunk)
                        if len(body) > max_bytes:
                            raise FetchError("That page is too large to read.")
                return httpx.Response(
                    resp.status_code, headers=resp.headers, content=bytes(body), request=resp.request
                )
        except httpx.TimeoutException as exc:
            raise FetchError("The website took too long to answer.") from exc
        except httpx.HTTPError as exc:
            raise FetchError("I could not connect to that website.") from exc

    async def _allowed_by_robots(self, url: str) -> bool:
        scheme, host, port = check_url(url)
        origin = f"{scheme}://{host}" + ("" if port in (80, 443) else f":{port}")
        cached = self._robots.get(origin)
        now = self._clock()
        if cached is None or now - cached[0] > ROBOTS_TTL:
            parser: RobotFileParser | None = None
            deny_all = False
            try:
                resp = await self._request(f"{origin}/robots.txt", 200_000)
                if resp.status_code == 200:
                    parser = RobotFileParser()
                    parser.parse(resp.text.splitlines())
                elif 500 <= resp.status_code < 600 or resp.status_code in (401, 403):
                    deny_all = True  # cannot tell what is allowed, so do not fetch
            except FetchError:
                deny_all = True
            self._robots[origin] = cached = (now, parser, deny_all)
            if len(self._robots) > 100:
                self._robots.pop(next(iter(self._robots)))
        _, parser, deny_all = cached
        if deny_all:
            return False
        return parser is None or parser.can_fetch(USER_AGENT, url)

    async def fetch(self, url: str) -> FetchedPage:
        """Fetch one public HTML page, honouring robots.txt. Raises FetchError with a friendly message."""
        async with self._lock:
            current = url.strip()
            for _ in range(MAX_REDIRECTS + 1):
                _, host, port = check_url(current)
                await self._public_address(host, port)  # fail early, and with the real reason
                if not await self._allowed_by_robots(current):
                    raise FetchError(
                        "That website asks automated tools not to read this page, so I will not."
                    )
                resp = await self._request(current, MAX_BYTES)
                if resp.status_code in (301, 302, 303, 307, 308):
                    location = resp.headers.get("location")
                    if not location:
                        raise FetchError("The website sent a broken redirect.")
                    current = urljoin(current, location)
                    continue
                if resp.status_code in (401, 403):
                    raise FetchError(
                        "That page needs a login or blocks automated access, so I cannot read it."
                    )
                if resp.status_code == 404:
                    raise FetchError("That page was not found.")
                if resp.status_code == 429:
                    raise FetchError("That website is asking for fewer requests. Try again later.")
                if resp.status_code != 200:
                    raise FetchError(f"The website returned an error ({resp.status_code}).")
                ctype = resp.headers.get("content-type", "").split(";")[0].strip().lower()
                if ctype not in HTML_TYPES:
                    raise FetchError("That link is not a web page I can read.")
                return FetchedPage(current, resp.text)
            raise FetchError("The link redirects too many times.")
