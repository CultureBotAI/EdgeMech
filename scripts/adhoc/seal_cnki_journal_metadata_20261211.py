"""Replay three reviewed journal DOI/PMID bindings and package bibliographic fields (#321, 2026-12-11).

Inputs are pinned issuer and PubMed records, selected journal fields and the per-work
comparison notes. Outputs are private item bindings and a selected-source ZIP.
"""

import argparse
import csv
import io
import json
from pathlib import Path
from zipfile import ZipFile

from archive_epmc_lite_identity_responses_20261211 import save_response_zip
from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PLAN = "cf68988472430b8640fd117350408a52943aeaaac85ee928e20d5718c8c15cf9"
PINS = "7dc03f95281812839078b24088ce443397e0274b5b5e31dae73688444d07756e"
NOTES = "305028b17d05f4edc0af2acf8bffc8a195ddcbb7b1b5f2e0feabde34ace5d9b0"
CONTROL = "25693402"
SOURCES = {CONTROL: ("publisher-citations", "publisher-doi"), "29738195": ("journal-citation-tags",),
           "26927383": ("issue-page2", "publisher-citation")}


def publication_doi(uid, pages):
    if uid == CONTROL:
        return pages["publisher-doi"]["selected_elements"]["DOI"]
    if uid == "29738195":
        values = [v["content"] for v in pages["journal-citation-tags"]["citation_tags"] if v["name"] == "citation_doi"]
        require(len(values) == 1, "Expected one own citation DOI")
        return values[0]
    require(uid == "26927383", "Unexpected journal source")
    article = pages["publisher-citation"]
    fields = article["selected_elements"]
    require(pages["issue-page2"]["matches"] == [{"title": fields["paperDetail_tt"], "url": article["url"]}],
            "Issue and registered journal article differ")
    label, doi = fields["paperDetail_doi"].split(":", 1)
    require(label.strip() == "DOI", "Expected an explicitly labeled journal DOI")
    return doi.strip()


def row_for(work, directory, pins, reasons, pubmed):
    uid, doi = work["pmid"], work["doi"]
    page = pubmed.read(work["pubmed_member"])
    item = json.loads(page)["result"][uid]
    require(digest(page) == work["pubmed_sha256"] and item["uid"] == uid
            and [i["value"] for i in item["articleids"] if i["idtype"] == "pubmed"] == [uid]
            and not any(i["idtype"] == "doi" for i in item["articleids"])
            and all(item[k] == v for k, v in work["pubmed"].items()), "PubMed source or metadata differs")
    native = work["native_item"]
    require(native["native_role"] == "bibliography"
            and native["item_pointer"].startswith(native["record_pointer"] + "/External links/literature/"),
            "Native citation role differs")
    docs, evidence, members = {}, [], {}
    for source in ("handle", *SOURCES[uid]):
        name = f"{uid}/{source}.json"
        raw = checked_file(directory / name, pins[name])
        obj = json.loads(raw)
        if source == "handle":
            require(type(obj["responseCode"]) is int and obj["responseCode"] == 1 and obj["handle"] == doi,
                    "Handle record or status differs")
            # Keep the public resolution links; omit administrative handle entries.
            links = [x["data"]["value"] for x in obj["values"] if x["type"] == "URL"]
            require(links, "Missing DOI registry route")
            url = "https://doi.org/api/handles/" + doi
            data = encoded({"url": url, "doi": doi, "registered_urls": links, "raw_response_sha256": digest(raw)})
        else:
            require(type(obj["status"]) is int and obj["status"] == 200, "Journal did not return metadata")
            url, data = obj["url"], raw
            docs[source] = obj
        members[name] = data
        evidence.append({"member": name, "sha256": digest(data), "url": url})
    require(publication_doi(uid, docs) == doi, "Different journal-owned DOI")
    return ({"pmid": uid, "doi": doi, "role": "publisher_article_identifier_verified", "native_items": [native],
             "pubmed_response_member": work["pubmed_member"], "pubmed_response_sha256": digest(page),
             "pubmed_pointer": work["pubmed_pointer"], "reason": reasons[uid], "evidence": evidence}, members)


def replay(root, phase):
    path = root / "cnki-3-registration-identities-20261211"
    directory, out = path / "journal", path / "journal/canonical"
    plan = json.loads(checked_file(path / "plan.json", PLAN))
    lines = checked_file(directory / "SOURCE-INPUTS.sha256", PINS).decode().splitlines()
    pins = dict(line.split("  ", 1)[::-1] for line in lines)
    notes = csv.DictReader(io.StringIO(checked_file(directory / "COMPARISONS.tsv", NOTES).decode()), delimiter="\t")
    reasons = {r["pmid"]: r["reason"] for r in notes}
    archive = checked_file(root / "bacdive-med-1085-pubmed-esummary-20261211/ncbi-pubmed-esummary-responses.zip",
                           plan["pubmed_archive_sha256"])
    require(list(SOURCES) == [w["pmid"] for w in plan["works"]] and set(reasons) == set(SOURCES), "Different roster")
    with ZipFile(io.BytesIO(archive)) as pubmed:
        control, selected = row_for(plan["works"][0], directory, pins, reasons, pubmed)
        pilot = encoded(control)
        if phase == "pilot":
            publish(out / "pilot.json", pilot, allow_identical=True)
            return
        checked_file(out / "pilot.json", digest(pilot))
        rows = [control]
        for work in plan["works"][1:]:
            case, members = row_for(work, directory, pins, reasons, pubmed)
            require(selected.keys().isdisjoint(members), "Duplicate member")
            rows.append(case)
            selected.update(members)
    manifest = {"scope": "Selected journal citation and DOI registration metadata",
                "members": [e for row in rows for e in row["evidence"]]}
    selected["manifest.json"] = encoded(manifest)
    source_zip = out / "cnki-journal-metadata.zip"
    save_response_zip(selected, source_zip)
    publish(out / "roles.json", encoded({"plan_sha256": PLAN, "native_source_inputs_sha256": PINS,
                                         "case_comparisons_sha256": NOTES, "source_zip_sha256": digest(source_zip.read_bytes()),
                                         "pilot_sha256": digest(pilot), "rows": rows}), allow_identical=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("phase", choices=("pilot", "full"))
    args = parser.parse_args()
    replay(args.root, args.phase)
