from urllib.parse import urlsplit

from bot.pageparse import check_claims, is_orcid_url, is_scholar_url, parse_profile

BASE = "https://www.unix.edu/people/ada"

JSONLD = """<html><head><title>Dr. Ada Lovelace | Faculty | Uni X</title>
<meta name="description" content="Associate Professor of Computer Engineering">
<script type="application/ld+json">{"@context":"https://schema.org","@type":"Person","name":"Ada Lovelace",
"email":"mailto:ada@unix.edu","knowsAbout":["VLSI","Embedded Systems"],
"sameAs":["https://scholar.google.com/citations?user=abc","https://orcid.org/0000-0001-2345-6789"]}</script></head>
<body><h1>Ada Lovelace</h1><a href="/lab">Lovelace Lab</a><a href="mailto:office@unix.edu">Office</a></body></html>"""

PLAIN = """<html><head><title>People - Uni X</title></head><body>
<h1>Prof. Grace Hopper, PhD</h1><p>Professor of Computer Engineering</p>
<h2>Research Interests</h2><ul><li>Compilers</li><li>Programming languages</li><li>Embedded systems</li></ul>
<p>Contact: grace [at] unix [dot] edu or info@unix.edu</p>
<a href="https://scholar.google.com/citations?user=xyz">Google Scholar</a>
<a href="https://lab.unix.edu/">Hopper Research Group</a></body></html>"""


def test_structured_data_is_preferred():
    g = parse_profile(JSONLD, BASE)
    assert g.name == "Ada Lovelace" and g.title == "Associate Professor"
    assert g.emails[0] == "ada@unix.edu" and "office@unix.edu" in g.emails
    assert g.keywords == ["VLSI", "Embedded Systems"] and g.research_area == "VLSI, Embedded Systems"
    assert urlsplit(g.scholar_url).hostname == "scholar.google.com"
    assert urlsplit(g.orcid_url).hostname == "orcid.org"
    assert g.lab_url == "https://www.unix.edu/lab"


def test_plain_page_headings_and_obfuscated_email():
    g = parse_profile(PLAIN, "https://www.unix.edu/hopper")
    assert g.name == "Grace Hopper" and g.title == "Professor"
    assert g.emails[0] == "grace@unix.edu"  # name match beats the generic info@ address
    assert g.emails[-1] == "info@unix.edu"
    assert g.keywords == ["Compilers", "Programming languages", "Embedded systems"]
    assert (
        urlsplit(g.scholar_url).hostname == "scholar.google.com"
        and g.scholar_url.endswith("user=xyz")
        and g.lab_url == "https://lab.unix.edu/"
    )


def test_page_title_is_not_mistaken_for_a_person():
    g = parse_profile(
        "<html><head><title>Faculty Directory | Uni X</title></head><body><h1>Our People</h1></body></html>",
        BASE,
    )
    assert g.name == "" and g.empty


def test_hostile_and_broken_html_never_crashes_or_executes():
    nasty = (
        '<html><script>alert(1)</script><h1>Eve <b>Hacker</h1><a href="javascript:alert(1)">lab</a>'
        '<a href="//evil.example/x">Our Lab</a><li>unclosed' + "<div>" * 5000
    )
    g = parse_profile(nasty, BASE)
    assert g.scholar_url == "" and "javascript" not in g.lab_url
    assert g.lab_url in ("", "https://evil.example/x")  # a protocol-relative link resolves to https


def test_only_web_links_are_returned():
    html = '<a href="javascript:x">lab</a><a href="mailto:a@b.co">group</a><a href="ftp://x.org/a">center</a>'
    g = parse_profile(html, BASE)
    assert g.lab_url == ""


def test_empty_page():
    assert parse_profile("", BASE).empty


def test_check_claims_reads_visible_text_only():
    html = "<html><body><h1>Ada Lovelace</h1><p>ada [at] unix [dot] edu</p></body></html>"
    assert check_claims(html, "Dr. Ada Lovelace", "ada@unix.edu") == {"name": True, "email": True}
    other = "<html><body><p>Somebody Else</p></body></html>"
    assert check_claims(other, "Ada Lovelace", "ada@unix.edu") == {"name": False, "email": False}
    hidden = '<html><body><script type="application/ld+json">{"email":"ada@unix.edu"}</script></body></html>'
    assert check_claims(hidden, "Ada Lovelace", "ada@unix.edu")["email"] is False
    assert "email" not in check_claims(other, "Ada Lovelace", None)


def test_link_classification_uses_the_parsed_host():
    good_scholar = [
        "https://scholar.google.com/citations?user=a",
        "https://scholar.google.co.uk/citations?user=a",
        "http://scholar.google.de/citations?user=a",
    ]
    spoofed_scholar = [
        "https://evil.example/scholar.google.com/citations",
        "https://scholar.google.com.evil.example/citations?user=a",
        "https://notscholar.google.com/citations",
        "https://scholar.google.com@evil.example/citations",
        "https://scholar.google.com/scholar?q=x",
        "ftp://scholar.google.com/citations",
        "javascript:scholar.google.com/citations",
    ]
    assert all(is_scholar_url(u) for u in good_scholar)
    assert not any(is_scholar_url(u) for u in spoofed_scholar)
    good_orcid = ["https://orcid.org/0000-0001-2345-6789", "https://www.orcid.org/0000-0002-1825-009X"]
    spoofed_orcid = [
        "https://evil.example/orcid.org/0000-0001-2345-6789",
        "https://orcid.org.evil.example/0000-0001-2345-6789",
        "https://notorcid.org/0000-0001-2345-6789",
        "https://orcid.org/not-an-id",
        "https://orcid.org/",
    ]
    assert all(is_orcid_url(u) for u in good_orcid)
    assert not any(is_orcid_url(u) for u in spoofed_orcid)


def test_a_hostile_page_cannot_plant_fake_scholar_or_orcid_links():
    html = (
        '<a href="https://evil.example/scholar.google.com/citations?user=x">Scholar</a>'
        '<a href="https://scholar.google.com.evil.example/citations?user=x">Scholar</a>'
        '<a href="https://evil.example/orcid.org/0000-0001-2345-6789">ORCID</a>'
    )
    g = parse_profile(html, BASE)
    assert g.scholar_url == "" and g.orcid_url == ""
    ld = (
        '<script type="application/ld+json">{"@type":"Person","name":"Eve Mallory",'
        '"sameAs":["https://evil.example/orcid.org/0000-0001-2345-6789"]}</script>'
    )
    g2 = parse_profile(ld, BASE)
    assert g2.scholar_url == "" and g2.orcid_url == ""
