"""Synthetic publisher-card and reversible bibliography tests for the v12 PR, 2026-12-12."""

import gzip
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from append_publisher_bibliography_v12_20261212 import (  # noqa: E402
    PRIOR_WORK,
    as_tsv,
    digest,
    rows_of,
    run,
)


@pytest.fixture
def example(tmp_path):
    root = tmp_path
    config = {"files": {}}
    new, old = "10.5555/one", "10.5555/two"
    title = "A synthetic article"
    pointer = "/7/External links/literature/3"

    def put(label, value):
        data = value if isinstance(value, bytes) else json.dumps(value).encode()
        (root / label).write_bytes(data)
        config["files"][label] = (label, digest(data))

    identity = {"doi": new, "pmid": "17", "pages": "3–9", "print_issn": "1234-567X",
                "volume": "9", "issue": "4", "title": title, "year": 2000,
                "authors": ["A. Green", "B. Blue"], "publisher_article_id": "example-004"}
    meta = {"doi": new, "issn": "1234-567X", "volume": "9", "issue": "4",
            "firstpage": "3", "lastpage": "9", "title": title}
    article = "".join(f'<meta name="citation_{k}" content="{v}">' for k, v in meta.items()).encode()
    article += (b'<meta name="citation_authors" xml:lang="en" content="A. Green and B. Blue">'
                b'<meta name="citation_authors" xml:lang="other" content="Another translation">')
    issue = (f'<li class="article_line"><input name="FileNO" value="example-004">'
             f'<p class="article_position">2000, 9(4):3-9. <a href="https://doi.org/{new}">DOI</a></p></li>').encode()
    put("article", article)
    put("issue", issue)
    identity.update(publisher_article={"sha256": digest(article)}, publisher_issue={"sha256": digest(issue)})
    put("decision", identity)
    put("med", {"id": "17", "source": "MED", "doi": None, "title": title, "journalVolume": "9",
                "issue": "4", "pageInfo": "3-9", "pubYear": "2000"})
    put("pubmed_elements", b'<PMID>17</PMID><Journal><ISSN>1234-567X</ISSN><JournalIssue>'
        b'<Volume>9</Volume><Issue>4</Issue><PubDate><Year>2000</Year></PubDate></JournalIssue>'
        b'</Journal><ArticleTitle>A synthetic article</ArticleTitle><LastName>Green</LastName><LastName>Blue</LastName>'
        b'<Pagination><StartPage>3</StartPage><EndPage>9</EndPage></Pagination>'
        b'<ArticleIdList><ArticleId IdType="pubmed">17</ArticleId></ArticleIdList>')
    put("raw_item", {"native_role": "bibliography", "bacdive_id": 27, "item_pointer": pointer,
                     "native_item": {"Pubmed-ID": "17", "DOI": None, "title": title}})
    native = {"item": pointer, "bacdive_id": 27, "pmids": ["17"], "source_role": "bibliography",
              "doi_tokens_elsewhere_on_this_item": []}
    put("native_inventory", gzip.compress(json.dumps({"rows": [native]}).encode()))
    wh = ["doi", "m1_held", "membership", *PRIOR_WORK]
    ih = ["item_pointer", "record_pointer", "pmid", "native_role", "v11_bacdive_id", "v11_effective_doi"]
    put("works", gzip.compress(as_tsv(wh, [[old, "0", "literal_only", "literal_only", "", "0", "0", "literal"]])))
    put("items", gzip.compress(as_tsv(ih, [[pointer, "/7", "17", "bibliography", "27", ""]])))
    return root, config, put


def full(example):
    root, config, _ = example
    outputs = run(root, config, root, "pilot")
    (root / "pilot").mkdir()
    for key, data in outputs.items():
        (root / "pilot" / key).write_bytes(data)
    return run(root, config, root, "full")


def test_new_work_changes_one_item_and_preserves_unknown_holdings(example):
    outputs = full(example)
    works = rows_of(gzip.decompress(outputs["doi-lookup-v12.tsv.gz"]))
    items = rows_of(gzip.decompress(outputs["item-attributions-v12.tsv.gz"]))
    assert len(works) == 2 and works[0]["m1_held"] == "NA"
    assert works[0]["v11_membership"] == "outside_v11" and works[0]["v12_membership"] == "external_only"
    assert works[0]["v12_pmid_only_bibliography_items"] == "1"
    assert items[0]["v11_effective_doi"] == "" and items[0]["v12_effective_doi"] == works[0]["doi"]


def test_existing_literal_work_gains_external_route(example):
    root, _, put = example
    data = gzip.decompress((root / "works").read_bytes()).replace(b"10.5555/two", b"10.5555/one")
    put("works", gzip.compress(data))
    outputs = full(example)
    works = rows_of(gzip.decompress(outputs["doi-lookup-v12.tsv.gz"]))
    assert len(works) == 1 and works[0]["v12_membership"] == "both"
    assert works[0]["v11_membership"] == "literal_only" and works[0]["m1_held"] == "0"


@pytest.mark.parametrize("label,old,new,expected", [
    ("issue", b"/10.5555/one", b"/10.5555/neighbour", "issue card"),
    ("article", b"A. Green and B. Blue", b"A. Green and B. Brown", "Publisher author"),
    ("article", b"A. Green and B. Blue", b"B. Blue and A. Green", "Publisher author"),
    ("pubmed_elements", b"<Volume>9", b"<Volume>6", "coordinates"),
    ("raw_item", b'"bacdive_id": 27', b'"bacdive_id": 31', "unresolved"),
    ("med", b'"doi": null', b'"doi": "10.5555/conflict"', "Conflicting typed DOI"),
])
def test_conflicting_sources_deny_pilot(example, label, old, new, expected):
    root, config, put = example
    changed = (root / label).read_bytes().replace(old, new)
    put(label, changed)
    if label in {"issue", "article"}:
        decision = json.loads((root / "decision").read_bytes())
        decision[f"publisher_{label}"]["sha256"] = digest(changed)
        put("decision", decision)
    with pytest.raises(ValueError, match=expected):
        run(root, config, root, "pilot")


def test_another_translation_cannot_override_conflicting_english(example):
    root, config, put = example
    article = (root / "article").read_bytes().replace(b"Another translation", b"A. Green and B. Blue")
    article = article.replace(b'en" content="A. Green and B. Blue', b'en" content="A. Green and B. Brown')
    put("article", article)
    decision = json.loads((root / "decision").read_bytes())
    decision["publisher_article"]["sha256"] = digest(article)
    put("decision", decision)
    with pytest.raises(ValueError, match="Publisher author"):
        run(root, config, root, "pilot")


def test_replaced_native_doi_fails_closed(example):
    root, config, put = example
    source = json.loads(gzip.decompress((root / "native_inventory").read_bytes()))
    source["rows"][0]["doi_tokens_elsewhere_on_this_item"] = ["10.5555/another"]
    put("native_inventory", gzip.compress(json.dumps(source).encode()))
    with pytest.raises(ValueError, match="not an unresolved"):
        run(root, config, root, "pilot")
