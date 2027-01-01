"""Resolve the one pre-cutoff storage-canary deferral, EdgeMech #224, 2026-12-09.

Read the original frozen ledger, producer and migration receipts, release census,
selected scope and historical identifiers. Output only identifiers, dates,
decision classes and evidence hashes. Never select source rows or rationale text.
"""

import argparse
import hashlib
import json
import sqlite3
import subprocess
import zlib
from contextlib import closing
from datetime import datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from kg_microbe_curation.identity import canonical_json, occurrence_id
from prepare_bacdive_citation_20261208 import save_once

PINS = {
    "database": "85d0f98093a595308f9246cc9c517dbaf5ef26086d65650f0cff025609498ade",
    "run_receipt": "0e303763c8994d863600c4a58e890c7b09f773e525345aa52b44b6ebd5cb2701",
    "decision": "3e1f2a4421c263b8f616334dd8824f45a1f54126baee2f617744af154aff41e3",
    "producer": "301d233795348ffb4d2cfd552073c82c7fd5a3160446fea911672c8dc8279faf",
    "migration": "0f107ed4c6b296f08022d4f1fe63460a798fbad7aa7f2ec7aed77e272ffc13fe",
    "census": "a2b8353349816fd067ab3a7112fd1c2f5ee9c02971591ea52f31e9b981cbdd2e",
    "scope": "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8",
    "prior_index": "8e86be07e7de1e7e33339d4a50e4359ccb5d945af4b7e50ca63ab1ff1290f08e",
    "quote": "92c0a199facced0f9a82294a3707c1eb90b60061e4b1c158d87a138795108e55",
}
CLAW_COMMIT = "516baf8ad406490834349f52565a3d9d4ac5bcc0"
MIGRATION_COMMIT = "872492f6e959758dd3cbe79daf3035403a70e112"
MIGRATION_PATH = "docs/validation/storage-source-parity-20261107/layout-2-manifest.json"
CUTOFF = "2026-11-20T05:26:45+00:00"
MEMBER = "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a"
RELEASE = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verified(data, pin):
    require(hashlib.sha256(data).hexdigest() == pin, "Source digest mismatch")
    return data


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args])


