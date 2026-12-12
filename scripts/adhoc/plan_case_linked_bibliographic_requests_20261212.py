"""Plan case-linked bibliography requests from retained fields, #321, 2026-12-12.

Input a sealed worklist, portable item table, earlier page metadata and local
case-specific notes. Write private, immutable pilot and planning reports offline.
"""

import argparse
import csv
import gzip
import io
import json
from collections import Counter
from pathlib import Path
from urllib.parse import urlencode
from zipfile import ZipFile

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from plan_pubmed_pii_bibliographic_queries_20261211 import measure, response_index
from plan_recurrent_pubmed_work_queries_20261211 import INPUTS
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

ENDPOINT = "https://api.crossref.org/works"
SELECT = ("DOI", "alternative-id", "title", "original-title", "container-title", "author", "ISSN",
          "issued", "published-print", "published-online", "volume", "issue", "page", "type", "article-number")
TARGET_STATES = ("planned", "native_edition_only", "distinct_native_work_only")


def restricted_request(original):
    params = original["parameters"]
    require(original["method"] == "GET" and set(params) == {"query.bibliographic", "rows"}
            and params["rows"] == "5" and isinstance(params["query.bibliographic"], str)
            and params["query.bibliographic"].strip() and "@" not in params["query.bibliographic"],
            "Invalid bibliographic request fields")
    terms = {"query.bibliographic": params["query.bibliographic"], "rows": "5"}
    require(original["url"] == ENDPOINT + "?" + urlencode(terms), "Different source URL")
    terms["select"] = ",".join(SELECT)
    return {"method": "GET", "parameters": terms, "url": ENDPOINT + "?" + urlencode(terms)}


def outside(worklist):
    return [r for r in worklist["rows"] if r["coverage"] == {} and r["source_observations"] == {}]


def status(uid, held, note, resolved, earlier, has_xml):
    if uid in held:
        return "lane_hold"
    if resolved:
        return "already_attributed"
    if earlier:
        return "prior_title_request"
    if note.get("status") == "serial_count_control":
        return "serial_count_control"
    if not has_xml:
        return "summary_only"
    return note.get("status", "planned")


def portable_items(blob):
    table = csv.DictReader(io.StringIO(gzip.decompress(blob).decode()), delimiter="\t")
    fields = [f"v{v}_confirmed_doi" for v in range(4, 11)]
    require(set(fields) <= set(table.fieldnames), "Incomplete portable DOI columns")
    result = {}
    for row in table:
        key = row["record_pointer"], row["item_pointer"], row["pmid"]
        require(key not in result, "Repeated portable citation position")
        result[key] = {k: row[k] for k in ("native_role", "pubmed_response_sha256", "med_status",
                       "pubmed_status", "openalex_status", "openalex_candidate_doi", "v4_role",
                       "medra_disposition", "registered_object_role", "journal_identifier_role", *fields)}
    return result


def build(rows, cfg, sources):
    keys = {r["pmid"] for r in rows}
    require(len(rows) == len(keys), "Expected a unique case-linked position per work")
    table = portable_items(sources["v10"])
    loaded = json.loads(sources["projection"])["by_pmid"]
    xml_uids = keys.intersection(loaded)
    xml_rows = {r["pmid"]: r for r in measure(sources, xml_uids, require_pii=False)} if xml_uids else {}
    with ZipFile(io.BytesIO(sources["summary"])) as za:
        summaries = response_index(za, "summary", keys - xml_uids)
    page_rows = [r for k in ("page73", "page127") for r in json.loads(sources[k])["rows"]]
    preceding = {r["pmid"] for r in page_rows}
    prior_urls = {r["page"]["planned_url"] for r in page_rows}
    leads = {k: {r["pmid"] for r in json.loads(sources[k])["candidate_rows"]}
             for k in ("compared349", "compared592")}
    cases = set()
    inventory = []
    targets = []
    for entry in sorted(rows, key=lambda r: int(r["pmid"])):
        uid = entry["pmid"]
        rec, item = entry["record_pointer"], entry["item_pointer"]
        portable = table[(rec, item, uid)]
        require(portable["native_role"] == "bibliography", "Different native citation role")
        resolved = [v for k, v in portable.items() if k.endswith("_confirmed_doi") and v]
        note = cfg["observations"].get(uid, {})
        local = xml_rows.get(uid)
        if local is None:
            member, sha, _, summary = summaries[uid]
            require(summary["uid"] == uid and [v["value"] for v in summary["articleids"]
                    if v["idtype"] == "pubmed"] == [uid], "Wrong summary identity")
            local = {"esummary_member": member, "esummary_sha256": sha, "esummary_pointer": "/result/" + uid,
                     "esummary": {k: summary[k] for k in ("title", "fulljournalname", "pubdate", "issn",
                                                          "essn", "volume", "issue", "pages", "articleids")}}
        else:
            require(any(n["raw_record_pointer"] == rec and n["item_pointer"] == item
                        and n["pmid"] == uid and n["source_role"] == "bibliography"
                        for n in local["native_items"]), "Missing exact native metadata owner")
        require(local["esummary_sha256"] == portable["pubmed_response_sha256"], "Different PubMed source")
        exact_page = uid in preceding or local.get("request", {}).get("url") in prior_urls
        decision = status(uid, cfg["lane_holds"], note, resolved, exact_page, uid in xml_rows)
        if decision in TARGET_STATES:
            request = restricted_request(local["request"])
            require(not any(v["idtype"] == "doi" for v in local["esummary"]["articleids"])
                    and not any(v["type"] == "doi" for k in ("elocations", "article_ids")
                                for v in local["efetch"][k]), "Existing primary DOI in PubMed fields")
            targets.append({**local, "request_scope": decision, "request": request})
        for case in entry["cases"]:
            pair = (case["ordinal"], item)
            require(type(case["ordinal"]) is int and pair not in cases and
                    case["census_role"] in ("historical_only", "authored"), "Invalid case/item pair")
            cases.add(pair)
        inventory.append({"record_pointer": rec, "item_pointer": item, "pmid": uid, "cases": entry["cases"],
                          "status": decision, "portable": portable, "prior_queried_page": exact_page,
                          "prior_registered_candidate_in_saved_comparisons": {k: uid in ids for k, ids in leads.items()},
                          "prior_single_work_evidence": note,
                          "pubmed": {k: v for k, v in local.items() if k.startswith(("esummary", "efetch"))}})
    return {"inventory": inventory, "rows": targets, "source_scope": "Offline planning only",
            "selected_registration_fields": list(SELECT),
            "works": len(targets), "native_items": sum(len(r["native_items"]) for r in targets),
            "case_linked_positions": len(inventory), "case_item_pairs": len(cases),
            "case_linked_status_counts": dict(Counter(r["status"] for r in inventory)),
            "case_roles": dict(Counter(c["census_role"] for r in inventory for c in r["cases"]))}


