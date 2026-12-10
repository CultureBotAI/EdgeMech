"""Compare September GTDB-to-NCBI mappings with their native sources, 2026-12-10.

Inputs are the release, eligibility bitmaps, historical GTDB receipts and native files.
Emit a private one-original control or a population report bound to that control.
"""

import argparse
import gzip
import hashlib
import io
import json
import tarfile
from collections import Counter
from pathlib import Path

from bacdive_private_report_20261210 import publish
from check_gtdb_source_membership_20261210 import ACCESSION, TAXONOMY, taxonomy_rows
from compare_gtdb_assembly_relations_20261210 import MEMBER, SEPT, SEPT_EDGE, SOURCE
from intersect_bacdive_review_scope_20261209 import SCOPE, SCOPE_REPLAY, checked, eligibility
from kg_microbe_curation.identity import occurrence_id
from prepare_bacdive_citation_20261208 import encoded
from verify_gtdb_historical_inputs_20261210 import PINS, require

SAMPLE = "e4addcfec2703cf8ef2cf879d5d1c244f5eefbd0cde0096b5e7f7170e06c8641"
RUN = "edb17c4a705995b3543c87a5ef277f5b3c6c22fe1ba6cb718a30c5c9ac33bc56"
NCBI = b"NCBITaxon:"
PREDICATES = {
    b"biolink:close_match": b"skos:closeMatch",
    b"biolink:broad_match": b"skos:broadMatch",
}


def taxid_merges(blob):
    """Read the same merged.dmp chain as the historical load_taxid_merges."""
    direct = {}
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as archive:
        for line in archive.extractfile("merged.dmp"):
            old, new, _ = (part.strip() for part in line.split(b"|"))
            require(
                old.isdigit() and new.isdigit() and direct.setdefault(old, new) == new,
                "Invalid or conflicting merged.dmp assignment",
            )
    result = {}
    for old in direct:
        seen = set()
        current = old
        while current in direct:
            require(current not in seen, "Cyclic retirement chain")
            seen.add(current)
            current = direct[current]
        result[old] = current
    return result


def native_evidence(raw, pins, sample, full):
    """Count evidence on exact assembly versions joined within each native division."""
    native = taxonomy_rows(raw / "gtdb", None)
    merged = taxid_merges(checked(raw / "taxdump.tar.gz", pins["taxdump.tar.gz"]))
    wanted_s = sample["subject"].encode()
    wanted_t = sample["object"].encode().removeprefix(NCBI)
    supports = Counter()
    coverage = Counter()
    evidence = {}
    seen = set()
    for tax_file in TAXONOMY:
        filename = "gtdb/" + tax_file.replace("taxonomy.tsv", "metadata.tsv.gz")
        with gzip.GzipFile(fileobj=io.BytesIO(checked(raw / filename, pins[filename]))) as stream:
            columns = stream.readline().rstrip(b"\r\n").split(b"\t")
            acc_col, id_col = (columns.index(key) for key in (b"accession", b"ncbi_taxid"))
            for line_no, line in enumerate(stream, 2):
                fields = line.rstrip(b"\r\n").split(b"\t", max(acc_col, id_col) + 1)
                raw_acc, raw_taxid = fields[acc_col].strip(), fields[id_col].strip()
                match = ACCESSION.fullmatch(raw_acc)
                require(match is not None, "Unrecognized native accession")
                acc = match[1] or match[2]
                require(acc not in seen, "Repeated metadata accession")
                seen.add(acc)
                coverage["metadata_rows"] += 1
                taxonomy = native.get(acc)
                if taxonomy is None or taxonomy[1] != tax_file:
                    coverage["metadata_without_taxonomy_in_division"] += 1
                    continue
                if not raw_taxid:
                    coverage["missing_native_taxid"] += 1
                    continue
                require(raw_taxid.isdigit(), "Non-numeric native TaxID")
                target = merged.get(raw_taxid, raw_taxid)
                subject = taxonomy[0]
                if not full and subject != wanted_s and target != wanted_t:
                    continue
                supports[subject, target, raw_taxid] += 1
                if (subject, target) == (wanted_s, wanted_t) and raw_taxid not in evidence:
                    evidence[raw_taxid] = {
                        "accession": raw_acc.decode(),
                        "native_taxid": raw_taxid.decode(),
                        "metadata_file": filename,
                        "metadata_line": line_no,
                        "metadata_row_sha256": hashlib.sha256(line).hexdigest(),
                        "taxonomy_file": tax_file,
                        "taxonomy_line": taxonomy[2],
                    }
    require(evidence, "Pilot has no accession-linked metadata")
    coverage["taxonomy_accessions_without_metadata"] = len(native.keys() - seen)
    return supports, dict(coverage), evidence


