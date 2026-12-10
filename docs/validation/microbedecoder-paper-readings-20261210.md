# Reconcile article text for the September literature cohort

Of 463 original assertions attributed to literature in the frozen MicrobeDecoder cohort, 450 had an abstract or more extensive article text in the inspected sources. Six had an indexed excerpt of the publisher's summary. The remaining seven belonged to one 1959 article whose bibliographic identity was verified. These counts measure access to the assigned text. Scientific support still depends on the assertion, its strain and the paper's measurements. [Source identification](https://github.com/CultureBotAI/EdgeMech/pull/784) · [1959 citation](https://pubmed.ncbi.nlm.nih.gov/13805451/)

| Strongest access per distinct release occurrence | Count |
| --- | ---: |
| Previously verified article body | 18 |
| Specific article passages or tables read for comparison | 76 |
| Abstract | 356 |
| Indexed publisher-summary excerpt | 6 |
| Citation only | 7 |

In Bryant et al. (1958), Table 2 gives a lower value for lactate in *Ruminococcus flavefaciens* C94 than for each of the three acids described as principal products for its group. The article supports a qualitative lactate-production edge. The native major-products field makes a stronger claim. [Bryant et al., Table 2, p. 532](https://journals.asm.org/doi/pdf/10.1128/jb.76.5.529-537.1958#page=4)

The offline join validates the September row bytes and identities with the cohort loader. It reads the pinned citation index and a private, operator-maintained manifest of article readings. Each manifest entry supplies the DOI, exact physical ordinals, reading extent, URL and a relative path to a digest-checked note naming the originals. The tool can verify those bindings. A human reading establishes what the paper reports. A correction notice alone contributes no access to its underlying study. A separate jq calculation reconstructs both ordinal sets from the three inputs and counts the strongest access for each original.

Use the frozen cohort directory as `COHORT`, the pinned locator index as `INDEX` and the private source root as `B`. Select `ORDINAL` from one actual entry in the reading manifest `READINGS`. The tool reopens its saved pilot before producing the full ledger. Run the independent calculation in a newly created private output directory.

```sh
umask 077
reader=scripts/adhoc/join_microbedecoder_paper_readings_20261210.py
set -- --occurrences "$COHORT/occurrences.json" --locators "$INDEX" \
  --readings "$READINGS" --evidence-root "$B"
python "$reader" "$@" --ordinal "$ORDINAL" --out "$OUT/pilot.json"
shasum -a 256 "$OUT/pilot.json"
python "$reader" "$@" --verified-pilot "$OUT/pilot.json" --out "$OUT/ledger.json"
jq -n --slurpfile cohort "$COHORT/occurrences.json" --slurpfile index "$INDEX" \
  --slurpfile readings "$READINGS" --slurpfile ledger "$OUT/ledger.json" \
  -f scripts/adhoc/verify_microbedecoder_paper_union_20261210.jq > "$OUT/readback.json"
```

The two implementations agreed on all 463 row identities, all 456 covered ordinals and the seven remaining. The verified ledger SHA-256 was `7a843efdcd51735165085a6c230a8799f6c35b78ece3d5b3bd23c51bdccfb9db`. The independent readback was `fef6bba969daafb6b0955776b213c267b01a765675a6c269281edd396396bdb0`. Formal M5 assessment, calibration and production counts received zero additions.
