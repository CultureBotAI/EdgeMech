"""Compare direct authored DOI bindings with the same release row's publications cell.

2026-12-11. Replay the archived 735/244 index for its 139 authored originals with
direct bindings. Inputs are content-pinned local artifacts. Outputs are private
bibliographic JSON. Reopen the persisted one-case pilot before running the cohort.
"""

import argparse
import gzip
import json
import os
import re
from collections import Counter, defaultdict
from pathlib import Path

from append_task104_citation_indexes_20261211 import read_tsv, require
from join_task103_citation_reports_727_20261211 import (
    PMID,
    checked,
    digest,
    doi_literals,
    encoded,
    open_lookup,
    publish,
    triple,
    verified_release_fields,
)

INDEX = "task112-citation-attachment-244-20261211"
SEAL = "f402db5acc881b422ef1f6ac19e7572cc1c7e44680e31a7f361b931b00695d5e"
PORTABLE = "portable-bacdive-doi-731-1100-20261211/literal-doi-holdings.tsv.gz"
PORTABLE_SHA = "b3aaec9e2cc1eaace5fb0aa16726308f7d6f0ea5b4de495e716a3d00ea408832"
RECORD_URL = re.compile(r"https?://bacdive\.dsmz\.de/strain/[1-9][0-9]*/?", re.I)
DOI_PREFIXES = {
    "",
    "doi:",
    "https://doi.org/",
    "http://doi.org/",
    "https://dx.doi.org/",
    "http://dx.doi.org/",
}


def citations(cell):
    doi_entries = [
        dict(kind="doi", key=key, literal=token, span=[start, end])
        for token, start, end, key in doi_literals(cell)
    ]
    pmid_entries = [
        dict(kind="pmid", key=m[1], literal=m[0], span=list(m.span())) for m in PMID.finditer(cell)
    ]
    return [dict(field="publications", **e) for e in doi_entries + pmid_entries]


def disposition(raw, work, released, aliases):
    if raw in released:
        return "same_literal_doi"
    if any(aliases.get(key, key) == work for key in released):
        return "documented_work_doi_only"
    return "no_matching_publication_doi"


def other_token(token):
    if RECORD_URL.fullmatch(token) or PMID.fullmatch(
        re.sub(r"(?i)^https?://", "", token).rstrip("/")
    ):
        return False
    return not any(
        token[:start].casefold() in DOI_PREFIXES and end == len(token)
        for _, start, end, _ in doi_literals(token)
    )


def fraction_groups(rows, grouping, matches):
    groups = defaultdict(list)
    for row in rows:
        groups[row[grouping]].append(row["disposition"] in matches)
    return dict(
        Counter(
            "all" if all(flags) else "some" if any(flags) else "none" for flags in groups.values()
        )
    )


def verified_control_first(physical_groups, number, expected_doi, saved_pilot):
    """Verify the saved pilot before consuming additional physical rows."""
    (control,) = next(physical_groups)
    require(
        control["ordinal"] == number
        and control["field_key"] == control["work_key"] == expected_doi
        and control["release_dois"] == [expected_doi]
        and control["disposition"] == "same_literal_doi",
        "Known positive control differs",
    )
    pilot = dict(index_seal=SEAL, portable_sha256=PORTABLE_SHA, rows=[control])
    if saved_pilot is None:
        return pilot, [control]
    require(saved_pilot == encoded(pilot), "Persisted pilot differs")
    rows = [control]
    for group in physical_groups:
        rows.extend(group)
    rows.sort(key=lambda row: (row["ordinal"], row["field_key"], row["work_key"]))
    return pilot, rows


def binding_groups(reader, ordinals, authored, by_ordinal, aliases):
    for n in ordinals:
        original = authored[n]
        fields = verified_release_fields(reader, triple(original))
        cell = fields["publications"]
        ids = citations(cell)
        require(
            original["primary_knowledge_source"] == fields["primary_knowledge_source"]
            and ids
            == [e for e in original["release_literal_identifiers"] if e["field"] == "publications"],
            f"Archived physical cell or sealed citation projection differs at {n}",
        )
        released = sorted({e["key"] for e in ids if e["kind"] == "doi"})
        tokens = [token.strip() for token in cell.split("|") if token.strip()]
        urls = sum(bool(RECORD_URL.fullmatch(token)) for token in tokens)
        other = sum(other_token(t) for t in tokens)
        yield [
            dict(
                ordinal=n,
                occurrence_id=original["occurrence_id"],
                row_sha256=original["row_sha256"],
                publications_sha256=digest(cell.encode()),
                field_key=raw,
                work_key=work,
                release_dois=released,
                release_pmids=sorted({e["key"] for e in ids if e["kind"] == "pmid"}),
                record_url_tokens=urls,
                other_tokens=other,
                disposition=disposition(raw, work, released, aliases),
            )
            for raw, work in sorted(by_ordinal[n])
        ]