def degrees(pairs):
    distinct = set(pairs)
    return Counter(subject for subject, _ in distinct), Counter(target for _, target in distinct)


def expected(supports):
    outgoing, incoming = degrees((s, t) for s, t, _ in supports)
    return (
        outgoing,
        incoming,
        {
            (s, t, old): b"biolink:broad_match" if incoming[t] > 1 else b"biolink:close_match"
            for s, t, old in supports
        },
    )


def degree_groups(observed):
    pair_counts = Counter()
    for (s, t, _), count in observed.items():
        pair_counts[s, t] += count
    out_degree, in_degree = degrees(pair_counts)
    groups = Counter()
    distinct = Counter()
    for (s, t), count in pair_counts.items():
        left = "one" if out_degree[s] == 1 else "many"
        right = "one" if in_degree[t] == 1 else "many"
        label = f"out_{left}_in_{right}"
        groups[label] += count
        distinct[label] += 1
    return {
        "distinct_subjects": len(out_degree),
        "distinct_targets": len(in_degree),
        "distinct_normalized_pairs": sum(out_degree.values()),
        "physical_occurrences_by_degrees": dict(sorted(groups.items())),
        "normalized_pairs_by_degrees": dict(sorted(distinct.items())),
        "subjects_with_multiple_targets": sum(n > 1 for n in out_degree.values()),
        "targets_with_multiple_subjects": sum(n > 1 for n in in_degree.values()),
        "max_target_count_for_one_subject": max(out_degree.values(), default=0),
        "max_subject_count_for_one_target": max(in_degree.values(), default=0),
    }


def scan_table(path, identity, rules, sample, full, mask=None, producer_original=None):
    is_release = mask is not None
    pilot_ordinal = sample["transform_row_number"]
    pilot_pair = sample["subject"].encode(), sample["object"].encode()
    pilot_prefix = pilot_pair[0] + b"\t"
    observed = Counter()
    eligible = Counter()
    labels = Counter()
    errors = Counter()
    pilot = None
    physical_projection = hashlib.sha256()
    with path.open("rb") as handle:
        header = handle.readline()
        names = header.rstrip(b"\r\n").split(b"\t")
        keys = b"subject predicate object relation primary_knowledge_source original_object knowledge_level agent_type".split()
        indexes = [names.index(key) for key in keys]
        require(indexes[:5] == list(range(5)), "Unexpected graph header")
        digest = hashlib.sha256(header)
        size = len(header)
        for ordinal, line in enumerate(handle, 1):
            digest.update(line)
            size += len(line)
            if not line.startswith(b"GTDB:"):
                continue
            if not full and (
                not line.startswith(pilot_prefix) if is_release else ordinal != pilot_ordinal
            ):
                continue
            fields = line.rstrip(b"\r\n").split(b"\t")
            s, pred, obj, rel, source, orig, level, agent = (fields[i] for i in indexes)
            if source != SOURCE or pred not in PREDICATES or not obj.startswith(NCBI):
                continue
            control_row = (
                (s, obj) == pilot_pair and orig.decode() == producer_original
                if is_release
                else ordinal == pilot_ordinal
            )
            if not full and not control_row:
                continue
            t = obj.removeprefix(NCBI)
            old = orig.removeprefix(NCBI) if orig else t
            key = s, t, old
            observed[key] += 1
            active = not is_release or bool(mask[ordinal - 1])
            if active:
                eligible[key] += 1
            predicate = pred.decode().split(":")[1]
            labels[predicate if active else "excluded_" + predicate] += 1
            actual = (pred, rel, orig, level, agent)
            want = rules.get(key)
            expected_role = (
                want,
                PREDICATES.get(want),
                NCBI + old if old != t else b"",
                b"prediction",
                b"automated_agent",
            )
            status = "match" if actual == expected_role else "disagrees" if want else "no_source"
            errors[(("eligible_" if active else "excluded_") + status)] += 1
            row_sha = hashlib.sha256(line).hexdigest()
            physical_projection.update(f"{ordinal}\t{row_sha}\t{int(active)}\t{status}\n".encode())
            if control_row:
                require(pilot is None, "Multiple original rows for the same pilot assertion")
                require(active and status == "match", "Pilot source disagrees or is outside scope")
                require(
                    [sample[k].encode() for k in ("subject", "predicate", "object", "relation")]
                    == [s, pred, obj, rel],
                    "Original differs from retained sample",
                )
                pilot = {
                    "ordinal": ordinal,
                    "row_sha256": row_sha,
                    "original_object": orig.decode(),
                }
                if is_release:
                    oid = occurrence_id(
                        manifest_sha256=SEPT,
                        member=MEMBER,
                        member_sha256=SEPT_EDGE,
                        row_number=ordinal,
                        row_sha256=row_sha,
                    )
                    pilot["occurrence_id"] = oid
    require(
        digest.hexdigest() == identity["sha256"]
        and size == identity["bytes"]
        and ordinal == identity["rows"],
        "Different graph member",
    )
    require(pilot is not None, "No pilot mapping in graph")
    return pilot, {
        "physical_predicates": dict(sorted(labels.items())),
        "source_agreement": dict(sorted(errors.items())),
        "comparison_rows_sha256": physical_projection.hexdigest(),
        "native_assertions_absent_from_member": len(rules.keys() - observed.keys())
        if full
        else None,
        "repeated_physical_keys": sum(n - 1 for n in observed.values()),
        "distinct_physical_source_keys": len(observed),
        "eligible_degrees": degree_groups(eligible),
    }