def run(phase, root, config, sha, out):
    cfg = json.loads(checked_file(config, sha))
    pins = {k: INPUTS[k] for k in ("summary", "fetch", "native", "projection", "prior")}
    require(not set(pins).intersection(cfg["sources"]), "Duplicate source designation")
    pins.update(cfg["sources"])
    sources = {}
    for key, (rel, pin) in pins.items():
        path = (root / rel).resolve()
        require(not Path(rel).is_absolute() and path.is_relative_to(root.resolve()), "External source path")
        sources[key] = checked_file(path, pin)
    selected = outside(json.loads(sources["worklist"]))
    uid = cfg["pilot"]
    first = [r for r in selected if r["pmid"] == uid]
    require(len(first) == 1, "Missing or repeated control")
    pilot = build(first, cfg, sources)
    require(pilot["inventory"][0]["status"] == "serial_count_control" and not pilot["rows"],
            "Control entered target list or lacks prior evidence")
    provenance = {"manifest_sha256": sha, "source_pins": pins}
    pilot.update(provenance)
    blob = encoded(pilot)
    path = out / "pilot.json"
    if phase == "pilot":
        publish(path, blob, allow_identical=True)
        return
    require(path.read_bytes() == blob, "Saved one-work control differs")
    request_uid = cfg["request_pilot"]
    request_one = [r for r in selected if r["pmid"] == request_uid]
    require(len(request_one) == 1 and request_uid != uid, "Missing separate request control")
    first_request = build(request_one, cfg, sources)
    require(first_request["works"] == 1 and len(first_request["rows"]) == 1
            and first_request["rows"][0]["pmid"] == request_uid, "Request control did not produce a request")
    first_request.update(provenance, pilot_sha256=digest(blob))
    first_bytes = encoded(first_request)
    first_path = out / "request-pilot.json"
    if phase == "request-pilot":
        publish(first_path, first_bytes, allow_identical=True)
        return
    require(first_path.read_bytes() == first_bytes, "Saved one-request control differs")
    require(set(cfg["observations"]) | set(cfg["lane_holds"]) <= {r["pmid"] for r in selected},
            "Operator scope names a work outside this worklist")
    require(all(note["note"] in sources for note in cfg["observations"].values()), "Missing cited source note")
    result = build(selected, cfg, sources)
    require(result["case_linked_positions"] == 43 and result["case_item_pairs"] == 57
            and [r for r in result["inventory"] if r["pmid"] == uid] == pilot["inventory"],
            "Different case population or stored control")
    require([r for r in result["rows"] if r["pmid"] == request_uid] == first_request["rows"],
            "Different request in full scope")
    result.update(provenance, pilot_sha256=digest(blob), request_pilot_sha256=digest(first_bytes))
    publish(out / "query-plan-full.json", encoded(result), allow_identical=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "request-pilot", "full"))
    parser.add_argument("root", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("manifest_sha256")
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.phase, args.root, args.manifest, args.manifest_sha256, args.out)


if __name__ == "__main__":
    main()
