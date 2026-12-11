"""Compare retained PubMed PIIs and titles to original Crossref work metadata.

2026-12-11, EdgeMech #321. Consume pinned native-item, PubMed and registry
inputs. Report bibliographic leads only, without querying a provider.
"""

import argparse
import csv
import gzip
import io
import json
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from find_retained_registry_openalex87_20261211 import responses
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require


def title_key(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split()).rstrip(".")


def crossref_works(obj):
    prefix = ""
    if isinstance(obj, dict) and type(obj.get("status")) is int and obj["status"] == 200:
        obj = obj.get("body")
        prefix = "/body"
    if not isinstance(obj, dict) or obj.get("status") != "ok":
        return
    kind = obj.get("message-type")
    if kind == "work":
        yield f"{prefix}/message", obj["message"]
    if kind == "work-list":
        for i, work in enumerate(obj["message"]["items"]):
            yield f"{prefix}/message/items/{i}", work


def work_matches(work, titles, identifiers):
    if not isinstance(work.get("DOI"), str) or not work["DOI"].strip():
        return {}
    result = defaultdict(set)
    for title in work.get("title", []):
        for uid in titles.get(title_key(title), []):
            result[uid].add("same_title")
    for value in work.get("alternative-id", []):
        for uid in identifiers.get(value, []):
            result[uid].add("same_alternative_id")
    return result


def selected(rows, locators, only_uid):
    selected_rows = defaultdict(list)
    for row in rows:
        uid = row["pmid"]
        if (only_uid is not None and uid != only_uid) or row["openalex_status"] != "no_doi":
            continue
        loc = locators[uid]
        if (not any(i["idtype"] == "pii" for i in loc["other_articleids"])
                or any(i["idtype"] in {"pmc", "pmcid"} for i in loc["other_articleids"])):
            continue
        require(not row["v4_confirmed_doi"] and not row["openalex_candidate_doi"]
                and row["med_status"] == "med_without_reported_doi"
                and row["pubmed_status"] == "no_typed_doi"
                and loc["uid"] == uid and loc["source_sha256"] == row["pubmed_response_sha256"],
                "Inconsistent item or source scope")
        selected_rows[uid].append(row["item_pointer"])
    require(selected_rows and all(len(set(v)) == len(v) for v in selected_rows.values()),
            "Missing or repeated native citation item")
    return selected_rows


def measure(root, bindings, selected_uid):
    def source(key):
        rel, sha = bindings[key]
        return checked_file(root / rel, sha)

    locators = json.loads(source("locators"))["by_pmid"]
    items = csv.DictReader(io.StringIO(gzip.decompress(source("items")).decode()), delimiter="\t")
    cohort = selected(items, locators, selected_uid)
    ids, titles = defaultdict(set), defaultdict(set)
    out = {}
    with ZipFile(io.BytesIO(source("pubmed"))) as archive:
        for page in json.loads(archive.read("manifest.json"))["pages"]:
            uids = cohort.keys() & page["requested"]
            if not uids:
                continue
            raw = archive.read(page["member"])
            require(digest(raw) == page["sha256"] and len(raw) == page["bytes"], "Changed PubMed page")
            native = json.loads(raw)["result"]
            for uid in sorted(uids):
                record, loc = native[uid], locators[uid]
                require(uid not in out and native["uids"].count(uid) == 1 and record["uid"] == uid
                        and [i["value"] for i in record["articleids"] if i["idtype"] == "pubmed"] == [uid]
                        and not any(i["idtype"] == "doi" for i in record["articleids"])
                        and [i for i in record["articleids"] if i["idtype"] != "pubmed"] == loc["other_articleids"]
                        and all(record[k] == v for k, v in loc["fields"].items())
                        and loc["source_sha256"] == page["sha256"], "Different native PubMed locator")
                piis = sorted({i["value"] for i in record["articleids"] if i["idtype"] == "pii"})
                require(all(isinstance(i, str) and i.strip() for i in piis), "Empty publisher identifier")
                for i in piis:
                    ids[i].add(uid)
                for title in (record["title"], record["vernaculartitle"]):
                    if title.strip():
                        titles[title_key(title)].add(uid)
                out[uid] = {"native_items": sorted(cohort[uid]), "pii": piis,
                            "pubmed_response_sha256": page["sha256"], "registry_leads": []}
    require(out.keys() == cohort.keys(), "Unverified PubMed cohort")
    files = json.loads(source("registry_inventory"))
    extra, sha = bindings["registry_extra"]
    require(extra not in files, "Repeated supplemental registry source")
    files[extra] = sha
    counts = Counter()
    for name, sha in sorted(files.items()):
        for member, raw in responses(name, checked_file(root / name, sha)):
            counts["source_units"] += 1
            try:
                obj = json.loads(raw)
            except (ValueError, UnicodeDecodeError):
                continue
            for pointer, work in crossref_works(obj):
                counts["crossref_work_positions"] += 1
                for uid, reasons in work_matches(work, titles, ids).items():
                    out[uid]["registry_leads"].append({"doi": work["DOI"], "matches": sorted(reasons),
                        "source": name, "member": member, "pointer": pointer, "response_sha256": digest(raw)})
    return {"by_pmid": out, "distinct_pmids": len(out), "native_items": sum(map(len, cohort.values())),
            "source_files": len(files), "source_counts": dict(counts)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=["pilot", "full"])
    for name in ("root", "config", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--config-sha", required=True)
    p.add_argument("--pilot-sha")
    args = p.parse_args()
    config = json.loads(checked_file(args.config, args.config_sha))
    uid = config["control_pmid"]
    path = args.out / "pilot.json"
    if args.phase == "full":
        require(args.pilot_sha, "Full comparison needs the reopened pilot digest")
        pilot = json.loads(checked_file(path, args.pilot_sha))
        require(pilot["config_sha256"] == args.config_sha and set(pilot["by_pmid"]) == {uid},
                "Missing earlier pilot or different inputs")
    result = measure(args.root, config["inputs"], uid if args.phase == "pilot" else None)
    result["config_sha256"] = args.config_sha
    if args.phase == "full":
        require(result["by_pmid"][uid] == pilot["by_pmid"][uid]
                and result["source_counts"] == pilot["source_counts"]
                and result["source_files"] == pilot["source_files"], "Different pilot in full result")
    publish(args.out / f"{args.phase}.json", encoded(result), allow_identical=True)


if __name__ == "__main__":
    main()