def audit(opts):
    full = opts.verified_pilot is not None
    (sample,) = (
        r
        for line in checked(opts.sample, SAMPLE).splitlines()
        if (r := json.loads(line))["canary_ordinal"] == 11
    )
    run = json.loads(checked(opts.run, RUN))
    before, after = (
        json.loads(checked(opts.attempt / name, PINS[name]))["scientific"]
        for name in ("raw-before.json", "raw-after.json")
    )
    names = ["gtdb/" + f.replace("taxonomy.tsv", "metadata.tsv.gz") for f in TAXONOMY] + [
        "taxdump.tar.gz"
    ]
    require(all(before[k] == after[k] for k in names), "Protected snapshots disagree")
    pins = {k: before[k]["sha256"] for k in names}
    supports, coverage, witnesses = native_evidence(opts.raw, pins, sample, full)
    outgoing, incoming, rules = expected(supports)
    s, t = sample["subject"].encode(), sample["object"].encode().removeprefix(NCBI)
    archive = json.loads(checked(opts.release / "manifest.json", SEPT))["members"][MEMBER]
    mask, first, last, scope = eligibility(opts.scope, None)
    require(
        scope["edge_member_sha256"] == archive["sha256"] == SEPT_EDGE
        and scope["release_manifest_sha256"] == SEPT
        and (first, last) == (1, archive["rows"]),
        "Different September release/scope pairing",
    )
    producer, ps = scan_table(opts.producer, run["producer_edge_member"], rules, sample, full)
    release, rs = scan_table(
        opts.release / MEMBER, archive, rules, sample, full, mask, producer["original_object"]
    )
    original = producer["original_object"].encode().removeprefix(NCBI) or t
    control = {
        "source": witnesses[original],
        "subject": s.decode(),
        "target": sample["object"],
        "predicate": sample["predicate"],
        "release": release,
        "producer": producer,
        "prior_sample_graph_ordinal": sample["row_number"],
        "prior_sample_occurrence_id": sample["occurrence_id"],
        "native_target_degree": incoming[t],
        "native_subject_degree": outgoing[s],
        "native_rows_for_pair": sum(
            n for (sub, target, _), n in supports.items() if (sub, target) == (s, t)
        ),
        "native_rows_for_original": supports[s, t, original],
    }
    report = {
        "pilot": control,
        "release_sha256": SEPT,
        "scope_sha256": SCOPE,
        "scope_readback_sha256": SCOPE_REPLAY,
        "generating_run_evidence_sha256": RUN,
        "prior_sample_sha256": SAMPLE,
        "protected_input_hashes": {**TAXONOMY, **pins},
        "new_individual_assessments": 0,
        "new_production_credit": 0,
    }
    if full:
        require(
            opts.verified_pilot.read_bytes() == encoded(report), "Saved one-original canary differs"
        )
        report.update(
            verified_pilot_sha256=hashlib.sha256(encoded(report)).hexdigest(),
            metadata=coverage,
            native_assertions=len(supports),
            native_accession_rows=sum(supports.values()),
            native_raw_taxid_retirement_assertions=sum(old != t for _, t, old in supports),
            native_degrees=degree_groups(dict.fromkeys(supports, 1)),
            producer=ps,
            september_release=rs,
        )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("sample", "run", "attempt", "raw", "producer", "scope", "release", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    data = encoded(audit(args))
    publish(args.out, data)
    print(hashlib.sha256(data).hexdigest(), len(data))


if __name__ == "__main__":
    main()
