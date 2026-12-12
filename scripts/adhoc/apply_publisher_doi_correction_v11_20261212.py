"""Apply a dated publisher correction to existing portable bibliography records, 2026-12-12.

Inputs are pinned, private v10 work/item streams, native positions and a publisher's
correction with a distinct control article. Outputs are local pilot and successor tables
for the portable v11 PR. No source data, host paths or credentials belong in Git.
"""

import argparse
import csv
import gzip
import io
import json
from collections import Counter
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

from append_cnki_journal_attributions_20261211 import restore
from append_corroborated_openalex_dois_20261211 import rows_of
from append_pubmed_doi_spellings_20261211 import as_tsv, checked
from bacdive_private_report_20261210 import publish
from export_typed_bacdive_doi_roster_20261209 import gzip_bytes
from verify_bacdive_med_completeness_20261210 import digest, require

PMID_COLUMNS = ("external_pmid", "numbered_title_attributed_pmid", "confirmed_openalex_pubmed_pmids",
                "confirmed_medra_pmids", "confirmed_jalc_pmids", "confirmed_cnki_pmids",
                "serial_corroborated_pmid", "annales_pmid", "journal_issue_pmid")
WORK_FIELDS = ("v11_membership", "v11_external_pmid", "v11_pmid_only_numbered_reference_items",
               "v11_pmid_only_bibliography_items", "v11_source_routes", "v11_correction_sha256")
ITEM_FIELDS = ("v10_item_row_present", "v11_bacdive_id", "v10_effective_doi", "v11_effective_doi",
               "v11_unambiguous_med_doi_as_reported", "v11_correction_native_doi_field",
               "v11_correction_date", "v11_correction_sha256")


def indexed(rows, column):
    result = {row[column]: row for row in rows}
    require(len(result) == len(rows) and "" not in result, f"Duplicate or empty {column}")
    return result


class JournalPage(HTMLParser):
    """Read deposited citation metadata and the visible correction notice from J-STAGE."""

    def __init__(self, content):
        super().__init__()
        self.metadata = {}
        self.corrections = []
        self.list_items = []
        self.feed(content.decode("utf-8-sig"))
        self.close()

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == "li":
            self.list_items.append([])
        if tag == "meta" and "content" in fields:
            self.metadata.setdefault(fields.get("name"), []).append(fields["content"])

    def handle_endtag(self, tag):
        if tag == "li" and self.list_items:
            parts = self.list_items.pop()
            if parts[:1] == ["Correction information"]:
                self.corrections.append(parts)

    def handle_data(self, data):
        text = " ".join(data.split())
        if text and self.list_items:
            self.list_items[-1].append(text)


def verify_page(record, page, journal):
    require(len(page) == record["html_bytes"] and digest(page) == record["html_sha256"],
            "Publisher page differs from dated correction record")
    parsed = JournalPage(page)
    first, last = record["pages"].split("-")
    expected = {"citation_doi": record["doi"], "citation_volume": record["volume"],
                "citation_issue": record["issue"], "citation_firstpage": first,
                "citation_lastpage": last, "citation_journal_title": journal}
    require(all(parsed.metadata.get(key) == [value] for key, value in expected.items()),
            "Publisher citation fields differ from the saved projection")
    return parsed


def verify_notice(parsed, correction):
    when = date.fromisoformat(correction["date"])
    label = f"{when:%B} {when.day}, {when.year}"
    expected = ["Correction information", f"Date of correction: {label}", "Reason for correction: DOI correction",
                "Correction: Article",
                f"Details: Wrong: {correction['previously_displayed']} Right: {correction['corrected']}"]
    require(parsed.corrections.count(expected) == 1,
            "Publisher's dated Wrong/Right notice differs from the saved projection")


