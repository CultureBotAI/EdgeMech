"""Read taxon and citation memberships in the pinned September NCBI taxdump, 2026-12-11.

Keep the documented PubMed and MedLine positions distinct. A publication on a taxon
does not assign a BacDive strain to that taxon. Native member lines and digests locate every item.
"""

import hashlib
import io
import re
import tarfile

from catalog_bacdive_dois_20261209 import doi_literals

MEMBERS = {"citations.dmp", "names.dmp", "nodes.dmp", "merged.dmp", "delnodes.dmp", "readme.txt"}
ORDER = ("cit_id", "cit_key", "pubmed_id", "medline_id", "url", "text", "taxid_list")


def fields(line):
    if not line.endswith(b"\t|\n"):
        raise ValueError("Unexpected taxdump line delimiter")
    return [v.decode() for v in line[:-3].split(b"\t|\t")]


def witness(i, line):
    return {"line": i, "sha256": hashlib.sha256(line).hexdigest()}


def attach_citation(i, line, targets, selected, citations):
    cells = fields(line)
    if len(cells) != len(ORDER):
        raise ValueError("Unexpected citation schema")
    cid, key, pm, medline, url, text, listed = cells
    nodes = listed.split()
    hits = [(n, v) for n, v in enumerate(nodes) if v in selected]
    if not hits:
        return
    if cid in citations or not all(v.isascii() and v.isdigit() for v in (cid, pm, medline)):
        raise ValueError("Invalid or duplicate citation identifier")
    dois = [dict(column=role, literal=literal, span=[start, end], key=doi)
            for role, data in (("url", url), ("text", text))
            for literal, start, end, doi in doi_literals(data)]
    citations[cid] = dict(**witness(i, line), citation_key=key, pubmed_id=pm, medline_id=medline,
                          url=url.strip(), citation_text=text, doi_literals=dois, native_taxid_list_length=len(nodes))
    for pos, taxid in hits:
        targets[taxid]["citations"].append({"cit_id": cid, "taxid_list_index": pos})


def native(archive, selected):
    targets = {t: dict(names=[], nodes=[], merged=[], deleted=[], citations=[]) for t in selected}
    citations, pins = {}, {}
    wanted = {t.encode() for t in selected}
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r|gz") as tar:
        for member in tar:
            k = member.name
            if k not in MEMBERS:
                continue
            if k in pins or not member.isfile():
                raise ValueError("Invalid or duplicate native member")
            with tar.extractfile(member) as f:
                h = hashlib.sha256()
                if k == "readme.txt":
                    data = f.read()
                    h.update(data)
                    section = data.decode().split("Citations file (citations.dmp):")[1].split("Organism images file")[0]
                    order = tuple(re.findall(r"^\s*(\w+)\s+--", section, re.M))
                    if order != ORDER:
                        raise ValueError("Frozen citation field documentation changed")
                else:
                    for i, line in enumerate(f, 1):
                        h.update(line)
                        if k == "citations.dmp":
                            attach_citation(i, line, targets, selected, citations)
                            continue
                        if line.partition(b"\t|")[0] not in wanted:
                            continue
                        c = fields(line)
                        t = targets[c[0]]
                        loc = witness(i, line)
                        if k == "nodes.dmp":
                            t["nodes"].append(dict(**loc, parent=c[1], rank=c[2]))
                        elif k == "names.dmp":
                            t["names"].append(dict(**loc, value=c[1], name_class=c[3]))
                        elif k == "merged.dmp":
                            t["merged"].append(dict(**loc, redirect_target=c[1]))
                        elif k == "delnodes.dmp":
                            t["deleted"].append(loc)
            pins[k] = h.hexdigest()
    if set(pins) != MEMBERS:
        raise ValueError("Incomplete taxdump")
    return targets, citations, pins
