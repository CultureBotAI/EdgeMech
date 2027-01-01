"""Compare frozen v10 PMIDs to retained same-publication fields, EdgeMech #321, 2026-12-12.

Input directories hold the DOI workspace, September LPSN API cache, September MED
metadata (MANIFEST in its parent), and December MED metadata. Run pilot before full.
Only identifiers, source pointers, input digests and coverage are written locally.
"""

import argparse
import csv
import io
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from prepare_bacdive_citation_20261208 import digest, save_once
from verify_bacdive_citation_sidecars_20261208 import require

DOI_PREFIX = re.compile(r"(?<![a-zA-Z0-9])10\.[0-9]{4,9}/")

ROSTER = (
    "v10-unresolved-position-source-partition-20261212/positions.tsv",
    "bab2215a34108fc5ce92ba1561e3fc7e286a58e0bcb1ec13d3ba01896e5c90bf",
)
LEDGER = (
    "lpsn-complete-cache-mentions-20261210/source-records.json",
    "7e8f7f122a0daaf61f088bc6f6bbe40eb680f826ff4f249e79e8c0f71af365d4",
)
PREVIOUS = (
    "v10-lpsn-publication-pmid-residual-20261212/verified/target-source-fields.jsonl",
    "d3fc3298ab2d0cbfa24542e742bb2c49b9a446ea80435da4ff39ac099376ec80",
)
SEPTEMBER = "84ab3d525e78e5e0b921f2734403fe55498dc542ef1236dce1cfb020dcbac816"
DECEMBER = "57b9bc30072e1ff30610b8c21797287471dc97914f7355d36d82b82f6b3abe39"
TARGET_SOURCE = "0edbd22efdbc25ff4f6a1ec197a4241f3bf64bb5c5607c051097f4f468d7bb1f"
MED_CONTROLS = (
    (
        "R001",
        "58a4ac9d88eda6d785e78903ce6ed45fdb73b201baccbac97d2f48bc59169b9c",
        "1ab85cdb0ca036ddc6659a77d8cc1e456b586e0baf70663b8a7d0b0d4cf5d425",
        "11192736",
        "10.1007/0-306-46828-x_3",
    ),
    (
        "ref01",
        "6f47c29b0c62293b2ad583b6ea9192f636ecb21547a2eb8eeeb2b4049b686316",
        "88e5b04e9cb5f91aa939c9928706855840a69aea66562356937954dd1463e713",
        "33093661",
        "10.1038/s41579-020-00458-8",
    ),
)


def checked(path, pin):
    data = path.read_bytes()
    require(digest(data) == pin, f"Different source bytes at {path.name}")
    return data


def encode(data):
    return (json.dumps(data, separators=(",", ":"), sort_keys=True) + "\n").encode()


def source_fields(obj):
    """Use the two properties on this publication only. Validation lists are separate works."""
    pmid = obj.get("publication_pmid")
    return (None if pmid is None else str(pmid), obj.get("publication_doi"))


def med_entries(payload):
    for index, hit in enumerate(payload["resultList"].get("result", [])):
        pmid = hit.get("pmid")
        if hit["source"] == "MED" and pmid and pmid == hit["id"]:
            yield index, pmid, hit.get("doi")


def pilot(args, targets):
    native = json.loads(checked(args.lpsn / "781049.json", TARGET_SOURCE))
    outer = source_fields(native)
    inner = source_fields(native["emendations"][0])
    require(
        native["id"] == 781049
        and outer == ("15880090", None)
        and inner == ("32373076", "10.3389/fmicb.2020.00468"),
        "Control roles differ",
    )
    require(len(targets[outer[0]]) == 2, "Control native positions differ")
    controls = []
    for folder, separator, (name, epin, cpin, pmid, doi) in zip(
        (args.september, args.december), ("-", "_"), MED_CONTROLS, strict=True
    ):
        epub = json.loads(checked(folder / f"{name}{separator}europepmc.json", epin))
        cross = json.loads(checked(folder / f"{name}{separator}crossref.json", cpin))
        require(
            list(med_entries(epub)) == [(0, pmid, doi)] and cross["message"]["DOI"].lower() == doi,
            "Positive MED/registration identity differs",
        )
        controls.append(dict(pmid=pmid, doi=doi, med_sha256=epin, crossref_sha256=cpin))
    return dict(
        target=outer,
        target_item_pointers=targets[outer[0]],
        record=781049,
        source_sha256=TARGET_SOURCE,
        emendation_zero=inner,
        med_controls=controls,
    )


