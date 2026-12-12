"""The page fetcher must be safe against hostile links and polite to real sites."""

import httpx
import pytest

from bot import pagefetch
from bot.pagefetch import FetchError, PageFetcher, check_url, is_public_ip

PAGE = "<html><body><h1>Ada Lovelace</h1></body></html>"


@pytest.fixture(autouse=True)
def no_gap(monkeypatch):
    monkeypatch.setattr(pagefetch, "HOST_GAP_SECONDS", 0)


def resolver_for(mapping):
    async def resolve(host, port):
        if host not in mapping:
            raise OSError("nxdomain")
        return mapping[host]

    return resolve


def site(handler, mapping=None):
    mapping = mapping or {"www.unix.edu": ["93.184.216.34"]}
    return PageFetcher(resolver=resolver_for(mapping), transport=httpx.MockTransport(handler))


def ok_site(log=None, robots=None, body=PAGE, ctype="text/html; charset=utf-8"):
    def handler(request):
        if log is not None:
            log.append(request)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=robots) if robots is not None else httpx.Response(404)
        return httpx.Response(200, text=body, headers={"content-type": ctype})

    return handler


@pytest.mark.parametrize(
    "url",
    [
        "ftp://x.org/a",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "https://user:pw@x.org/",
        "https://localhost/",
        "http://127.0.0.1/",
        "http://169.254.169.254/latest/meta-data",
        "http://[::1]/",
        "https://x.org:22/",
        "https://singlelabel/",
        "",
        "https://x.org:99999/",
    ],
)
def test_bad_urls_are_rejected(url):
    with pytest.raises(FetchError):
        check_url(url)


def test_good_url_shapes():
    assert check_url("https://www.unix.edu/people/ada") == ("https", "www.unix.edu", 443)
    assert check_url("http://unix.edu:8080/x") == ("http", "unix.edu", 8080)


@pytest.mark.parametrize(
    "ip,public",
    [
        ("93.184.216.34", True),
        ("8.8.8.8", True),
        ("10.0.0.5", False),
        ("192.168.1.1", False),
        ("172.16.0.1", False),
        ("127.0.0.1", False),
        ("169.254.169.254", False),
        ("100.64.0.1", False),
        ("0.0.0.0", False),
        ("224.0.0.1", False),
        ("::1", False),
        ("fe80::1", False),
        ("fc00::1", False),
        ("::ffff:127.0.0.1", False),
        ("::ffff:8.8.8.8", True),
        ("2606:4700:4700::1111", True),
        ("not-an-ip", False),
    ],
)
def test_public_ip_rules(ip, public):
    assert is_public_ip(ip) is public


async def test_fetches_and_pins_the_checked_address():
    log = []
    f = site(ok_site(log))
    page = await f.fetch("https://www.unix.edu/people/ada?x=1")
    assert "Ada Lovelace" in page.html and page.url.endswith("x=1")
    req = [r for r in log if r.url.path != "/robots.txt"][0]
    assert req.url.host == "93.184.216.34"  # connected to the address that was checked
    assert req.headers["host"] == "www.unix.edu"
    assert req.extensions["sni_hostname"] == "www.unix.edu"
    assert "DaneshvarBot" in req.headers["user-agent"] and "cookie" not in req.headers
    await f.close()


async def test_ipv6_literal_is_bracketed():
    log = []
    f = site(ok_site(log), {"www.unix.edu": ["2606:4700:4700::1111"]})
    await f.fetch("https://www.unix.edu/")
    assert log[-1].url.host == "2606:4700:4700::1111"
    await f.close()


@pytest.mark.parametrize(
    "addrs", [["10.0.0.1"], ["127.0.0.1"], ["93.184.216.34", "10.0.0.1"], ["169.254.169.254"]]
)
async def test_private_resolution_is_refused(addrs):
    log = []
    f = site(ok_site(log), {"www.unix.edu": addrs})
    with pytest.raises(FetchError, match="not a public website"):
        await f.fetch("https://www.unix.edu/")
    assert log == []  # nothing was sent anywhere
    await f.close()


