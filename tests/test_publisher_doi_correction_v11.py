import gzip
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from apply_publisher_doi_correction_v11_20261212 import (  # noqa: E402
    PMID_COLUMNS,
    as_tsv,
    digest,
    rows_of,
    run,
)


@pytest.fixture
def example(tmp_path):
    old, new = "10.5555/example.old", "10.5555/example.new"
    base = tmp_path / "inputs"
    out = tmp_path / "out"
    base.mkdir()
    out.mkdir()
    config = {"pmid": "20", "literal_control_pmid": "30", "pilot_pointer": "/2/items/0",
              "positions": 2, "files": {}}

    def put(name, value):
        if isinstance(value, (dict, list)):
            value = json.dumps(value).encode()
        (base / name).write_bytes(value)
        config["files"][name] = [name, digest(value)]

    def page(doi, vol, issue, pages, notice=""):
        fields = {"journal_title": "Example", "title": "Example article", "volume": vol,
                  "issue": issue, "firstpage": pages[0], "lastpage": pages[1], "doi": doi}
        return ("".join(f'<meta name="citation_{k}" content="{v}"/>' for k, v in fields.items()) + notice).encode()

    labels = ("Correction information", "Date of correction: June 5, 2014", "Reason for correction: DOI correction",
              "Correction: Article", f"Details: Wrong: {old}  Right: {new}")
    target = page(new, "40", "3", ("7", "8"), "<li>" + "".join(f"<span>{s}</span>" for s in labels) + "</li>")
    control = page(old, "40", "2", ("3", "4"))
    put("article_page", target)
    put("control_page", control)
    decision = {"journal": "Example", "articles": [
        {"doi": new, "volume": "40", "issue": "3", "pages": "7-8", "html_bytes": len(target),
         "html_sha256": digest(target), "correction": {"date": "2014-06-05", "subject": "article DOI",
                                                       "previously_displayed": old, "corrected": new}},
        {"doi": old, "volume": "40", "issue": "2", "pages": "3-4", "html_bytes": len(control),
         "html_sha256": digest(control)}]}
    put("notice", decision)
    put("med_response", {"resultList": {"result": [{"pmid": "20", "source": "MED", "title": "Example article.",
                        "doi": old, "pageInfo": "7-8", "journalVolume": "40", "issue": "3"}]}})
    put("literal_positions", gzip.compress(as_tsv(
        ("doi", "raw_doi_token", "role", "valid_pmids_json", "doi_pointer"),
        [[old, old, "bibliography_doi", '["30"]', "/9/items/DOI"]])))
    native = [{"item_pointer": f"/{i}/items/0", "raw_record_pointer": f"/{i}", "source_role": "bibliography",
               "bacdive_id": i, "pmid": "31" if i == 1 else "20", "med_status": "reported" if i > 1 else "",
               "unambiguous_med_doi": old if i > 1 else "", "native_pmid_fields": {"Pubmed-ID": "20" if i > 1 else "31"}}
              for i in (1, 2, 3)]
    put("native", gzip.compress(json.dumps({"rows": native}).encode()))
    field_header = ("item_pointer", "doi_pointer", "bid", "key", "raw_value", "pmid", "v10_attributed_doi", "retained_med_doi")
    put("fields", as_tsv(field_header, [
        [r["item_pointer"], r["item_pointer"] + "/DOI", r["bacdive_id"], "DOI", "opaque-token", "20", old, old]
        for r in native[1:]]))
    work = {"doi": old, "membership": "both", "literal_numbered_reference_mentions": "0",
            "literal_bibliography_mentions": "1", **dict.fromkeys(PMID_COLUMNS, ""),
            "v10_source_routes": "literal+pmid_only_item"}
    work["external_pmid"] = "20"
    put("works", gzip.compress(as_tsv(work.keys(), [work.values()])))
    item = {"record_pointer": "/1", "item_pointer": "/1/items/0", "native_role": "bibliography", "pmid": "31",
            "med_status": "", "v10_confirmed_doi": ""}
    put("items", gzip.compress(as_tsv(item.keys(), [item.values()])))
    put("summary", {"distinct_doi_keys": 1, "native_pmid_only_items": 3, "item_table_positions": 1,
                    "attributed_pmid_only_items": 2, "unresolved_pmid_only_items": 1, "external_only_keys": 0,
                    "literal_keys": 1, "external_keys_including_literal_overlap": 1})
    return base, out, config, decision, put


def test_outside_sidecar_correction_and_literal_control(example):
    base, out, config, decision, _ = example
    with pytest.raises(FileNotFoundError):
        run(base, out, config, "full")
    run(base, out, config, "pilot")
    assert len(rows_of(gzip.decompress((out / "pilot-item.tsv.gz").read_bytes()))) == 1
    run(base, out, config, "full")
    run(base, out, config, "full")
    records = rows_of(gzip.decompress((out / "item-attributions-v11.tsv.gz").read_bytes()))
    assert [r["v10_item_row_present"] for r in records] == ["1", "0", "0"]
    new, old = (a["doi"] for a in decision["articles"])
    for r in records[1:]:
        assert r["v11_correction_native_doi_field"] == "opaque-token"
        assert r["v10_effective_doi"] == r["v11_unambiguous_med_doi_as_reported"] == old
        assert r["v11_effective_doi"] == new
    works = {r["doi"]: r for r in rows_of(gzip.decompress((out / "doi-lookup-v11.tsv.gz").read_bytes()))}
    assert works[old]["v11_membership"] == "literal_only"
    assert (works[new]["v11_external_pmid"], works[new]["v11_pmid_only_bibliography_items"]) == ("20", "2")


@pytest.mark.parametrize("mismatch", ["date", "both_successor_dois", "both_old_dois", "control_coordinates"])
def test_transcription_must_agree_with_pinned_journal_pages(example, mismatch):
    base, out, config, decision, put = example
    article, control = decision["articles"]
    if mismatch == "date":
        article["correction"]["date"] = "2014-06-06"
    elif mismatch == "both_successor_dois":
        article["doi"] = article["correction"]["corrected"] = "10.5555/elsewhere"
    elif mismatch == "both_old_dois":
        control["doi"] = article["correction"]["previously_displayed"] = "10.5555/elsewhere"
    else:
        control["pages"] = "4-5"
    put("notice", decision)
    with pytest.raises(ValueError, match="Publisher"):
        run(base, out, config, "pilot")
    assert not (out / "pilot-item.tsv.gz").exists()
