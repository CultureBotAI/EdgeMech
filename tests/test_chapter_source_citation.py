"""Verify one chapter link belongs to its native row and two named release columns."""

import base64
import json
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import append_chapter_source_citation_20261212 as chapter


@pytest.mark.parametrize("mutation", ["none", "adjacent_only", "repeated_column"])
def test_row_owned_chapter(tmp_path, monkeypatch, mutation):
    doi, url = chapter.DOI, chapter.URL
    links = [url] * 53
    if mutation == "adjacent_only":
        links[-1] = "https://example.org/different"
    member = ("Bergey_Article_link\n" + "\n".join(links) + "\n").encode()
    archive = tmp_path / "raw/microbedecoder_database.zip"
    archive.parent.mkdir()
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("database.csv", member)
    member_sha = chapter.digest(member)
    monkeypatch.setattr(chapter, "MEMBER", member_sha)
    monkeypatch.setattr(chapter, "ARCHIVE", chapter.digest(archive.read_bytes()))

    record = f"sha256:{member_sha}#record=53"
    header = b"source_record\tpublications\tsource_citation\tsource_citation_base64\n"
    row = f"{record}\tdoi:{doi}\t{url}\t".encode() + base64.b64encode(url.encode()) + b"\n"
    producer = tmp_path / "transformed/microbedecoder/edges.tsv"
    producer.parent.mkdir(parents=True)
    producer.write_bytes(header + row)
    monkeypatch.setattr(chapter, "PRODUCER", chapter.digest(header + row))
    cells = {
        "member": "database.csv",
        "source_record": record,
        "cells": {"Bergey_Article_link": url},
    }
    files = {
        "case/producer-header.tsv": header,
        "case/producer-row.tsv": row,
        "case/release-header.tsv": header,
        "case/release-row.tsv": row,
        "case/source-cells.json": json.dumps(cells).encode(),
    }
    case = {"producer_physical_line": 2, "source_contract": {"chapter_DOI": doi}}
    fields = [
        "publications",
        "publications" if mutation == "repeated_column" else "source_citation",
    ]
    mentions = [dict(field=field, kind="doi", key=doi) for field in fields]
    if mutation == "none":
        result = chapter.source_citation(files, tmp_path, case, mentions)
        assert result["normalized_chapter_keys"] == [doi]
        assert result["direct_bacdive_field_bindings"] == []
        assert result["release_literal_identifiers"] == mentions
    else:
        with pytest.raises(ValueError, match="citation roles differ"):
            chapter.source_citation(files, tmp_path, case, mentions)
