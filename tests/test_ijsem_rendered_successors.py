"""Offline IJSEM regressions for retained comparator, section structure and access provenance."""

import json
import sys
from pathlib import Path

import pytest

ADHOC = Path(__file__).parents[1] / "scripts/adhoc"
sys.path.insert(0, str(ADHOC))
import check_ijsem_rendered_abstract_20261211 as case  # noqa: E402
import index_ijsem_rendered_abstracts_20261211 as index  # noqa: E402


def write_json(path, data):
    path.write_bytes(case.encoded(data))


def synthetic_comparator(tmp_path, monkeypatch):
    comparator = tmp_path / "retained-comparator.py"
    data = b"# Synthetic retained comparator for the mocked subprocess.\n"
    comparator.write_bytes(data)
    monkeypatch.setattr(case, "CLI", case.digest(data))
    monkeypatch.setattr(index, "CLI", case.digest(data))
    return comparator


def synthetic_view(tmp_path, monkeypatch, content):
    doi = "10.1099/synthetic"
    roster = tmp_path / "roster"
    roster.write_text(doi + "\n")
    monkeypatch.setattr(case, "ROSTER", case.digest(roster.read_bytes()))
    private = tmp_path / "private"
    private.mkdir()
    url = "https://www.microbiologyresearch.org/content/journal/ijsem/" + doi
    lines = ["## Abstract", *content, "* Published Online: 01/01/2000"]
    write_json(private / "synthetic-view.json", {
        "header": f"Synthetic work | Microbiology Society ({url})", "crawl": "Fixture",
        "observed_no_later_than_utc": "2026-12-11 07:00:00 UTC",
        "section": [f"L{n}: {line}" for n, line in enumerate(lines, start=10)],
    })
    return doi, roster


@pytest.mark.parametrize("heading", [True, False])
def test_case_checks_and_invokes_exact_separately_located_comparator(tmp_path, monkeypatch, heading):
    first = "Abstract" if heading else "Abstract data begin here."
    doi, roster = synthetic_view(tmp_path, monkeypatch, [first, "A synthetic sentence."])
    selected = synthetic_comparator(tmp_path, monkeypatch)
    calls = []

    def fake_subprocess(argv, *, check):
        assert check and Path(argv[2]) == selected
        calls.append(Path(argv[2]))
        source = Path(argv[argv.index("--source") + 1]).read_bytes()
        capture = Path(argv[argv.index("--abstract") + 1]).read_bytes()
        write_json(Path(argv[argv.index("--out") + 1]), {
            "doi": doi, "status": "match", "concordant": True,
            "publisher": {"source_metadata_sha256": case.digest(source),
                          "transcription": {"sha256": case.digest(capture)}},
        })

    monkeypatch.setattr(case.subprocess, "run", fake_subprocess)
    assert case.run(doi, roster, tmp_path, tmp_path, comparator=selected) is heading
    assert calls == [selected]
    selected.write_bytes(b"substituted comparator")
    with pytest.raises(ValueError):
        case.run(doi, roster, tmp_path, tmp_path, comparator=selected)
    assert calls == [selected]


@pytest.mark.parametrize("omit_heading", [False, True])
def test_repeated_heading_alone_has_no_abstract_body(tmp_path, monkeypatch, omit_heading):
    doi, roster = synthetic_view(tmp_path, monkeypatch, ["", "Abstract", ""])
    selected = synthetic_comparator(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="empty abstract"):
        case.run(doi, roster, tmp_path, tmp_path, omit_repeated_heading=omit_heading, comparator=selected)
    assert not list(tmp_path.glob("*-report.json"))


def access_receipt(doi):
    url = "https://www.microbiologyresearch.org/content/journal/ijsem/" + doi
    return {"doi": doi, "publisher_url": url, "status": "rendered_page_unavailable", "concordant": None,
            "observed_no_later_than_utc": "2026-12-11 07:20:00 UTC", "abstract_availability": "unknown",
            "route": "direct public journal article landing via web.run",
            "diagnostic": f"URL {url} is not accessible via this tool."}


def test_accept_dated_route_specific_access_observation():
    doi = "10.1099/synthetic"
    index.check_unavailable(doi, access_receipt(doi))


@pytest.mark.parametrize(("field", "replacement"), [
    ("diagnostic", None), ("observed_no_later_than_utc", None),
    ("diagnostic", "URL https://elsewhere.example/other is not accessible via this tool."),
    ("observed_no_later_than_utc", "2026-12-11T07:20:00-06:00"),
    ("route", "search snippet"), ("abstract_availability", "absent"),
])
def test_reject_incomplete_or_misattributed_access_observation(field, replacement):
    doi = "10.1099/synthetic"
    item = access_receipt(doi)
    if replacement is None:
        del item[field]
    else:
        item[field] = replacement
    with pytest.raises((KeyError, ValueError)):
        index.check_unavailable(doi, item)


