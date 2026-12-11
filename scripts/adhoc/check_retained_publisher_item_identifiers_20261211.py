"""Compare retained PubMed PIIs and titles to original Crossref work metadata.

2026-12-11, EdgeMech #321. Consume pinned native-item, PubMed and registry
inputs. Compare the original PII cohort or every unresolved item in a later
dated attribution table. Report bibliographic leads without querying a provider.
"""

import argparse
import csv
import gzip
import io
import json
import re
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


def work_matches(work, titles, identifiers, *, original_titles=False):
    if not isinstance(work.get("DOI"), str) or not work["DOI"].strip():
        return {}
    result = defaultdict(set)
    fields = [("title", "same_title")]
    if original_titles:
        fields.append(("original-title", "same_original_title"))
    for field, role in fields:
        values = work.get(field, [])
        require(isinstance(values, list) and all(isinstance(t, str) for t in values),
                "Invalid Crossref title array")
        for title in values:
            key = title_key(title)
            if not key:
                continue
            for uid in titles.get(key, []):
                result[uid].add(role)
    values = work.get("alternative-id", [])
    require(isinstance(values, list) and all(isinstance(value, str) for value in values),
            "Invalid Crossref alternative IDs")
    for value in values:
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


def unresolved_items(reader, locators, column, expected_count, only_uid):
    """Select the newest confirmed-DOI column and retain exact native positions."""
    versioned = {int(match[1]): key for key in reader.fieldnames
                 if (match := re.fullmatch(r"v([1-9][0-9]*)_confirmed_doi", key))}
    require(versioned and versioned[max(versioned)] == column
            and reader.fieldnames.count(column) == 1, "Expected the latest confirmed DOI column")
    seen = set()
    count = 0
    by_pmid = defaultdict(list)
    prior_candidates = {}
    for row in reader:
        uid, item = row["pmid"], row["item_pointer"]
        require(None not in row and row[column] is not None and item not in seen
                and row["native_role"] == "bibliography"
                and re.fullmatch(r"/(0|[1-9][0-9]*)", row["record_pointer"])
                and (item == row["record_pointer"] + "/External links/literature"
                     or re.fullmatch(re.escape(row["record_pointer"])
                                     + r"/External links/literature/(0|[1-9][0-9]*)", item)),
                "Invalid or repeated native bibliography position")
        seen.add(item)
        if row[column]:
            require(re.fullmatch(r"10\.[0-9]{4,9}/\S+", row[column]), "Invalid assigned DOI")
            continue
        count += 1
        if only_uid is not None and uid != only_uid:
            continue
        require(uid in locators and uid == locators[uid]["uid"]
                and row["pubmed_status"] == "no_typed_doi"
                and row["pubmed_response_sha256"] == locators[uid]["source_sha256"],
                "Unresolved native item differs from its PubMed locator")
        candidate = row["openalex_candidate_doi"]
        require(candidate is not None and prior_candidates.setdefault(uid, candidate) == candidate,
                "Inconsistent prior candidate for the same PMID")
        by_pmid[uid].append(item)
    require(by_pmid and count == expected_count, "Incomplete unresolved item selection")
    return by_pmid, prior_candidates


def measure(root, bindings, selected_uid, *, column=None):
    def source(key):
        rel, sha = bindings[key]
        return checked_file(root / rel, sha)

    locators = json.loads(source("locators"))["by_pmid"]
    items = csv.DictReader(io.StringIO(gzip.decompress(source("items")).decode()), delimiter="\t")
    prior_candidates = {}
    if column is None:
        cohort = selected(items, locators, selected_uid)
    else:
        summary = json.loads(source("item_summary"))
        cohort, prior_candidates = unresolved_items(
            items, locators, column, summary["unresolved_pmid_only_items"], selected_uid)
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
                    if key := title_key(title):
                        titles[key].add(uid)
                out[uid] = {"native_items": sorted(cohort[uid]), "pii": piis,
                            "pubmed_response_sha256": page["sha256"], "registry_leads": []}
    require(out.keys() == cohort.keys(), "Unverified PubMed cohort")
    files = json.loads(source("registry_inventory"))
    extra, sha = bindings["registry_extra"]
    require(extra not in files, "Repeated supplemental registry source")
    files[extra] = sha
    counts = Counter()
    compared_works = set()
    for name, sha in sorted(files.items()):
        for member, raw in responses(name, checked_file(root / name, sha)):
            counts["source_units"] += 1
            try:
                obj = json.loads(raw)
            except (ValueError, UnicodeDecodeError):
                continue
            for pointer, work in crossref_works(obj):
                counts["crossref_work_positions"] += 1
                if column is not None and work.get("DOI"):
                    compared_works.add(work["DOI"].strip().lower())
                    for field in ("title", "original-title", "alternative-id"):
                        counts[f"positions_with_{field}"] += int(any(work.get(field, [])))
                for uid, reasons in work_matches(work, titles, ids, original_titles=column is not None).items():
                    out[uid]["registry_leads"].append({"doi": work["DOI"], "matches": sorted(reasons),
                        "source": name, "member": member, "pointer": pointer, "response_sha256": digest(raw)})
    if column is not None:
        counts["distinct_registry_dois"] = len(compared_works)
        for uid, row in out.items():
            row["previous_openalex_candidate"] = prior_candidates[uid]
            for lead in row["registry_leads"]:
                lead["matches_prior_candidate"] = lead["doi"].casefold() == prior_candidates[uid].casefold()
    return {"by_pmid": out, "distinct_pmids": len(out), "native_items": sum(map(len, cohort.values())),
            "source_files": len(files), "source_counts": dict(counts)}


def check_positive_control(result, uid, column, expected_doi):
    require(result.get("item_doi_column") == column and isinstance(expected_doi, str) and expected_doi.strip(),
            "Invalid work-title control configuration")
    leads = result["by_pmid"][uid]["registry_leads"]
    require(any(row["doi"].casefold() == expected_doi.casefold() and "same_title" in row["matches"]
                for row in leads),
            "Positive work-title control failed")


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
    column = config.get("item_doi_column")
    if args.phase == "full":
        require(args.pilot_sha, "Full comparison needs the reopened pilot digest")
        pilot = json.loads(checked_file(path, args.pilot_sha))
        require(pilot["config_sha256"] == args.config_sha and set(pilot["by_pmid"]) == {uid},
                "Missing earlier pilot or different inputs")
        if column is not None:
            check_positive_control(pilot, uid, column, config["control_registry_doi"])
    result = measure(args.root, config["inputs"], uid if args.phase == "pilot" else None, column=column)
    result["config_sha256"] = args.config_sha
    if column is not None:
        result["item_doi_column"] = column
        check_positive_control(result, uid, column, config["control_registry_doi"])
    if args.phase == "full":
        require(result["by_pmid"][uid] == pilot["by_pmid"][uid]
                and result["source_counts"] == pilot["source_counts"]
                and result["source_files"] == pilot["source_files"], "Different pilot in full result")
    publish(args.out / f"{args.phase}.json", encoded(result), allow_identical=True)


if __name__ == "__main__":
    main()
