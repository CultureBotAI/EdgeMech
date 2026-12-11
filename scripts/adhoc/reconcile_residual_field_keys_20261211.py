"""Compare 63 literal non-dataset DOI keys to newer retained field-reference vectors.

Consumes private #881, #882, #888, #891, #893 and #896 reports and the dated
non-dataset text inventory. The finite product keeps source roles, alternative
parents and observed text separate. December 11, 2026.
"""
import argparse
import gzip
import json
from collections import Counter
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, require

PINS = {
    "scope": ("bacdive-eleven-roster-partition-20261211/unmapped-nondataset-raw-fields.txt",
              "afab4be3d760f1da57b243f09ff1b67a0aa0d8d6de7de406b1371535522d2686"),
    "raw_roles": ("residual-doi-administrative-fields-20261211/verified/residual-full.json",
                  "9686a9b77b5c36a83c8681d40371050a3f291fd8dfefe99117442fd6ce112317"),
    "variable": ("bacdive-variable-gram-field-references-20261211/verified-889/full.json.gz",
                 "74a54662c8ed9cae4a30ff6d81652e5703d4d96ad512f06413ee3b7d29e84643"),
    "signed": ("bacdive-signed-utilization-field-sources-20261211/key-union.json",
               "65d047a7803975df56ae6756748823057e05e998db8c26ad8e8b60f20d27ac59"),
    "fermentation": ("bacdive-fermentation-citation-sources-20261211/verified/key-union.json",
                     "ac5b799eb8168927f22f9082df255e569941d09978d7afa0118013645f65d7d7"),
    "next": ("bacdive-2000027-source-references-20261211/verified/key-union.json",
             "b2f336c9cf0cc86904e44ff28ccc090067164c5ccb18798139f4147a84bde80c"),
    "verification": ("bacdive-2000027-source-references-20261211/verified/verification.json",
                     "dcd08f828fd92a5b14ce050b56c5f9d68751579ded394a6d6a778f405a703f05"),
    "unmeasured": ("non-dataset-abstract-coverage-20261211/two-without-article-abstract-or-correction-text.txt",
                   "8fb9ee9c9a4ba17bc363927eb445e6a3f0bc799d9d859a1e8ee35a99bf9add05"),
    "prior44": ("non-dataset-abstract-coverage-20261211/prior-44.txt",
                "c35265f79b0d0448618e3fd83ef12b0266b104190dcf1c05a2d3da3a48fc238d"),
    "two": ("non-dataset-abstract-coverage-20261211/two-after-44.txt",
            "777186b4f911b1d3dc56b6a0871f8b1def7bd2d52c9c6823bb6cdc4abec8e90f"),
    "five": ("non-dataset-abstract-coverage-20261211/five-after-42.txt",
             "ec35d9c144a32ab77d8b939929e9b18fc4d1581e6f634e65b2b9a2db4571299a"),
    "openalex": ("non-dataset-abstract-coverage-20261211/openalex-34.txt",
                 "cfe169c33b592b1fc12839f68ca2eff89fdcde57604b4a72a9c8faee0cfa37e5"),
    "text_readback": ("non-dataset-abstract-coverage-20261211/READBACK.md",
                      "79b237da833572bd324ffc95d4a1d9efa99bac74ee0a1f18e5e212045163a40e"),
}
PILOT = "10.1099/00207713-34-1-31"


def strength(direct, common, possible):
    require(not (direct or common) or possible, "Qualified key missing from possible set")
    if direct:
        return "direct_or_single"
    if common:
        return "common_to_all_alternatives"
    return "alternative_only" if possible else "outside_measured_families"