def audit(args):
    run = json.loads(verified((args.source / "receipt.json").read_bytes(), PINS["run_receipt"]))
    packet = json.loads(verified((args.source / "deferred-decision.json").read_bytes(), PINS["decision"]))
    verified(git(args.claw, "show", CLAW_COMMIT + ":scripts/adhoc/run_edge_ledger_canary.py"), PINS["producer"])
    require((run["kind"], run["canary_script_sha256"], run["ledger_sha256"], run["ledger_bytes"],
             run["source_manifest_sha256"], run["scientific_approvals"])
            == ("offline_release_accounting_canary", PINS["producer"], PINS["database"], 806912, RELEASE, 0),
            "Canary producer or snapshot identity differs")
    migration_bytes = verified(git(args.edgemech, "show", MIGRATION_COMMIT + ":" + MIGRATION_PATH),
                               PINS["migration"])
    migration = json.loads(migration_bytes)
    require(migration["source"]["sqlite_sha256"] == PINS["database"]
            and (migration["source"]["source_manifest_sha256"], migration["source"]["edge_member_sha256"])
            == (RELEASE, MEMBER), "Legacy migration has a different source")
    attested = git(args.edgemech, "show", "-s", "--format=%cI", MIGRATION_COMMIT).decode().strip()
    require(datetime.fromisoformat(attested) < datetime.fromisoformat(CUTOFF), "Source attestation is after cutoff")

    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(verified((args.source / "ledger.sqlite").read_bytes(), PINS["database"]))
        db.execute("PRAGMA query_only=ON")
        counts = dict(db.execute("SELECT review_state,count(*) FROM current_decisions GROUP BY review_state"))
        require(counts == {"deferred": 1, "unprocessed": 999}, "Unexpected historical decision classes")
        rows = db.execute("""SELECT occurrence_id,row_number,row_sha256,bundle_sha256,member
                            FROM current_decisions JOIN occurrences USING (occurrence_id)
                            WHERE review_state='deferred' AND disposition='withheld'
                            AND conflict_state='not_assessed' AND lifecycle='active'""").fetchall()
        require(len(rows) == 1, "Expected one routable deferral")
        oid, ordinal, sha, bundle, member_name = rows[0]
        require(ordinal == 1 and oid == occurrence_id(manifest_sha256=RELEASE, member=member_name,
                member_sha256=MEMBER, row_number=ordinal, row_sha256=sha), "Source identity mismatch")
        documents = db.execute("""SELECT bundle_sha256,json_extract(document,'$.occurrence_ids[0]'),
                                 json_array_length(document,'$.claims'),json_array_length(document,'$.reviews'),
                                 json_array_length(document,'$.observations') FROM bundles""").fetchall()
        require(hashlib.sha256(canonical_json(packet)).hexdigest() == bundle
                and documents == [(bundle, oid, 0, 0, 0)] and packet["occurrence_ids"] == [oid]
                and packet["claims"] == packet["reviews"] == packet["observations"] == []
                and packet["decisions"][0]["occurrence_id"] == oid, "Decision packet binding differs")
        prior = verified(args.prior_index.read_bytes(), PINS["prior_index"]).decode()
        historical = db.execute("""SELECT json_extract(value,'$.wave'),json_extract(value,'$.review_state'),
                                  json_extract(value,'$.disposition') FROM json_each(?)
                                  WHERE json_extract(value,'$.occurrence_id')=?""", (prior, oid)).fetchall()
    history, = migration["tables"]["history"]["partitions"]
    source = pa.BufferReader(verified((args.export / history["path"]).read_bytes(), history["sha256"]))
    require(pq.read_table(source, columns=["bundle_sha256"])["bundle_sha256"].to_pylist() == [bundle],
            "Saved Parquet history differs from the database")
    census = json.loads(verified((args.census / "census-manifest.json").read_bytes(), PINS["census"]))
    part = census["partitions"][0]
    source = pa.BufferReader(verified((args.census / part["path"]).read_bytes(), part["sha256"]))
    row = pq.read_table(source, columns=["occurrence_id", "row_number", "row_sha256"]).slice(0, 1).to_pylist()[0]
    require((row["occurrence_id"], row["row_number"], row["row_sha256"]) == (oid, ordinal, sha),
            "Frozen merged census differs from legacy row identity")
    scope = json.loads(verified((args.scope / "selected-scope-manifest.json").read_bytes(), PINS["scope"]))
    require((scope["phase"], scope["release_manifest_sha256"], scope["edge_member_sha256"])
            == ("full", RELEASE, MEMBER), "Selected scope identity differs")
    bitmap = scope["partitions"][0]
    bits = verified(zlib.decompress(verified((args.scope / bitmap["file"]).read_bytes(), bitmap["sha256"])),
                    bitmap["bitmap_sha256"])
    require(part["first_row"] == bitmap["first"] == ordinal, "Expected the initial release ordinal")
    quote = json.loads(verified(args.quote.read_bytes(), PINS["quote"]))
    pilot_ids = {r["occurrence_id"] for r in quote["exact_release_links"]}
    require(len(pilot_ids) == 10 and len(historical) == 1, "Unexpected baseline index or quote-pilot size")
    wave, state, disposition = historical[0]
    return dict(occurrence_id=oid, ordinal=ordinal, row_sha256=sha, canonical_bundle_sha256=bundle,
                eligible=bool(bits[0] & 1), source_states=counts, storage_decision="deferred/withheld/not_assessed",
                decision_attribution="automatically constructed offline accounting canary",
                stored_decision_timestamp=None, decision_artifact_attested_by=attested, proposed_cutoff=CUTOFF,
                later_individual_record=dict(wave=wave, review_state=state, disposition=disposition),
                also_in_ten_quote_pilot=oid in pilot_ids, incremental_prior_assessment_occurrences=0,
                scientific_review_credit=0, source_sha256=PINS, migration_history_partition_sha256=history["sha256"],
                census_partition_sha256=part["sha256"], eligibility_partition_sha256=bitmap["sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "claw", "edgemech", "export", "census", "scope", "prior-index", "quote", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    data = (json.dumps(audit(args), sort_keys=True, indent=2) + "\n").encode()
    save_once(args.out, data)
    require(args.out.read_bytes() == data, "Persisted evidence differs")
    print(hashlib.sha256(data).hexdigest())
