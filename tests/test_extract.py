from citewise.config import Entity
from citewise.extract import analyze, citation_domain, find_offsets, registrable_domain, sentiment_of
from citewise.providers.base import Citation

ACME = Entity("Acme Labs", ["Acme"], ["acmelabs.com"])
GLOBEX = Entity("Globex", [], ["globex.io"])
INITECH = Entity("Initech", [], ["initech.co.uk"])


def test_registrable_domain():
    assert registrable_domain("blog.acmelabs.com") == "acmelabs.com"
    assert registrable_domain("www.shop.initech.co.uk") == "initech.co.uk"
    assert registrable_domain("localhost") == "localhost"


def test_word_boundaries_and_variants():
    assert find_offsets("We love Acme-Labs and ACME labs.", ACME)
    assert not find_offsets("Acmesoft is different", ACME)
    assert find_offsets("visit acmelabs.com today", ACME)
    assert not find_offsets("email me at x@acme.dev", Entity("acme"))


def test_analyze_positions_lists_and_citations():
    text = (
        "Top picks:\n"
        "1. **Globex** is the leading option.\n"
        "2. **Acme Labs** is reliable and affordable.\n"
        "3. Initech can be expensive.\n"
    )
    cites = [Citation("https://www.acmelabs.com/pricing"), Citation("https://g2.com/x"),
             Citation("https://docs.globex.io/a")]
    a = analyze(text, cites, ACME, [GLOBEX, INITECH])
    assert a.list_length == 3
    assert a.mentions["Globex"].position == 1
    assert a.mentions["Acme Labs"].position == 2
    assert a.mentions["Acme Labs"].list_rank == 2
    assert a.mentions["Acme Labs"].is_brand
    assert a.mentions["Acme Labs"].sentiment > 0
    assert a.mentions["Initech"].sentiment < 0
    owners = {c.domain: c.entity for c in a.citations}
    assert owners == {"acmelabs.com": "Acme Labs", "g2.com": None, "globex.io": "Globex"}
    assert a.cited("Acme Labs") and not a.cited("Initech")


def test_not_mentioned():
    a = analyze("Nothing relevant here.", [], ACME, [GLOBEX])
    assert a.mentions == {}


def test_negation_flips_sentiment():
    assert sentiment_of(["It is not reliable"]) < 0
    assert sentiment_of(["It is reliable"]) > 0
    assert sentiment_of(["It exists"]) == 0


def test_gemini_redirect_uses_title():
    c = Citation("https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc", title="acmelabs.com")
    assert citation_domain(c) == "acmelabs.com"
