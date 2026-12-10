"""Compare September GTDB assembly subclass occurrences with October for KG #1401.

2026-12-10. Stream the pinned releases, apply the September eligibility masks,
and write an aggregate JSON with a physical-row witness. No graph writes.
"""

import argparse
import hashlib
import json
import tarfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from intersect_bacdive_review_scope_20261209 import SCOPE, SCOPE_REPLAY, checked, eligibility
from prepare_bacdive_citation_20261208 import encoded, save_once

MEMBER = "merged-kg_edges.tsv"
SEPT = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
SEPT_EDGE = "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a"
ARCHIVE = "3d529dd0024843f9278ecfbfc8703413061ef9c4c7474805ecec03aa8cfdfd4c"
OCT = "20f6113edd39e29ff99787d545686411b74e3be7c9e167ea5f4b4d73249850c1"
OCT_EDGE = "89bc884207cae330185179a071707680887f67782128442fb38bbf3e1d902147"
PILOT = 16_051_213
PILOT_OLD = "0a6dbe4fe95bd71c0353e7be3e86bfb53eaf633e6c2ccb50119f80cfc84edc9e"
PILOT_NEW = "4c21c3aa41f2f3af146c2952d3486ee75b010b2ced73c7792a50194824093e83"
SOURCE = b"infores:gtdb"
ASSEMBLY = b"ncbi.assembly:"
SPECIES = b"GTDB:s__"
OLD = (b"biolink:subclass_of", b"rdfs:subClassOf")
NEW = (b"biolink:in_taxon", b"RO:0002162")


class HashReader:
    def __init__(self, source):
        self.source = source
        self.digest = hashlib.sha256()

    def read(self, size):
        data = self.source.read(size)
        self.digest.update(data)
        return data


def scan(stream, visit):
    """Hash and count the complete physical TSV used by the projection."""
    header = stream.readline()
    if header.split(b"\t", 5)[:5] != [
        b"subject",
        b"predicate",
        b"object",
        b"relation",
        b"primary_knowledge_source",
    ]:
        raise ValueError("Unexpected graph columns")
    digest = hashlib.sha256(header)
    size, ordinal = len(header), 0
    for ordinal, line in enumerate(stream, 1):
        size += len(line)
        digest.update(line)
        if line.startswith((ASSEMBLY, SPECIES)):
            subject, predicate, obj, relation, source, _ = line.split(b"\t", 5)
            if subject.startswith(ASSEMBLY) and obj.startswith(SPECIES):
                visit(ordinal, line, (subject, obj), "forward", predicate, relation, source)
            elif subject.startswith(SPECIES) and obj.startswith(ASSEMBLY):
                visit(ordinal, line, (obj, subject), "reverse", predicate, relation, source)
    return {"rows": ordinal, "bytes": size, "sha256": digest.hexdigest()}


def october(path, visit, *, scanner=scan):
    manifest, measured = None, None
    with path.open("rb") as source:
        reader = HashReader(source)
        with tarfile.open(fileobj=reader, mode="r|gz") as archive:
            for entry in archive:
                name = entry.name.removeprefix("./")
                if name not in {MEMBER, "manifest.json"}:
                    continue
                if not entry.isfile():
                    raise ValueError("Unexpected archive member type")
                with archive.extractfile(entry) as stream:
                    if name == MEMBER and measured is None:
                        measured = scanner(stream, visit)
                    elif name == "manifest.json" and manifest is None:
                        data = stream.read()
                        if hashlib.sha256(data).hexdigest() != OCT:
                            raise ValueError("Different October manifest")
                        manifest = json.loads(data)
                    else:
                        raise ValueError("Duplicate archive member")
        while reader.read(1 << 20):
            pass
        if reader.digest.hexdigest() != ARCHIVE:
            raise ValueError("Different compressed archive")
    if (
        manifest is None
        or measured is None
        or measured["sha256"] != OCT_EDGE
        or manifest["members"][MEMBER] != measured
    ):
        raise ValueError("Different October edge member")


@dataclass(slots=True)
class PairCounts:
    september: int = 0
    october_exact: int = 0
    october_old: int = 0
    october_all: int = 0