async def test_unknown_host():
    f = site(ok_site(), {})
    with pytest.raises(FetchError, match="could not find"):
        await f.fetch("https://nowhere.example.org/")
    await f.close()


async def test_redirect_to_private_host_is_blocked():
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(302, headers={"location": "http://evil.example.org/"})

    f = site(handler, {"www.unix.edu": ["93.184.216.34"], "evil.example.org": ["10.1.2.3"]})
    with pytest.raises(FetchError, match="not a public website"):
        await f.fetch("https://www.unix.edu/")
    await f.close()


async def test_redirect_to_internal_ip_literal_or_scheme_is_blocked():
    for target in ("http://169.254.169.254/", "file:///etc/passwd", "ftp://x.org/"):

        def handler(request, target=target):
            if request.url.path == "/robots.txt":
                return httpx.Response(404)
            return httpx.Response(301, headers={"location": target})

        f = site(handler)
        with pytest.raises(FetchError):
            await f.fetch("https://www.unix.edu/")
        await f.close()


async def test_follows_a_safe_redirect_and_limits_chains():
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path == "/old":
            return httpx.Response(301, headers={"location": "/new"})
        return httpx.Response(200, text=PAGE, headers={"content-type": "text/html"})

    f = site(handler)
    assert (await f.fetch("https://www.unix.edu/old")).url == "https://www.unix.edu/new"
    await f.close()

    def loop(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(302, headers={"location": "/again"})

    g = site(loop)
    with pytest.raises(FetchError, match="too many times"):
        await g.fetch("https://www.unix.edu/start")
    await g.close()


async def test_robots_disallow_is_honoured():
    log = []
    f = site(ok_site(log, robots="User-agent: *\nDisallow: /private/\n"))
    await f.fetch("https://www.unix.edu/people/ada")
    with pytest.raises(FetchError, match="asks automated tools"):
        await f.fetch("https://www.unix.edu/private/x")
    assert not any(r.url.path == "/private/x" for r in log)
    await f.close()


@pytest.mark.parametrize(
    "status,allowed", [(404, True), (500, False), (503, False), (403, False), (401, False)]
)
async def test_robots_status_handling(status, allowed):
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(status)
        return httpx.Response(200, text=PAGE, headers={"content-type": "text/html"})

    f = site(handler)
    if allowed:
        assert (await f.fetch("https://www.unix.edu/p")).html
    else:
        with pytest.raises(FetchError, match="asks automated tools"):
            await f.fetch("https://www.unix.edu/p")
    await f.close()


async def test_robots_blanket_ban_for_everyone():
    f = site(ok_site(robots="User-agent: *\nDisallow: /\n"))
    with pytest.raises(FetchError, match="asks automated tools"):
        await f.fetch("https://www.unix.edu/people/ada")
    await f.close()


async def test_robots_are_cached_per_host():
    log = []
    f = site(ok_site(log, robots="User-agent: *\nAllow: /\n"))
    await f.fetch("https://www.unix.edu/a")
    await f.fetch("https://www.unix.edu/b")
    assert sum(1 for r in log if r.url.path == "/robots.txt") == 1
    await f.close()


@pytest.mark.parametrize(
    "status,text",
    [
        (404, "not found"),
        (403, "login or blocks"),
        (401, "login or blocks"),
        (429, "fewer requests"),
        (500, r"error \(500\)"),
    ],
)
async def test_http_errors_become_friendly_messages(status, text):
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(status)

    f = site(handler)
    with pytest.raises(FetchError, match=text):
        await f.fetch("https://www.unix.edu/p")
    await f.close()


async def test_size_content_type_and_timeouts():
    big = site(ok_site(body="x" * (pagefetch.MAX_BYTES + 10)))
    with pytest.raises(FetchError, match="too large"):
        await big.fetch("https://www.unix.edu/p")
    pdf = site(ok_site(ctype="application/pdf"))
    with pytest.raises(FetchError, match="not a web page"):
        await pdf.fetch("https://www.unix.edu/p")

    def slow(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        raise httpx.ReadTimeout("slow")

    s = site(slow)
    with pytest.raises(FetchError, match="too long"):
        await s.fetch("https://www.unix.edu/p")
    for f in (big, pdf, s):
        await f.close()
