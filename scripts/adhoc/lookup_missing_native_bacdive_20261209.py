"""Find independent identity evidence for the ten missing MicrobeDecoder BacDive IDs.

2026-12-09, follow-up to #465. Inputs are the pinned September source/GTDB ledgers,
original CSV, release lookup and BacDive JSON. Save private record candidates and
typed bibliography only for uniquely corroborated owners. No scientific scoring.
"""

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from assign_verified_assembly_deposit_citations_20261209 import GTDB_FULL, release_source
from check_microbedecoder_assembly_bacdive_20261209 import raw_pointer
from corroborate_residual_gtdb_strain_identifiers_20261209 import INPUTS, bound_native, tokens
from inventory_assembly_bacdive_citations_20261209 import record_witness
from lookup_release_bacdive_citations_20261209 import checked, open_lookup
from prepare_bacdive_citation_20261208 import digest, encoded
from supplement_assembly_citation_routes_20261209 import save_verified_private
from verify_assembly_citation_correction_20261209 import index, require
from verify_bacdive_citation_sidecars_20261208 import (
    RAW_SHA,
    iter_records,
    nested_entries,
    raw_accessions,
)

CANARY = 8111288
POSITIVE = 7800592
CANARY_PROOF = "140c359d479a3b838060578d6e438b36e2e90f352e68e23da72d0d49a2df4dd3"
SEQUENCE_ID = re.compile(
    r"(?<![A-Za-z0-9_])(?:GC[AF]_[0-9]{9}(?:\.[0-9]+)?|SAM[NED][A-Z]*[0-9]+)(?![A-Za-z0-9_]|\.[0-9])"
)
CONFIRMED = "independent_corroborated_record"


def near(token):
    # Detection only. A folded or punctuation variant can never establish an owner.
    return re.sub(r"[\s_.\-]", "", token).casefold()


def sequence_identifiers(value, path):
    if isinstance(value, dict):
        for key, child in value.items():
            yield from sequence_identifiers(
                child, path + "/" + key.replace("~", "~0").replace("/", "~1")
            )
    elif isinstance(value, list):
        for n, child in enumerate(value):
            yield from sequence_identifiers(child, f"{path}/{n}")
    elif isinstance(value, str):
        for match in SEQUENCE_ID.finditer(value):
            yield ("sequence", path, match[0], match.span())


def raw_identity(raw, i):
    fields = []
    for ptr, value, _ in raw_accessions(raw, i):
        fields.extend(("deposit", ptr, tok, None) for tok in sorted(tokens(value, ",")))
    number = raw["General"].get("DSM-Number")
    if str(number).isdecimal():
        # Keep the original number independently of External links.
        fields.append(("dsm_number", f"/{i}/General/DSM-Number", str(number), None))
    for ptr, entry in nested_entries(raw, "Name and taxonomic classification", f"/{i}"):
        fields.extend(
            ("designation", ptr + "/strain designation", tok, None)
            for tok in sorted(tokens(entry.get("strain designation"), ","))
        )
        for path, obj in [(ptr, entry), *nested_entries(entry, "LPSN", ptr)]:
            if isinstance(obj.get("species"), str):
                fields.append(("species", path + "/species", obj["species"], None))
    fields.extend(
        sequence_identifiers(raw.get("Sequence information"), f"/{i}/Sequence information")
    )
    return fields


def field_key(field):
    kind, _, value, _ = field
    return "DSM " + value if kind == "dsm_number" else value


def search_key(field):
    # Alternate versions remain an inspectable candidate, without counting as a literal match.
    key = field_key(field)
    if field[0] == "sequence":
        key = key.partition(".")[0]
    return near(key)