def compare(root, single):
    inputs = {}
    for label, (name, pin) in PINS.items():
        data = checked_file(root / name, pin)
        if name.endswith(".gz"):
            data = gzip.decompress(data)
        inputs[label] = json.loads(data) if ".json" in name else data.decode().splitlines()
    scope = inputs["scope"]
    raw_rows = inputs["raw_roles"]["rows"]
    raw = {r["literal_key"]: r for r in raw_rows}
    require(len(scope) == len(set(scope)) == len(raw_rows) == len(raw) == 63 and set(scope) == set(raw),
            "Historical 63-key enrollment differs")
    variable = inputs["variable"]["rows"]
    require(len(variable) == 119 and inputs["signed"]["new_family_keys"]["common_to_multiple"] == 0,
            "Earlier source extent differs")
    signed = inputs["signed"]["key_comparison"]["eleven"]
    counts = inputs["verification"]["counts"]
    require(counts["originals"] == 163942 and counts["unresolved_finalization"] == 1
            and inputs["verification"]["verification"]["by_class"]["unresolved_finalization"]["with_typed_doi"] == 0,
            "Physical hold extent differs")
    text_sets = {k: set(inputs[k]) for k in ("two", "five", "openalex", "unmeasured")}
    fish = set(inputs["prior44"]).difference(*text_sets.values())
    require(len(fish) == 1 and len(inputs["unmeasured"]) == 2 and len(set(inputs["prior44"])) == 44
            and sum(map(len, text_sets.values())) == 43, "Dated non-dataset source partition differs")
    text_sets["fish_secondary_abstract"] = fish
    rows = {}
    for key in [PILOT] if single else scope:
        history = raw[key]
        require(history["family_status"] == "unmapped" and history["raw_mentions"].get("unique_field_link", 0) > 0,
                "Expected original raw-field scope")
        family = {}
        cases = [r for r in variable if key in r["doi_possible"]]
        family["variable119"] = strength(any(r["field_extent"] == "single_field" for r in cases),
                                         any(key in r["doi_common"] for r in cases), bool(cases))
        # These two increments suffice because each enrolled key was absent from all eleven families.
        family["signed891"] = strength(key in signed["qualified_added"], False, key in signed["any_added"])
        for label, source in (("fermentation893", "fermentation"), ("source896", "next")):
            hit = inputs[source]["key_incidence"].get(key, {})
            family[label] = strength(hit.get("direct_or_single"), hit.get("common_to_multiple"), hit.get("any_possible"))
        qualified = "direct_or_single" in family.values()
        common = "common_to_all_alternatives" in family.values()
        possible = any(v != "outside_measured_families" for v in family.values())
        text_role = next((role for role, keys in text_sets.items() if key in keys), "earlier_observed_text")
        rows[key] = dict(family=family, status=strength(qualified, common, possible),
                         text_evidence_group=text_role, measured_text=text_role != "unmeasured",
                         historical_raw_mentions=history["raw_mentions"], owner_link_counts=history["owner_link_counts"])
    if single:
        require(rows[PILOT]["status"] == "direct_or_single" and rows[PILOT]["text_evidence_group"] == "five",
                "Real control must recover its enrolled direct field and later publisher evidence")
    return dict(inputs={name: pin for name, pin in PINS.values()}, rows=rows,
                status_counts=dict(Counter(r["status"] for r in rows.values())),
                text_by_status={status: dict(Counter("observed" if r["measured_text"] else "unmeasured"
                                                     for r in rows.values() if r["status"] == status))
                                for status in sorted({r["status"] for r in rows.values()})},
                excluded_dataset_keys=46260, historical_field_cohort=63,
                physical_896_unresolved_finalization=1, scientific_reviews_added=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()
    args.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    pilot = compare(args.root, True)
    control = encode(pilot)
    path = args.out / "pilot.json"
    if not args.full:
        publish(path, control, allow_identical=True)
        return
    require(protected(path) == control, "Saved pilot differs")
    result = compare(args.root, False)
    require(result["rows"][PILOT] == pilot["rows"][PILOT], "Population differs from enrolled control")
    publish(args.out / "full.json", encode(result), allow_identical=True)


if __name__ == "__main__":
    main()
