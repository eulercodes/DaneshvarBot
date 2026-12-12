"""Best-effort extraction of professor details from a faculty page.

Pages differ wildly, so this reads the signals most sites share and never guesses beyond them:
structured data (JSON-LD), headings, ``mailto:`` links, ``<meta>`` tags and a few well-known link
targets. Everything it returns is a suggestion that a human reviews before it is saved.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
OBFUSCATED_RE = re.compile(
    r"([A-Za-z0-9._%+-]+)\s*(?:\[at\]|\(at\)|\{at\}|\sat\s)\s*"
    r"([A-Za-z0-9-]+(?:\s*(?:\[dot\]|\(dot\)|\{dot\}|\.)\s*[A-Za-z0-9-]+)+)",
    re.I,
)
TITLE_RE = re.compile(
    r"\b((?:Full|Associate|Assistant|Adjunct|Emeritus|Distinguished|Visiting)\s+)?(Professor|Lecturer|Reader)\b",
    re.I,
)
RESEARCH_HEADING_RE = re.compile(
    r"research\s*(interests?|areas?|topics?|focus)|interests|expertise|specializ", re.I
)
LAB_TEXT_RE = re.compile(r"\b(lab|laboratory|research group|group|centre|center)\b", re.I)
JUNK_LOCALS = {"info", "contact", "webmaster", "admin", "office", "secretary", "noreply", "no-reply", "help"}
HONORIFIC_RE = re.compile(r"^(prof\.?|professor|dr\.?|mr\.?|ms\.?|mrs\.?)\s+", re.I)
SEPARATOR_RE = re.compile(r"\s+[|\u2013\u2014-]\s+|\s*\|\s*")
MAX_TEXT = 200_000


@dataclass
class ProfileGuess:
    source_url: str = ""
    name: str = ""
    title: str = ""
    emails: list[str] = field(default_factory=list)
    research_area: str = ""
    keywords: list[str] = field(default_factory=list)
    scholar_url: str = ""
    orcid_url: str = ""
    lab_url: str = ""

    @property
    def empty(self) -> bool:
        return not (self.name or self.emails or self.research_area or self.scholar_url or self.lab_url)

    @property
    def email(self) -> str:
        return self.emails[0] if self.emails else ""


class _Collector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.headings: list[tuple[str, str]] = []  # (tag, text)
        self.metas: dict[str, str] = {}
        self.anchors: list[tuple[str, str]] = []  # (href, text)
        self.jsonld: list[str] = []
        self.sections: list[tuple[str, list[tuple[str, str]]]] = []
        self.text: list[str] = []
        self._stack: list[str] = []
        self._buf: list[str] = []
        self._href = ""
        self._ld = False
        self._skip = 0
        self._size = 0

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag in {"script", "style", "noscript"}:
            if tag == "script" and "ld+json" in a.get("type", "").lower():
                self._ld = True
                self._buf = []
            else:
                self._skip += 1
            return
        if tag == "meta":
            key = (a.get("name") or a.get("property") or "").lower()
            if key and a.get("content"):
                self.metas.setdefault(key, a["content"].strip())
        elif tag == "a":
            self._href = a.get("href", "")
            self._buf = []
        if tag in {"title", "h1", "h2", "h3", "h4", "li", "p"}:
            self._stack.append(tag)
            if tag not in {"a"}:
                self._buf = []

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript"}:
            if tag == "script" and self._ld:
                self.jsonld.append("".join(self._buf))
                self._ld = False
                self._buf = []
            elif self._skip:
                self._skip -= 1
            return
        text = " ".join("".join(self._buf).split())
        if tag == "a":
            if self._href:
                self.anchors.append((self._href, text[:120]))
            self._href = ""
        elif tag in {"title", "h1", "h2", "h3", "h4"} and self._stack and self._stack[-1] == tag:
            self._stack.pop()
            if tag == "title":
                self.title = text[:200]
            else:
                self.headings.append((tag, text[:200]))
                if tag in {"h2", "h3", "h4"}:
                    self.sections.append((text, []))
            self._buf = []
        elif tag in {"li", "p"} and self._stack and self._stack[-1] == tag:
            self._stack.pop()
            if text and self.sections and len(self.sections[-1][1]) < 12:
                self.sections[-1][1].append((tag, text[:300]))
            self._buf = []

    def handle_data(self, data):
        if self._ld:
            self._buf.append(data)
            return
        if self._skip:
            return
        self._size += len(data)
        if self._size <= MAX_TEXT:
            self.text.append(data)
            self._buf.append(data)


def _clean_name(raw: str) -> str:
    raw = " ".join((raw or "").split())
    raw = SEPARATOR_RE.split(raw)[0].strip(" ,-")
    raw = HONORIFIC_RE.sub("", raw)
    raw = re.sub(r",\s*(ph\.?d\.?|dr\.?|msc|m\.sc\.?)\b.*$", "", raw, flags=re.I)
    return raw


def _looks_like_person(name: str) -> bool:
    tokens = name.split()
    if not 2 <= len(tokens) <= 5 or len(name) > 60:
        return False
    if re.search(r"[0-9@/\\:]", name):
        return False
    return not re.search(
        r"\b(faculty|department|university|school|college|people|staff|home|profile)\b", name, re.I
    )


def _deobfuscate(text: str) -> list[str]:
    found = []
    for local, domain in OBFUSCATED_RE.findall(text):
        domain = re.sub(r"\s*(?:\[dot\]|\(dot\)|\{dot\})\s*", ".", domain, flags=re.I)
        domain = re.sub(r"\s+", "", domain)
        found.append(f"{local}@{domain}")
    return found


def _rank_emails(emails: list[str], page_host: str, name: str) -> list[str]:
    parts = {t.lower() for t in re.split(r"\W+", name) if len(t) > 2}
    host_tail = ".".join(page_host.split(".")[-2:]) if page_host else ""

    def score(e: str) -> tuple[int, int, int]:
        local, _, domain = e.partition("@")
        junk = local.split("+")[0].lower() in JUNK_LOCALS
        name_hit = any(p in local.lower() for p in parts)
        same_site = bool(host_tail) and domain.lower().endswith(host_tail)
        return (not junk, name_hit, same_site)

    seen: list[str] = []
    for e in sorted(dict.fromkeys(x.lower() for x in emails), key=score, reverse=True):
        if e not in seen:
            seen.append(e)
    return seen[:4]


def _keywords_from(texts: list[str]) -> list[str]:
    items: list[str] = []
    for t in texts:
        parts = (
            [p.strip(" .;:-") for p in re.split(r"[;,\u2022|]", t)] if len(texts) == 1 else [t.strip(" .;:-")]
        )
        items.extend(p for p in parts if 2 < len(p) <= 60)
    return list(dict.fromkeys(items))[:8]


def _jsonld_person(blobs: list[str]) -> dict:
    def walk(node):
        if isinstance(node, list):
            for x in node:
                yield from walk(x)
        elif isinstance(node, dict):
            yield node
            for v in node.values():
                if isinstance(v, (dict, list)):
                    yield from walk(v)

    for blob in blobs:
        try:
            data = json.loads(blob)
        except ValueError:
            continue
        for node in walk(data):
            kind = node.get("@type")
            kinds = kind if isinstance(kind, list) else [kind]
            if "Person" in kinds:
                return node
    return {}


SCHOLAR_HOST_RE = re.compile(r"^scholar\.google\.(?:com|[a-z]{2,3}|co\.[a-z]{2}|com\.[a-z]{2})$")
ORCID_PATH_RE = re.compile(r"^/\d{4}-\d{4}-\d{4}-\d{3}[\dX]/?$")


def is_scholar_url(url: str) -> bool:
    """A Google Scholar profile link: the host itself must be scholar.google.<tld>, not just mention it."""
    parts = urlsplit(url or "")
    host = (parts.hostname or "").lower()
    return (
        parts.scheme in {"http", "https"}
        and bool(SCHOLAR_HOST_RE.match(host))
        and parts.path.startswith("/citations")
    )


def is_orcid_url(url: str) -> bool:
    """An ORCID iD link: host orcid.org (or www.) and a path that is a valid iD shape."""
    parts = urlsplit(url or "")
    host = (parts.hostname or "").lower()
    return (
        parts.scheme in {"http", "https"}
        and host in {"orcid.org", "www.orcid.org"}
        and bool(ORCID_PATH_RE.match(parts.path))
    )


def _http(url: str, base: str) -> str:
    full = urljoin(base, url.strip())
    return full if full.startswith(("http://", "https://")) and len(full) <= 500 else ""


def parse_profile(html: str, source_url: str) -> ProfileGuess:
    c = _Collector()
    try:
        c.feed(html[:2_000_000])
        c.close()
    except Exception:  # noqa: BLE001 - malformed HTML must never crash the bot
        pass
    host = urlsplit(source_url).hostname or ""
    guess = ProfileGuess(source_url=source_url)
    person = _jsonld_person(c.jsonld)

    # name
    candidates = [person.get("name") or ""]
    candidates += [t for tag, t in c.headings if tag == "h1"]
    candidates += [c.metas.get("og:title", ""), c.title]
    for cand in candidates:
        name = _clean_name(cand)
        if _looks_like_person(name):
            guess.name = name
            break

    # title
    lead = " ".join(c.text)[:1500]  # the first screenful of visible text
    blob = " ".join(
        [str(person.get("jobTitle") or ""), c.metas.get("description", "")]
        + [t for _, t in c.headings[:4]]
        + [lead]
    )
    m = TITLE_RE.search(blob)
    if m:
        guess.title = " ".join(w.capitalize() for w in m.group(0).split())

    # emails
    emails = []
    if isinstance(person.get("email"), str):
        emails.append(person["email"].replace("mailto:", ""))
    for href, _ in c.anchors:
        if href.lower().startswith("mailto:"):
            emails.append(href[7:].split("?")[0].strip())
    page_text = " ".join(c.text)
    emails += EMAIL_RE.findall(page_text) + _deobfuscate(page_text)
    emails = [e for e in emails if EMAIL_RE.fullmatch(e)]
    guess.emails = _rank_emails(emails, host, guess.name)

    # research
    kws: list[str] = []
    known = person.get("knowsAbout")
    if isinstance(known, str):
        kws = _keywords_from([known])
    elif isinstance(known, list):
        kws = _keywords_from([str(x) for x in known])
    if not kws:
        for heading, items in c.sections:
            if RESEARCH_HEADING_RE.search(heading) and items:
                bullets = [t for tag, t in items if tag == "li"]
                paragraphs = [t for tag, t in items if tag == "p"][:1]  # a lone paragraph, split on commas
                kws = _keywords_from(bullets or paragraphs)
                if kws:
                    break
    if not kws and c.metas.get("keywords"):
        kws = _keywords_from([c.metas["keywords"]])
    guess.keywords = kws
    guess.research_area = ", ".join(kws[:2])

    # links: classify by the parsed host and path, never by a substring of the whole URL
    for href, text in c.anchors:
        url = _http(href, source_url)
        if not url:
            continue
        if is_scholar_url(url) and not guess.scholar_url:
            guess.scholar_url = url
        elif is_orcid_url(url) and not guess.orcid_url:
            guess.orcid_url = url
        elif LAB_TEXT_RE.search(text) and not guess.lab_url and url.rstrip("/") != source_url.rstrip("/"):
            guess.lab_url = url
    for url in person.get("sameAs") or []:
        url = _http(str(url), source_url)
        if is_scholar_url(url) and not guess.scholar_url:
            guess.scholar_url = url
        if is_orcid_url(url) and not guess.orcid_url:
            guess.orcid_url = url
    return guess


def check_claims(html: str, name: str, email: str | None) -> dict[str, bool]:
    """Does the page mention this person and this email? Used to help moderators verify."""
    c = _Collector()
    try:
        c.feed(html[:2_000_000])
        c.close()
    except Exception:  # noqa: BLE001
        pass
    text = " ".join(c.text).lower()
    hrefs = " ".join(h for h, _ in c.anchors).lower()
    last = [t for t in re.split(r"\W+", name.lower()) if len(t) > 2]
    result = {"name": bool(last) and all(t in text for t in last[-2:])}
    if email:
        e = email.lower()
        result["email"] = e in text or e in hrefs or e in [x.lower() for x in _deobfuscate(" ".join(c.text))]
    return result
