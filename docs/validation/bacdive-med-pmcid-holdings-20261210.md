# PMC identifiers and later holdings for BacDive publication DOIs

Of the 38,286 literal DOI keys that matched Europe PMC MED, **11,127 have a retained PMCID**. Each identifies one distinct repository record and agrees with its `fullTextIdList` entry. The retained LITE results supplied zero explicit article URLs. A standard PMC landing address can be constructed for each of the 11,127 identifiers. These addresses have not been requested by this audit. [Archived MED census](https://github.com/CultureBotAI/EdgeMech/pull/748)

| Retained metadata or held article body | With PMCID | Without PMCID |
| --- | ---: | ---: |
| Distinct DOI keys | 11,127 | 27,159 |
| Exact DOI–PMID pairs | 11,127 | 27,160 |
| Repository open-access flag | 6,401 | 0 |
| Repository PDF flag | 11,078 | 0 |
| Both flags on the same returned record | 6,359 | 0 |
| Body on either host at 16:04 UTC | 6 | 35 |
| Body on M1 at 19:04 UTC | 10 | 43 |
| Body on M5 at 19:04 UTC | 6 | 28 |
| Body on either host at 19:04 UTC | 10 | 43 |

The 19:04 two-host inventory on December 10, 2026 contains a verified PDF or full-text object for 53 of the 38,286 DOI keys, up from 41 at 16:04. For 11,117 PMCID-bearing keys the later inventory has no article body on either host. Six of the ten PMCID-bearing keys with a held body have an M1 catalog record whose literal source URL contains the exact enrolled repository identifier in a recognized article or full-text address. Each of those six URLs is preserved separately from the constructed landing address. An `inPMC=Y` result for one further DOI has no literal PMCID. Article retrieval, reading, licensing and scientific assessments have separate evidentiary requirements.

The [offline reader](../../scripts/adhoc/intersect_med_pmcid_holdings_20261210.py) verifies the archived #748 comparison and the dated two-host holdings. It checks each selected M1 body and its canonical record against the digests in the inventory. M5 body entries retain the inventory's verification. The per-key output includes every PMCID carrier and every additional DOI with a body at either cutoff. It retains the original MED flags and explicit URL field for each enrolled pair in those groups. It adds zero article requests and zero scientific assessments.

Supply `--med` with #748's full-local gzip, `--holdings` with the 19:04 bound-full JSON and `--library` with the local managed library root. Run once with a private `--out` for the control, reopen the stored result, then run with `--pilot` referring to that control and a fresh `--out`. The control's retained XML has independently verified DOI, PMID and PMCID identifiers.

| Private input or output | SHA-256 |
| --- | --- |
| #748 exact MED census | `edc84b4c8743f496e5e3997d6c2ffc487aa28161fbfaf3a67fdd20ddd87eef01` |
| 19:04 two-host inventory | `fee349a9080c23b73a20dc94d45f552dab43aa71175d7ff866a1599063f49f5c` |
| One-key control | `7ab59be05a37c27bfcaf3689ecaf62f0079a7935aee4e6b37922032f0ff8bacd` |
| Complete comparison | `455275433b69fbd4bc075061be441dc39598363dfd0d4c09edac2a28216d376b` |