def evidence(root, config):
    def source(key):
        return checked(root, config["files"][key])

    target = config["pmid"]
    control_pmid = config["literal_control_pmid"]
    require(target.isdecimal() and control_pmid.isdecimal() and target != control_pmid, "Ambiguous PMID roles")
    notice_bytes = source("notice")
    projection = json.loads(notice_bytes)
    article, control = projection["articles"]
    notice = article["correction"]
    old, new = notice["previously_displayed"], notice["corrected"]
    require(old == control["doi"] and new == article["doi"] and old != new and notice["date"]
            and notice["subject"] == "article DOI", "Publisher correction and control disagree")
    article_page = verify_page(article, source("article_page"), projection["journal"])
    verify_notice(article_page, notice)
    verify_page(control, source("control_page"), projection["journal"])

    med = [r for r in json.loads(source("med_response"))["resultList"]["result"]
           if r.get("pmid") == target and r.get("source") == "MED"]
    require(len(med) == 1 and med[0]["doi"] == old and med[0]["pageInfo"] == article["pages"]
            and med[0]["journalVolume"] == article["volume"] and med[0]["issue"] == article["issue"]
            and article_page.metadata["citation_title"] == [med[0]["title"].rstrip(".")]
            and article["pages"] != control["pages"], "Original MED report or article coordinates differ")
    with gzip.open(io.BytesIO(source("literal_positions")), "rt", encoding="utf-8", newline="") as stream:
        literals = [r for r in csv.DictReader(stream, delimiter="\t") if r["doi"] in (old, new)]
    require(len(literals) == 1 and literals[0]["doi"] == literals[0]["raw_doi_token"] == old
            and literals[0]["role"] == "bibliography_doi"
            and json.loads(literals[0]["valid_pmids_json"]) == [control_pmid],
            "Different literal control, PMID or DOI membership")
    fields = [r for r in rows_of(source("fields")) if r["pmid"] == target]
    return (old, new, notice["date"], digest(notice_bytes), indexed(fields, "item_pointer"),
            literals[0]["doi_pointer"])


def project_item(native, prior, sidecar, correction, target):
    old, new, date, pin, fields, _ = correction
    selected = native["pmid"] == target
    pointer = native["item_pointer"]
    token = ""
    if selected:
        field = fields[pointer]
        require(native["source_role"] == "bibliography" and native["native_pmid_fields"] == {"Pubmed-ID": target}
                and pointer.startswith(native["raw_record_pointer"] + "/")
                and field["doi_pointer"] == pointer + "/DOI" and str(native["bacdive_id"]) == field["bid"]
                and field["key"] == "DOI" and field["raw_value"]
                and field["v10_attributed_doi"] == field["retained_med_doi"] == prior == old
                and native["unambiguous_med_doi"] == old, "Changed native position, role or prior assignment")
        token = field["raw_value"]
    return ["1" if sidecar else "0", str(native["bacdive_id"]), prior, new if selected else prior,
            native["unambiguous_med_doi"] or "", token, date if selected else "", pin if selected else ""]


def external_pmid(row):
    pmids = [row[k] for k in PMID_COLUMNS if row[k]]
    require(len(pmids) <= 1 and all(p.isdecimal() for p in pmids), "Ambiguous v10 external work identity")
    return pmids[0] if pmids else ""


def work_membership(literal, external):
    if literal and external:
        return "both"
    require(literal or external, "A v11 work has neither a literal nor an external route")
    return "literal_only" if literal else "external_only"


def work_table(works, counts, correction, target):
    old, new, _, pin, _, _ = correction
    header = tuple(next(iter(works.values())))
    require(new not in works and external_pmid(works[old]) == target
            and works[old]["v10_source_routes"] == "literal+pmid_only_item",
            "Unexpected correction predecessor membership")
    blank = dict.fromkeys(header, "")
    for field in header:
        if field.endswith(("_items", "_mentions")):
            blank[field] = "0"
        if field.endswith("source_routes"):
            blank[field] = "outside_v10"
        if field in ("m1_held", "m1_body", "m1_abstract", "m5_held", "m5_body", "m5_abstract"):
            blank[field] = "NA"
    blank.update(doi=new, membership="outside_v10")
    categories = Counter()

    def project():
        for key in sorted(set(works) | {new}):
            row = works.get(key, blank)
            pmid = external_pmid(row)
            route = row["v10_source_routes"]
            if key == old:
                pmid, route = "", "literal"
            elif key == new:
                pmid, route = target, "publisher_doi_correction"
            literal = int(row["literal_numbered_reference_mentions"]) + int(row["literal_bibliography_mentions"])
            category = work_membership(literal, pmid)
            categories[category] += 1
            yield [*row.values(), category, pmid, counts[key, "reference"], counts[key, "bibliography"],
                   route, pin if key in (old, new) else ""]

    data = as_tsv((*header, *WORK_FIELDS), project())
    return data, categories