def compare(args, targets, control):
    previous = {
        (str(r["id"]), str(r["publication_pmid"]))
        for r in map(json.loads, checked(args.root / PREVIOUS[0], PREVIOUS[1]).splitlines())
    }
    sources = {
        r["record_no"]: r
        for r in json.loads(checked(args.root / LEDGER[0], LEDGER[1]))
        if r["state"] == "present"
    }
    require({p.stem for p in args.lpsn.glob("*.json")} == sources.keys(), "LPSN inventory differs")
    hits = {
        p: dict(native_items=items, top_level=[], emendation=[], med=[])
        for p, items in targets.items()
    }
    counts = Counter()
    paired_emendations = set()
    prior_seen = set()
    for rid, entry in sorted(sources.items()):
        doc = json.loads(checked(args.lpsn / f"{rid}.json", entry["sha256"]))
        require(str(doc["id"]) == rid, "Raw LPSN identifier differs")
        pmid, doi = source_fields(doc)
        if pmid in hits:
            is_prior = (rid, pmid) in previous
            if is_prior:
                prior_seen.add((rid, pmid))
            hits[pmid]["top_level"].append(
                dict(
                    record=rid,
                    sha256=entry["sha256"],
                    doi=doi,
                    prior=is_prior,
                    citation_has_doi_prefix=bool(
                        DOI_PREFIX.search(doc.get("publication_text") or "")
                    ),
                )
            )
        for index, sub in enumerate(doc.get("emendations") or []):
            pmid, doi = source_fields(sub)
            counts["nested"] += 1
            counts["nested_with_pmid"] += pmid is not None
            if pmid and doi:
                counts["nested_with_both"] += 1
                paired_emendations.add(pmid)
            if pmid in hits:
                hits[pmid]["emendation"].append(
                    dict(record=rid, index=index, sha256=entry["sha256"], doi=doi)
                )
    require(prior_seen == previous, "Earlier LPSN identities were not recovered")
    sman = json.loads(checked(args.september.parent / "MANIFEST.json", SEPTEMBER))
    expected = {
        Path(f["path"]).name: f["sha256"]
        for f in sman["files"]
        if Path(f["path"]).parent == Path("metadata") and f["path"].endswith("europepmc.json")
    }
    require(
        {p.name for p in args.september.glob("*europepmc.json")} == expected.keys(),
        "September inventory differs",
    )
    dec_rows, med_pmids, med_pairs = [], set(), set()
    for stamp, folder in (("september", args.september), ("december", args.december)):
        for path in sorted(folder.glob("*europepmc.json")):
            data = checked(path, expected[path.name]) if stamp == "september" else path.read_bytes()
            pin = digest(data)
            if stamp == "december":
                dec_rows.append(f"{pin}  {path.name}\n")
            counts[stamp + "_files"] += 1
            for idx, pmid, doi in med_entries(json.loads(data)):
                counts["med_rows"] += 1
                med_pmids.add(pmid)
                if doi:
                    med_pairs.add((pmid, doi))
                if pmid in hits:
                    hits[pmid]["med"].append(
                        dict(bundle=stamp, file=path.name, result_index=idx, doi=doi, sha256=pin)
                    )
    require(digest("".join(dec_rows).encode()) == DECEMBER, "December inventory differs")
    return dict(
        control=control,
        by_pmid=hits,
        counts=dict(
            counts,
            lpsn_files=len(sources),
            nested_paired_pmids=len(paired_emendations),
            distinct_med_pmids=len(med_pmids),
            distinct_med_pairs=len(med_pairs),
        ),
        source_pins=dict(
            roster=ROSTER[1],
            lpsn=LEDGER[1],
            previous=PREVIOUS[1],
            september=SEPTEMBER,
            december=DECEMBER,
        ),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    for name in ("root", "lpsn", "september", "december", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    targets = defaultdict(list)
    for row in csv.DictReader(
        io.StringIO(checked(args.root / ROSTER[0], ROSTER[1]).decode()), delimiter="\t"
    ):
        targets[row["pmid"]].append(row["item_pointer"])
    control = pilot(args, targets)
    saved = args.out / "pilot.json"
    if args.phase == "pilot":
        save_once(saved, encode(control))
    else:
        require(saved.read_bytes() == encode(control), "Saved pilot differs before full comparison")
        save_once(args.out / "full.json", encode(compare(args, targets, control)))


if __name__ == "__main__":
    main()
