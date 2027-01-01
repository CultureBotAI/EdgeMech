"""Validate the sealed 17-key supplemental evidence against its native positions, 2026-12-13."""

import csv
import gzip
import json
from collections import Counter, defaultdict

EXACT_MED = "exact_MED_title_and_PMID_agree"
PRINTED = "exact_historical_printed_DOI_and_title_agree_resolver_conflict"
PRINTED_REDIRECT = "exact_historical_printed_DOI_and_title_agree_indexed_redirect"
REDIRECT = "historical_redirect_to_cited_indexed_work_only"
INCOMPLETE = "incomplete_literal_alternate_indexed_work_only"
COLUMNS = [
    "final_literal_evidence",
    "supplement_status",
    "supplement_med_pmid",
    "supplement_med_title_sha256",
    "supplement_printed_title_sha256",
    "alternate_doi",
    "alternate_pmid",
    "alternate_title_sha256",
    "alternate_title_agrees",
    "resolver_status",
    "resolver_target",
    "cited_work_matches_resolver_target",
    "supplement_evidence",
]


class Supplement:
    def __init__(self, paths, selected, title_hash, printed=None):
        self.positions = {}
        self.expected_keys = {}
        self.counts = Counter()
        self.records = defaultdict(set)
        self.med = defaultdict(list)
        self.printed = {
            doi: proof
            for doi, proof in (printed or {}).items()
            if selected is None or doi in selected
        }
        self.enabled = "supplement_positions" in paths
        if not self.enabled:
            if self.printed:
                raise ValueError("Printed publisher projection needs a retained redirect")
            return
        with paths["supplement_keys"].open() as stream:
            for row in csv.DictReader(stream, delimiter="\t"):
                doi = row["doi"]
                if selected is None or doi in selected:
                    if doi in self.expected_keys:
                        raise ValueError("Duplicate supplement key")
                    self.expected_keys[doi] = row
        if any(self.expected_keys.get(doi, {}).get("status") != REDIRECT for doi in self.printed):
            raise ValueError("Printed publisher projection needs its original same-work redirect")
        with paths["supplement_med"].open() as stream:
            for line in stream:
                r = json.loads(line)
                if r["doi"] in self.expected_keys:
                    self.med[r["doi"]].append(
                        (r["pmid"], title_hash(r["title"]), r["path"], r["index"])
                    )
        with gzip.open(paths["supplement_positions"], "rt", newline="") as stream:
            for r in csv.DictReader(stream, delimiter="\t"):
                if selected is not None and r["doi"] not in selected:
                    continue
                pos = (r["record_index"], r["pointer"])
                if pos in self.positions or r["doi"] not in self.expected_keys:
                    raise ValueError("Extra or duplicate supplement position")
                self.positions[pos] = r

    def key_locator(self, doi):
        locator = "supplement_keys#" + doi
        return locator + ";" + self.printed[doi].locator if doi in self.printed else locator

    def take(self, pos, row, kind):
        r = self.positions.pop(pos, None)
        if r is None:
            if self.enabled and kind == "unresolved":
                raise ValueError("Unaccounted baseline residual")
            return ["unresolved" if kind == "unresolved" else "exact_source"] + [""] * (
                len(COLUMNS) - 1
            )
        if kind != "unresolved":
            raise ValueError("Supplement overlaps an already evidenced baseline work")
        doi = row["literal_doi"]
        labels = {"doi": "literal_doi", "native_hash": "native_title_sha256"}
        for col in (
            "doi",
            "record_index",
            "bacdive_id",
            "pointer",
            "role",
            "reference_id",
            "native_pmid",
            "native_hash",
        ):
            if r[col] != row[labels.get(col, col)]:
                raise ValueError("Supplement position differs from frozen native identity")
        key = self.expected_keys[doi]
        for small, large in (
            ("status", "status"),
            ("role", "role"),
            ("reference_id", "reference_id"),
            ("med_pmid", "med_pmid"),
            ("med_title_sha256", "med_title_sha256"),
            ("printed_hash", "printed_title_sha256"),
            ("indexed_doi", "alternate_indexed_doi"),
            ("indexed_pmid", "alternate_indexed_pmid"),
            ("alternate_title_agrees", "alternate_title_agrees"),
        ):
            if r[small] != key[large]:
                raise ValueError("Supplement position and key dispositions disagree")
        status = r["status"]
        printed_hash = r["printed_hash"]
        exact = status in (EXACT_MED, PRINTED)
        if status == EXACT_MED:
            matched = [
                (path, i)
                for pmid, h, path, i in self.med[doi]
                if r["med_pmid"] == pmid == r["native_pmid"]
                and r["native_hash"] == h == r["med_title_sha256"]
            ]
            if not matched:
                raise ValueError("Supplemental MED item differs from native title or PMID")
            locator = ";".join(f"{path}#/resultList/result/{i}" for path, i in sorted(matched))
        elif status in (PRINTED, REDIRECT, INCOMPLETE):
            if (
                not r["indexed_doi"]
                or r["indexed_doi"] == doi
                or not r["indexed_pmid"]
                or r["alternate_title_agrees"] != "true"
                or r["native_hash"] != r["indexed_title_hash"]
            ):
                raise ValueError(
                    "Alternate spelling lacks distinct, title-concordant indexed evidence"
                )
            if status == PRINTED and (
                not r["printed_hash"]
                or r["printed_hash"] != r["native_hash"]
                or r["cited_work_matches_target"] != "false"
            ):
                raise ValueError(
                    "Historical printed literal lacks title evidence or its recorded conflict"
                )
            if status == REDIRECT and r["cited_work_matches_target"] != "true":
                raise ValueError("Redirect does not identify the cited alternate")
            locator = f"supplement_keys#{doi};supplement_positions#{r['pointer']}"
            if doi in self.printed:
                proof = self.printed[doi]
                proof.check_redirect(r, row["native_pmid"])
                status = PRINTED_REDIRECT
                printed_hash = proof.title_sha256
                exact = True
                locator += ";" + proof.locator
        else:
            raise ValueError(f"Unknown supplemental status: {status}")
        self.counts[doi] += 1
        self.records[doi].add(r["bacdive_id"])
        return [
            "exact_source" if exact else "alternate_only",
            status,
            r["med_pmid"],
            r["med_title_sha256"],
            printed_hash,
            r["indexed_doi"],
            r["indexed_pmid"],
            r["indexed_title_hash"],
            r["alternate_title_agrees"],
            r["resolver_status"],
            r["resolver_target"],
            r["cited_work_matches_target"],
            locator,
        ]

    def verify(self):
        if self.positions:
            raise ValueError("Extra supplement positions")
        if self.printed.keys() - self.counts.keys():
            raise ValueError("Printed publisher projection has no verified native position")
        for doi, row in self.expected_keys.items():
            if self.counts[doi] != int(row["native_positions"]) or len(self.records[doi]) != int(
                row["distinct_records"]
            ):
                raise ValueError("Supplemental position or record counts disagree")