def run(root, out, config, phase):
    def source(key):
        return checked(root, config["files"][key])

    correction = evidence(root, config)
    old, new, _, pin, fields, literal_pointer = correction
    native = indexed(json.loads(gzip.decompress(source("native")))["rows"], "item_pointer")
    old_work_bytes = gzip.decompress(source("works"))
    old_item_bytes = gzip.decompress(source("items"))
    works = indexed(rows_of(old_work_bytes), "doi")
    sidecar = indexed(rows_of(old_item_bytes), "item_pointer")
    base = {r["external_pmid"]: r["doi"] for r in works.values() if r["external_pmid"]}
    require(len(base) == sum(bool(r["external_pmid"]) for r in works.values()), "Multiple early DOI routes per PMID")
    target = config["pmid"]
    control = config["pilot_pointer"]
    require(base[target] == old and control in fields and control not in sidecar and native[control]["pmid"] == target,
            "Native pilot must own the prior MED assignment outside the v10 sidecar")
    item_header = tuple(next(iter(sidecar.values())))

    def item(pointer):
        row = native[pointer]
        prior_row = sidecar.get(pointer)
        if prior_row is None:
            prior = base[row["pmid"]]
            prior_row = dict.fromkeys(item_header, "")
            prior_row.update(record_pointer=row["raw_record_pointer"], item_pointer=pointer,
                             native_role=row["source_role"], pmid=row["pmid"], med_status=row["med_status"])
        else:
            require((prior_row["record_pointer"], prior_row["native_role"], prior_row["pmid"]) ==
                    (row["raw_record_pointer"], row["source_role"], row["pmid"]), "Sidecar position identity differs")
            prior = prior_row["v10_confirmed_doi"]
        require(not prior or prior in works, "Prior item DOI outside the work table")
        return [*prior_row.values(), *project_item(row, prior, pointer in sidecar, correction, target)]

    header = (*item_header, *ITEM_FIELDS)
    pilot = gzip_bytes(as_tsv(header, [item(control)]))
    if phase == "pilot":
        publish(out / "pilot-item.tsv.gz", pilot, allow_identical=True)
        return
    require((out / "pilot-item.tsv.gz").read_bytes() == pilot, "Saved one-item pilot differs")
    previous = json.loads(source("summary"))
    require(len(works) == previous["distinct_doi_keys"] and list(works) == sorted(works)
            and len(native) == previous["native_pmid_only_items"] and len(sidecar) == previous["item_table_positions"]
            and sidecar.keys() <= native.keys(), "Predecessor roster differs")
    selected = {ptr for ptr, r in native.items() if r["pmid"] == target}
    require(selected == set(fields) and len(selected) == config["positions"] and selected.isdisjoint(sidecar),
            "Incomplete target position set or different historical owner")

    # Old sidecar order comes first so projecting its members and fields restores the exact stream.
    pointers = [*sidecar, *(p for p in native if p not in sidecar)]
    item_bytes = as_tsv(header, (item(p) for p in pointers))
    items = rows_of(item_bytes)
    restored_items = as_tsv(item_header, ([r[k] for k in item_header] for r in items if r["v10_item_row_present"] == "1"))
    require(restored_items == old_item_bytes, "Failed byte-exact v10 item restoration")
    changed = {r["item_pointer"] for r in items if r["v10_effective_doi"] != r["v11_effective_doi"]}
    counts = Counter((r["v11_effective_doi"], r["native_role"]) for r in items if r["v11_effective_doi"])
    require(changed == selected and sum(counts.values()) == previous["attributed_pmid_only_items"]
            and len(items) - sum(counts.values()) == previous["unresolved_pmid_only_items"]
            and counts[old, "bibliography"] == 0 and counts[new, "bibliography"] == len(selected),
            "Effective assignment conservation failed")
    work_bytes, categories = work_table(works, counts, correction, target)
    require(restore(work_bytes, tuple(next(iter(works.values()))), works) == old_work_bytes,
            "Failed byte-exact v10 work restoration")
    require(categories["external_only"] == previous["external_only_keys"] + 1
            and categories["both"] + categories["literal_only"] == previous["literal_keys"]
            and categories["both"] + categories["external_only"] == previous["external_keys_including_literal_overlap"],
            "Work membership conservation failed")
    result = {"distinct_doi_keys": sum(categories.values()), "memberships": dict(categories),
              "external_keys_including_literal_overlap": categories["external_only"] + categories["both"],
              "native_pmid_only_items": len(items), "attributed_pmid_only_items": sum(counts.values()),
              "unresolved_pmid_only_items": len(items) - sum(counts.values()), "corrected_item_pointers": sorted(changed),
              "old_doi": old, "corrected_doi": new, "pmid": target, "correction_sha256": pin,
              "literal_control_pmid": config["literal_control_pmid"], "literal_control_pointer": literal_pointer,
              "v10_work_stream_sha256": digest(old_work_bytes), "v10_item_stream_sha256": digest(old_item_bytes),
              "v11_work_stream_sha256": digest(work_bytes), "v11_item_stream_sha256": digest(item_bytes)}
    for name, data in (("doi-lookup-v11.tsv.gz", gzip_bytes(work_bytes)),
                       ("item-attributions-v11.tsv.gz", gzip_bytes(item_bytes)),
                       ("readback.json", (json.dumps(result, indent=2, sort_keys=True) + "\n").encode())):
        publish(out / name, data, allow_identical=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run(args.root, args.out, json.loads(args.config.read_bytes()), args.phase)