def record_target(row, gt):
    keys = (
        "ordinal",
        "occurrence_id",
        "row_sha256",
        "native_row",
        "native_lpsn",
        "released_lpsn",
        "native_strain_cell",
    )
    require(
        all(row[k] == gt[k] for k in keys)
        and row["native_bacdive_id"] == gt["reported_bacdive_id"] == "NA"
        and not row["raw_record_candidates"]
        and not row["held_in_join_policy"],
        "Source bindings differ",
    )
    require(
        gt["release_metadata_hits"] == gt["native_metadata_hits"]
        and row["assembly"] == gt["release_assembly"],
        "Versioned assembly binding differs",
    )
    (meta,) = gt["release_metadata_hits"]
    source_type = row["gss_rows"][row["native_lpsn"]]
    source_tokens = tokens(row["native_strain_cell"], ";") & tokens(
        source_type["nomenclatural_type"], ";"
    )
    strain = meta["ncbi_strain_identifiers"]
    require(
        meta["accession"] == row["native_assembly_cell"] == "RS_" + row["assembly"]
        and strain in source_tokens,
        "Assembly strain outside native GSS type",
    )
    names = {" ".join((x["genus_name"], x["sp_epithet"])) for x in row["gss_rows"].values()}
    seq = {row["assembly"], meta["ncbi_genbank_assembly_accession"], meta["ncbi_biosample"]}
    wanted = source_tokens | names | seq | {s.split(".")[0] for s in seq}
    return dict(
        source_tokens=source_tokens,
        names=names,
        seq=seq,
        strain=strain,
        meta=meta,
        wanted=wanted,
        native_name=source_type["genus_name"] + " " + source_type["sp_epithet"],
    )


def candidate(target, fields, raw_index, bacdive_id):
    groups = defaultdict(set)
    matches = []
    for field in fields:
        kind, ptr, literal, span = field
        token = field_key(field)
        if kind == "species":
            exact = token in target["names"]
        elif kind == "sequence":
            exact = token in target["seq"]
        else:
            exact = token in target["source_tokens"]
        if not exact and search_key(field) not in target["folded"]:
            continue
        groups[kind if exact else "spelling_candidate"].add(token)
        matches.append(dict(kind=kind, pointer=ptr, literal=literal, span=span, exact=exact))
    if not matches:
        return None
    ids = groups["deposit"] | groups["dsm_number"]
    seq = groups["sequence"]
    strain = target["strain"]
    same_name = bool(groups["species"])
    designation = groups["designation"]
    same_strain = strain in designation | ids
    expected = defaultdict(set)
    for token in target["source_tokens"]:
        namespace, space, _ = token.partition(" ")
        if space:
            expected[namespace].add(token)
    collision = set()
    for field in fields:
        if field[0] in {"dsm_number", "deposit"}:
            token = field_key(field)
            namespace = token.partition(" ")[0]
            if namespace in expected and token not in expected[namespace]:
                collision.add(token)
    namespaces = sorted({t.partition(" ")[0] for t in groups["deposit"] if " " in t})
    native_name_match = target["native_name"] in groups["species"]
    partial_id = any(
        not m["exact"] and m["kind"] in {"deposit", "dsm_number", "sequence"} for m in matches
    )
    independent_anchor = bool(ids or seq)
    plausible = bool(independent_anchor or partial_id or (same_strain and same_name))
    qualified = bool(native_name_match and not collision and same_strain and len(namespaces) >= 2)
    return dict(
        raw_index=raw_index,
        bacdive_id=bacdive_id,
        matches=matches,
        raw_id_pointer=f"/{raw_index}/General/BacDive-ID",
        same_gss_name=same_name,
        exact_native_species=native_name_match,
        exact_gtdb_strain=same_strain,
        exact_deposit_namespaces=namespaces,
        conflicting_raw_deposits=sorted(collision),
        independent_anchor=independent_anchor,
        plausible=plausible,
        qualified=qualified,
    )


def disposition(candidates):
    plausible = [c for c in candidates if c["plausible"]]
    if len(plausible) > 1:
        return "multiple_plausible_records", None
    if plausible:
        one = plausible[0]
        return (CONFIRMED, one) if one["qualified"] else ("insufficient_identity_evidence", None)
    return "no_corroborated_raw_record", None


def select_phase(rows, phase, ordinal):
    if phase == "full":
        require(ordinal is None, "Full phase always includes all ten occurrences")
        return rows
    chosen = CANARY if ordinal is None else ordinal
    require(phase == "canary" and chosen in (CANARY, POSITIVE), "Unknown canary")
    return [index(rows, "ordinal")[chosen]]


def check_positive(owner, bibliography):
    require(owner and bibliography, "Positive control lacks a verified owner or bibliography")
    require(
        (owner["raw_index"], owner["bacdive_id"]) == (55411, 132494)
        and (bibliography["raw_index"], bibliography["bacdive_id"]) == (55411, 132494)
        and Counter(m["role"] for m in bibliography["typed_mentions"])
        == {"bibliography_doi": 3, "record_doi": 1, "reference_doi": 4},
        "Positive control has different raw ownership or DOI roles",
    )


