"""Regenerate only EdgeMech BacDive locators from the local KG-Microbe release, 2026-12-09.

Input is the already-present, release-pinned TSV. Validate all bytes; process
one 20,000-row partition at a time. Output is a private four-column bridge and
a build manifest. No download or transfer. The independent shard reader runs
on the audit Mac; the saved cross-host Parquet is compared after this build.
"""

import argparse
import hashlib
import json
import re
import tempfile
from collections import Counter
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from bridge_release_bacdive_locators_20261209 import ENDPOINT, PUBLICATION, ROLES, SCHEMA, digest
from kg_microbe_curation.identity import occurrence_id

RELEASE = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
EDGE = "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a"
TOTAL = 17_637_435
SIZE = 20_000
PATTERNS = {"publications": re.compile(PUBLICATION.encode())}
PATTERNS.update({role: re.compile(ENDPOINT.encode()) for role in ("subject", "object")})


def run(release, output, partition):
    if output.exists():
        raise FileExistsError(output)
    if partition is not None and not 0 <= partition <= (TOTAL - 1) // SIZE:
        raise ValueError("Invalid shard")
    manifest = release / "manifest.json"
    data = release / "merged-kg_edges.tsv"
    if digest(manifest) != RELEASE:
        raise ValueError("Wrong release manifest")
    member = json.loads(manifest.read_bytes())["members"][data.name]
    if (member["sha256"], member["rows"], member["bytes"]) != (EDGE, TOTAL, data.stat().st_size):
        raise ValueError("Wrong release member descriptor")
    counts = Counter(
        dict(
            input_rows=0,
            matched_rows=0,
            unmatched_rows=0,
            multiple_strain_rows=0,
            both_rows=0,
            publication_only_rows=0,
            endpoint_only_rows=0,
            locator_rows=0,
        )
    )
    for role in ROLES:
        counts[f"{role}_locators"] = counts[f"{role}_rejected_tokens"] = 0
    strain_ids = set()
    verify_hash = hashlib.sha256()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".native-") as stage:
        stage = Path(stage)
        target = stage / "locators.parquet"
        with (
            pq.ParquetWriter(
                target, SCHEMA, compression="zstd", use_dictionary=["locator_role", "bacdive_id"]
            ) as writer,
            data.open("rb") as stream,
        ):
            header = stream.readline()
            verify_hash.update(header)
            names = header.removesuffix(b"\n").removesuffix(b"\r").decode().split("\t")
            positions = {role: names.index(role) for role in ROLES}
            rows = []
            n = 0
            for n, line in enumerate(stream, 1):
                verify_hash.update(line)
                shard = (n - 1) // SIZE
                if partition is not None and partition != shard:
                    continue
                counts["input_rows"] += 1
                if b"bacdive" in line.lower():
                    fields = line.removesuffix(b"\n").removesuffix(b"\r").split(b"\t")
                    if len(fields) != len(names):
                        raise ValueError(f"Wrong field count at {n}")
                    tuples = []
                    for role in ROLES:
                        field = fields[positions[role]]
                        if b"bacdive" not in field.lower():
                            continue
                        tokens = field.split(b"|") if role == "publications" else (field,)
                        for token in tokens:
                            if b"bacdive" not in token.lower():
                                continue
                            match = PATTERNS[role].fullmatch(
                                token.strip(b" ") if role == "publications" else token
                            )
                            number = int(match[1]) if match else 0
                            if not 0 < number < 2**63:
                                counts[f"{role}_rejected_tokens"] += 1
                                continue
                            tuples.append((role, number))
                            strain_ids.add(number)
                            counts[f"{role}_locators"] += 1
                    if tuples:
                        counts["matched_rows"] += 1
                        counts["multiple_strain_rows"] += len({num for _, num in tuples}) > 1
                        roles = {role for role, _ in tuples}
                        pub = "publications" in roles
                        endpoint = bool(roles & {"subject", "object"})
                        counts[
                            "both_rows"
                            if pub and endpoint
                            else "publication_only_rows"
                            if pub
                            else "endpoint_only_rows"
                        ] += 1
                        oid = occurrence_id(
                            manifest_sha256=RELEASE,
                            member=data.name,
                            member_sha256=EDGE,
                            row_number=n,
                            row_sha256=hashlib.sha256(line).hexdigest(),
                        )
                        for role, number in sorted(tuples):
                            rows.append(
                                dict(
                                    occurrence_id=oid,
                                    row_number=n,
                                    bacdive_id=number,
                                    locator_role=role,
                                )
                            )
                if n % SIZE == 0 or n == TOTAL:
                    if rows:
                        writer.write_table(
                            pa.Table.from_pylist(rows, schema=SCHEMA), row_group_size=65536
                        )
                        counts["locator_rows"] += len(rows)
                        rows.clear()
                    if partition is None and (shard + 1) % 100 == 0:
                        print(f"Read {shard + 1} native partitions", flush=True)
        if n != TOTAL or verify_hash.hexdigest() != EDGE:
            raise ValueError("Native release row count or SHA mismatch")
        counts["unmatched_rows"] = counts["input_rows"] - counts["matched_rows"]
        counts["distinct_bacdive_ids"] = len(strain_ids)
        saved = pq.ParquetFile(target)
        if saved.schema_arrow != SCHEMA or saved.metadata.num_rows != counts["locator_rows"]:
            raise ValueError("Native output schema or count mismatch")
        result = dict(
            derivation="native_release_tsv",
            release_manifest_sha256=RELEASE,
            edge_member_sha256=EDGE,
            total_release_rows=TOTAL,
            selected_partition=partition,
            counts=dict(counts),
            sha256=digest(target),
            bytes=target.stat().st_size,
            scientific_review_credit=0,
        )
        (stage / "manifest.json").write_text(json.dumps(result, indent=2) + "\n")
        stage.rename(output)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--partition", type=int)
    args = parser.parse_args()
    print(json.dumps(run(args.release, args.output, args.partition)))