class Comparison:
    def __init__(self, mask, selected):
        self.mask = mask
        self.selected = selected
        self.pairs = defaultdict(PairCounts)
        self.excluded = 0
        self.outside = Counter()
        self.profiles = Counter()
        self.witness_pair = None
        self.witness = {"september": None, "october": []}

    def september(self, ordinal, line, pair, direction, predicate, relation, source):
        if direction != "forward" or source != SOURCE or (predicate, relation) != OLD:
            return
        if self.selected is not None and ordinal != self.selected:
            return
        if not self.mask[ordinal - 1]:
            self.excluded += 1
            return
        self.pairs[pair].september += 1
        if ordinal == (self.selected or PILOT):
            self.witness_pair = pair
            self.witness["september"] = {
                "ordinal": ordinal,
                "row_sha256": hashlib.sha256(line).hexdigest(),
                "assembly": pair[0].decode(),
                "species": pair[1].decode(),
            }

    def october(self, ordinal, line, pair, direction, predicate, relation, source):
        group = self.pairs.get(pair)
        exact = direction == "forward" and source == SOURCE and (predicate, relation) == NEW
        if group is None:
            if self.selected is None and exact:
                self.outside[pair] += 1
            return
        group.october_all += 1
        group.october_exact += exact
        group.october_old += (
            direction == "forward" and source == SOURCE and (predicate, relation) == OLD
        )
        profile = (direction, source.decode(), predicate.decode(), relation.decode())
        self.profiles[profile] += 1
        if pair == self.witness_pair:
            self.witness["october"].append(
                {
                    "ordinal": ordinal,
                    "row_sha256": hashlib.sha256(line).hexdigest(),
                    "direction": direction,
                    "source": profile[1],
                    "predicate": profile[2],
                    "relation": profile[3],
                }
            )

    def report(self):
        if self.witness["september"] is None:
            raise ValueError("Selected witness is outside the eligible September cohort")
        exact, all_rows, original = Counter(), Counter(), Counter()
        totals = Counter(
            dict.fromkeys(
                (
                    "october_exact_rows_on_cohort_pairs",
                    "originals_with_persisting_old_assertion",
                    "originals_with_nonmatching_october_assertions",
                    "originals_one_to_one_no_extras",
                ),
                0,
            )
        )
        for group in self.pairs.values():
            original[group.september] += 1
            exact[group.october_exact] += group.september
            all_rows[group.october_all] += group.september
            totals["october_exact_rows_on_cohort_pairs"] += group.october_exact
            if group.october_old:
                totals["originals_with_persisting_old_assertion"] += group.september
            if group.october_all > group.october_exact:
                totals["originals_with_nonmatching_october_assertions"] += group.september
            if group.september == group.october_exact == group.october_all == 1:
                totals["originals_one_to_one_no_extras"] += 1
        assemblies = {pair[0] for pair in self.pairs}
        return {
            "eligible_september_originals": sum(exact.values()),
            "distinct_original_pairs": len(self.pairs),
            "excluded_september_family_rows": self.excluded,
            "september_pairs_by_multiplicity": dict(original),
            "originals_by_exact_october_count": dict(exact),
            "originals_by_any_october_count": dict(all_rows),
            **totals,
            "october_profiles_on_cohort_pairs": [
                dict(direction=d, source=s, predicate=p, relation=r, physical_rows=n)
                for (d, s, p, r), n in sorted(self.profiles.items())
            ],
            "outside_cohort_october_forward_exact": None
            if self.selected is not None
            else {
                "rows": self.outside.total(),
                "pairs": len(self.outside),
                "rows_on_original_assemblies": sum(
                    n for (a, _), n in self.outside.items() if a in assemblies
                ),
            },
            "witness": self.witness,
        }


def run(args):
    manifest = json.loads(checked(args.release / "manifest.json", SEPT))
    mask, first, last, scope = eligibility(args.scope, None)
    if (scope["release_manifest_sha256"], scope["edge_member_sha256"], first, last) != (
        SEPT,
        SEPT_EDGE,
        1,
        17_637_435,
    ):
        raise ValueError("Unexpected September eligibility scope")
    comparison = Comparison(mask, args.ordinal)
    with (args.release / MEMBER).open("rb") as stream:
        measured = scan(stream, comparison.september)
    if measured["sha256"] != SEPT_EDGE or measured != manifest["members"][MEMBER]:
        raise ValueError("Different September edge member")
    if comparison.witness["september"] is None:
        raise ValueError("Original is absent or outside the eligible family")
    october(args.october, comparison.october)
    summary = comparison.report()
    if args.ordinal in (None, PILOT):
        witness = summary["witness"]
        if witness["september"]["row_sha256"] != PILOT_OLD or PILOT_NEW not in [
            r["row_sha256"] for r in witness["october"]
        ]:
            raise ValueError("S-877 physical control differs")
    return {
        "format": "edgemech-gtdb-assembly-relation-comparison/v1",
        "selected_ordinal": args.ordinal,
        "september_manifest_sha256": SEPT,
        "september_edge_sha256": SEPT_EDGE,
        "september_scope_sha256": SCOPE,
        "september_scope_replay_sha256": SCOPE_REPLAY,
        "october_archive_sha256": ARCHIVE,
        "october_manifest_sha256": OCT,
        "october_edge_sha256": OCT_EDGE,
        "comparison": summary,
        "new_scientific_credit": 0,
        "new_calibration_credit": 0,
        "new_production_credit": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("release", "scope", "october", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--ordinal", type=int)
    mode.add_argument("--full", action="store_true")
    args = parser.parse_args()
    data = encoded(run(args))
    save_once(args.out, data)
    if args.out.read_bytes() != data:
        raise ValueError("Persisted comparison differs")
    print(hashlib.sha256(data).hexdigest(), args.out)