def run(args):
    control_rows = read_tsv(checked(args.control_table, args.control_sha256))
    (positive,) = [row for row in control_rows if int(row["ordinal"]) == args.control_ordinal]
    expected_doi = positive["typed_field_doi"]
    require(
        expected_doi == positive["released_publications_doi"]
        and [k for _, _, _, k in doi_literals(expected_doi)] == [expected_doi],
        "Earlier source does not record one shared DOI",
    )
    saved_pilot = args.verified_pilot.read_bytes() if args.verified_pilot else None
    folder = args.root / INDEX
    pins = {
        name: sha
        for sha, name in (
            s.split("  ", 1) for s in checked(folder / "HANDOFF.sha256", SEAL).decode().splitlines()
        )
    }
    index = json.loads(checked(folder / "index-735.json", pins["index-735.json"]))
    authored = {
        r["ordinal"]: r
        for r in index["originals"]
        if r["census_role"] in {"authored", "authored_and_historical"}
    }
    require(len(index["originals"]) == 735 and len(authored) == 244, "Enrolled index differs")
    bindings = [
        line.split("\t")
        for line in checked(folder / "case-to-work.tsv", pins["case-to-work.tsv"])
        .decode()
        .splitlines()
    ]
    counts = dict(
        direct_originals=len({n for n, _, _ in bindings}),
        field_bindings=len(bindings),
        literal_doi_keys=len({k for _, k, _ in bindings}),
        acquisition_works=len({v for _, _, v in bindings}),
    )
    require(
        counts == {k: int(v) for k, v in index["direct_field_counts"].items()}
        and all(int(n) in authored for n, _, _ in bindings)
        and len({tuple(r) for r in bindings}) == len(bindings),
        "Direct binding cohort differs",
    )
    portable = read_tsv(gzip.decompress(checked(args.root / PORTABLE, PORTABLE_SHA)))
    aliases = {
        r["literal_doi"]: r["evidence_work_doi"]
        for r in portable
        if r["work_key_basis"] == "documented_alias"
    }
    require(
        len(aliases) == 4 and all(aliases.get(k, k) == v for _, k, v in bindings),
        "Direct work or documented alias differs",
    )
    by_ordinal = defaultdict(list)
    for n, raw, work in bindings:
        by_ordinal[int(n)].append((raw, work))
    require(args.control_ordinal in by_ordinal, "Control has no direct binding")
    ordinals = [args.control_ordinal, *sorted(by_ordinal.keys() - {args.control_ordinal})]
    with open_lookup(
        args.census,
        args.root / "selected-review-scope-v1",
        args.root / "doi-full.sqlite",
        args.root / "doi-full-readback-v2.json",
    ) as reader:
        physical_rows = binding_groups(reader, ordinals, authored, by_ordinal, aliases)
        pilot, rows = verified_control_first(
            physical_rows, args.control_ordinal, expected_doi, saved_pilot
        )
    if args.pilot:
        result = pilot
    else:
        work_matches = {"same_literal_doi", "documented_work_doi_only"}
        result = dict(
            index_seal=SEAL,
            portable_sha256=PORTABLE_SHA,
            verified_pilot_sha256=digest(encoded(pilot)),
            direct_counts=counts,
            binding_classes=Counter(r["disposition"] for r in rows),
            literal_key_coverage=fraction_groups(rows, "field_key", {"same_literal_doi"}),
            work_coverage=fraction_groups(rows, "work_key", work_matches),
            original_work_coverage=fraction_groups(rows, "ordinal", work_matches),
            rows=rows,
        )
    publish(args.out, encoded(result), allow_identical=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("root", "census", "out", "control-table"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--control-sha256", required=True)
    parser.add_argument("--control-ordinal", type=int, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    os.umask(0o077)
    run(parser.parse_args())