def run(args):
    inventory = json.loads(checked(args.inventory, INPUTS["full"]))
    gt = index(json.loads(checked(args.gtdb, GTDB_FULL))["occurrences"], "ordinal")
    prior = json.loads(checked(args.rf4_proof, CANARY_PROOF))
    rows = [r for r in inventory["occurrences"] if r["native_bacdive_id"] == "NA"]
    require(len(rows) == len(index(rows, "ordinal")) == 10, "Wrong ten-member population")
    rows = select_phase(rows, args.phase, args.ordinal)
    bound_native(args.microbedecoder, rows)
    targets = {r["ordinal"]: record_target(r, gt[r["ordinal"]]) for r in rows}
    inverted = defaultdict(set)
    for n, t in targets.items():
        t["folded"] = {near(x) for x in t["wanted"]}
        for token in t["folded"]:
            inverted[token].add(n)
    found, relevant_raw = defaultdict(list), {}
    count = 0
    for i, raw in iter_records(args.raw):
        count += 1
        fields = raw_identity(raw, i)
        hits = {n for f in fields for n in inverted.get(search_key(f), ())}
        for n in sorted(hits):
            c = candidate(targets[n], fields, i, raw["General"]["BacDive-ID"])
            if c:
                c["raw_identity_fields"] = {
                    ptr: raw_pointer(raw, i, ptr)
                    for kind, ptr, _, _ in fields
                    if kind != "sequence"
                }
                found[n].append(c)
                if c["qualified"]:
                    relevant_raw[i] = raw
    require(count == 99392, "Unexpected frozen BacDive population")
    output = []
    with open_lookup(args.census, args.scope, args.catalog, args.verifier_receipt) as reader:
        for r in rows:
            n = r["ordinal"]
            source = release_source(reader, r)
            candidates = found[n]
            decision, owner = disposition(candidates)
            bib = None
            if owner:
                i, bid = owner["raw_index"], owner["bacdive_id"]
                require(
                    reader.db.execute(
                        "SELECT record_index FROM records WHERE bacdive_id=?", (bid,)
                    ).fetchall()
                    == [(i,)],
                    "Catalogue ownership differs or is ambiguous",
                )
                bib = record_witness(
                    reader.db, i, relevant_raw[i], reader.malformed.get((i, bid), [])
                )
                for mention in bib["typed_mentions"]:
                    mention.pop("reference_title", None)
            if n == POSITIVE:
                check_positive(owner, bib)
            if n == CANARY:
                expected = {c["raw_index"] for c in prior["bacdive_search"]["rejected_controls"]}
                require(
                    r["occurrence_id"] == prior["release"]["occurrence_id"]
                    and decision == "no_corroborated_raw_record"
                    and expected <= {c["raw_index"] for c in candidates},
                    "RF4 result differs from prior independent control",
                )
            output.append(
                dict(
                    source=r,
                    source_record=source,
                    gtdb=targets[n]["meta"],
                    raw_candidates=candidates,
                    plausible_raw_indices=[c["raw_index"] for c in candidates if c["plausible"]],
                    disposition=decision,
                    independent_record_bibliography=bib,
                )
            )
    return dict(
        format="edgemech.missing-native-bacdive-identities/v2",
        phase=args.phase,
        bindings=dict(
            historical_inventory=INPUTS["full"],
            gtdb_index=GTDB_FULL,
            rf4=CANARY_PROOF,
            raw=RAW_SHA,
            catalog=inventory["catalog_sha256"],
            native=inventory["native_csv_sha256"],
            gss=inventory["gss_sha256"],
            release=inventory["release_manifest_sha256"],
            member=inventory["edge_member_sha256"],
            scope=inventory["scope_manifest_sha256"],
        ),
        source_records_examined=count,
        direct_native_bacdive_assignments=0,
        dispositions=dict(Counter(r["disposition"] for r in output)),
        occurrences=output,
        overlay_applied=False,
        scientific_credit=0,
        calibration_credit=0,
        production_credit=0,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", required=True, choices=("canary", "full"))
    parser.add_argument(
        "--ordinal",
        choices=(CANARY, POSITIVE),
        type=int,
        help="One canary occurrence. RF4 is the default.",
    )
    for arg in (
        "inventory",
        "gtdb",
        "rf4-proof",
        "microbedecoder",
        "raw",
        "census",
        "scope",
        "catalog",
        "verifier-receipt",
        "out",
    ):
        parser.add_argument("--" + arg, required=True, type=Path)
    args = parser.parse_args()
    payload = encoded(run(args))
    save_verified_private(args.out, payload)
    print(json.dumps({"phase": args.phase, "sha256": digest(payload)}))