@pytest.mark.parametrize(("rendered", "indexed", "spans", "kind"), [
    ("x^{2}", "x_{2}", [("^", "_")], "different_script_notation"),
    ("x_{2}", "x^{2}", [("_", "^")], "different_script_notation"),
    ("x^{2}", "x2", [("^{", ""), ("}", "")], "renderer_script_markup_only"),
    ("x2", "x_{2}", [("", "_{"), ("", "}")], "renderer_script_markup_only"),
    ("x^{2}+y_{3}", "x^{2}+y3", [("_{", ""), ("}", "")], "renderer_script_markup_only"),
    ("x^{2}+y3", "x^{2}+y_{3}", [("", "_{"), ("", "}")], "renderer_script_markup_only"),
    ("x^{2}+y_{34}", "x^{2}+y^{34}", [("_", "^")], "different_script_notation"),
    ("x^{12}", "x^{1}^{2}", [("", "}^{")], "renderer_script_markup_only"),
])
def test_explicit_script_changes_and_one_sided_renderer_marks(rendered, indexed, spans, kind):
    assert index.difference_class(rendered, indexed, spans) == kind


@pytest.fixture
def population(tmp_path, monkeypatch):
    ijsem = [f"10.1099/example-{n}" for n in range(25)]
    keys = ijsem + [f"10.1111/other-{n}" for n in range(4)]
    prior = [f"10.1099/prior-{n}" for n in range(6)]
    roster = tmp_path / "roster"
    roster.write_text("\n".join(keys) + "\n")
    six = tmp_path / "six-matched-works.txt"
    six.write_text("\n".join(prior) + "\n")
    monkeypatch.setattr(index, "ROSTER", case.digest(roster.read_bytes()))
    monkeypatch.setattr(index, "PRIOR_SIX", case.digest(six.read_bytes()))
    (tmp_path / "private").mkdir()
    full = tmp_path / "full.json"
    write_json(full, {"rows": {d: {} for d in keys + prior}})
    monkeypatch.setattr(index, "INVENTORY", case.digest(full.read_bytes()))
    for n, doi in enumerate(ijsem):
        stem = doi.split("/")[1]
        text = b"Synthetic text."
        (tmp_path / "private" / (stem + ".txt")).write_bytes(text)
        match = n not in (1, 2)
        write_json(tmp_path / (stem + "-report.json"), {
            "doi": doi, "status": "match" if match else "mismatch", "concordant": match,
            "publisher": {"transcription": {"sha256": case.digest(text)}},
        })
    return roster, six, ijsem


def test_structure_selects_successors_and_final_outcomes_replace_originals(tmp_path, monkeypatch, population):
    roster, _, ijsem = population
    selected = synthetic_comparator(tmp_path, monkeypatch)
    calls = []

    def replay(doi, roster, verified, directory, *, omit_repeated_heading=False, comparator=None):
        assert comparator == selected
        calls.append((doi, omit_repeated_heading))
        has_heading = doi in ijsem[:2]
        if omit_repeated_heading:
            assert has_heading
            match = doi == ijsem[1]
            write_json(directory / (doi.split("/")[1] + "-body-report.json"), {
                "doi": doi, "status": "match" if match else "mismatch", "concordant": match})
        return has_heading

    monkeypatch.setattr(index, "run", replay)
    monkeypatch.setattr(index, "differences", lambda *args: {"difference_class": "text_difference"})
    index.summarize(roster, tmp_path, tmp_path, with_body_receipts=True, comparator=selected)
    assert [doi for doi, successor in calls if not successor] == ijsem
    assert [doi for doi, successor in calls if successor] == ijsem[:2]
    initial = json.loads((tmp_path / "ijsem-25-index.json").read_bytes())
    final = json.loads((tmp_path / "ijsem-25-body-readback.json").read_bytes())
    assert [r["status"] for r in initial["rows"][:3]] == ["match", "mismatch", "mismatch"]
    assert [(s["doi"], s["status"]) for s in final["rendered_heading_successors"]] == [
        (ijsem[0], "mismatch"), (ijsem[1], "match")]
    assert set(final["matched_additions"]) == set(ijsem) - {ijsem[0], ijsem[2]}
    assert ijsem[0] in final["pending_from_29"] and ijsem[2] in final["pending_from_29"]


def test_reject_changed_prior_six_bytes_even_with_same_membership(tmp_path, monkeypatch, population):
    roster, six, _ = population
    rows = six.read_text().splitlines()
    six.write_text("\n".join(reversed(rows)) + "\n")
    monkeypatch.setattr(index, "run", lambda *args, **kwargs: False)
    monkeypatch.setattr(index, "differences", lambda *args: {})
    with pytest.raises(ValueError, match="digest"):
        index.summarize(roster, tmp_path, tmp_path)
    assert not (tmp_path / "ijsem-25-index.json").exists()
