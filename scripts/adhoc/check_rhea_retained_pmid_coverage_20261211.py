"""Compare 13 retained reaction bibliography PMIDs with the v4 citation inventories.

EdgeMech #321, 2026-12-11. Private metadata-only output, one target control
before the joint report. Reads fixed retained bibliographic lists only.
"""

import argparse
import csv
import gzip
import io
import json
from pathlib import Path

from audit_external_doi_holdings_v4_20261211 import require
from lookup_release_bacdive_citations_20261209 import checked
from prepare_bacdive_citation_20261208 import digest, encoded, save_once

SOURCE = "remaining-ec-input-independent-verification-20261211/"
PINS = {
    SOURCE + "7611.tsv": "f2a9f4038c04ccceef87007e8b4184602000fae2e41be2360002a35c5203c53f",
    SOURCE + "7614.tsv": "7d1961b597832c9cdbca5e74c828a9e4405aff4ce21b74ea0fd2b019801f785b",
    SOURCE + "7625.tsv": "eb29be2d83200d358d1bf497017ee1070e53b515a7fe48740ddfc528c9740af9",
    "v4-external-library-audit-20261211/operator/selectors.tsv":
        "2f607d39349318600150572531f7449c59f53e51cfe6182eb44db6cb87490e58",
    "pmid-only-item-source-crosswalk-20261211/full.json.gz":
        "a6855051a09cce48cf0a259f408fdb3c71bae99f1b50647120433cd28e7817d7",
}


def lookup(uid, external, items):
    return {"pmid": uid,
            "externally_attributed_works": [r for r in external if r["pmid"] == uid],
            "native_pmid_only_items": [{k: r[k] for k in ("item_pointer", "raw_record_pointer", "source_role", "pmid")}
                                       for r in items if r["pmid"] == uid]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("pilot", "full"))
    p.add_argument("root", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    sources = {path: checked(args.root / path, pin) for path, pin in PINS.items()}
    external = list(csv.DictReader(io.StringIO(sources["v4-external-library-audit-20261211/operator/selectors.tsv"].decode()),
                                   delimiter="\t"))
    items = json.loads(gzip.decompress(sources["pmid-only-item-source-crosswalk-20261211/full.json.gz"]))["rows"]
    require(len(external) == len({(r["doi"], r["pmid"]) for r in external}) == 432
            and len(items) == len({r["item_pointer"] for r in items}) == 1827, "Different citation inventory")
    queries = []
    for n, size in ((7611, 6), (7614, 4), (7625, 3)):
        table = list(csv.reader(io.StringIO(sources[SOURCE + f"{n}.tsv"].decode()), delimiter="\t"))
        require(len(table) == size and all(len(r) == 2 and r[0].isdecimal() and r[1] == "NO_LITERAL_SAME_ITEM_DOI"
                                           for r in table), "Wrong reaction bibliography or earlier literal result")
        queries.extend((n, row[0]) for row in table)
    require(len({uid for _, uid in queries}) == 13 and queries[0] == (7611, "10623504")
            and "16529380" not in {uid for _, uid in queries}, "Target list or control differs")
    pos = lookup("16529380", external, items)
    require([r["doi"] for r in pos["externally_attributed_works"]] == ["10.1094/mpmi-19-0181"]
            and [r["item_pointer"] for r in pos["native_pmid_only_items"]] == ["/63643/Reference/1"],
            "Off-cohort positive failed")
    def target(n, uid):
        return {"original": n, "source_role": "native_reaction_bibliography", **lookup(uid, external, items)}
    first = target(*queries[0])
    args.out.mkdir(mode=0o700, exist_ok=True, parents=True)
    pilot = encoded({"inputs": PINS, "row": first, "positive_control_outside_cohort": pos})
    if args.phase == "pilot":
        save_once(args.out / "pilot.json", pilot)
        return
    require((args.out / "pilot.json").read_bytes() == pilot, "Persisted one-target pilot differs")
    rows = [target(n, uid) for n, uid in queries]
    require(rows[0] == first, "Pilot result differs")
    counts = {k: sum(len(row[k]) for row in rows) for k in ("externally_attributed_works", "native_pmid_only_items")}
    save_once(args.out / "full.json", encoded({"inputs": PINS, "pilot_sha256": digest(pilot), "rows": rows,
                                               "matched_counts": counts, "distinct_query_pmids": len(rows)}))


if __name__ == "__main__":
    main()
