# September GTDB generating inputs

The September transform used the two retained GTDB taxonomy tables. Protected snapshots taken before and after the transform independently record the same complete files. The verified producer at revision `1408e709` opened those two filenames. Its contemporaneous log names the input directory and records 878,998 bacterial and 22,343 archaeal assemblies. This is generating-run evidence from the protected build and its receipts. There is no operating-system file-open trace in this comparison.

All 901,341 versioned assembly-to-species pairs occur exactly once under the GTDB producer and its September predicate and relation in the historical 1,471,034-row producer file. Each pair agrees with the terminal species in the protected taxonomy input. The checked September comparison in [#776](https://github.com/CultureBotAI/EdgeMech/pull/776) independently agrees with that same complete set. This establishes equality for the assembly, species, producer, predicate and relation. The physical byte hashes identify the whole producer member and the original release control separately.

| Evidence | September result |
| --- | --- |
| Archaeal taxonomy | 3,184,076 bytes, SHA-256 `f20b8005ba2e0363ae00a3169211155f6b869787f6053a43e2558ced18acd844` |
| Bacterial taxonomy | 126,350,766 bytes, SHA-256 `12de91fa3b1267cc2aeec843d6b9382aa98175b1e1d64804095eb09db80b3c4f` |
| Historical GTDB producer edges | SHA-256 `c1df2471e5482cbf42bba2b765610dc83c237f5756263b4e1372c732fd976dc1`, matched before and after merge admission |
| Dated release archive | SHA-256 `158e7131025c7941ae98d70af5ca14d6efb69857ed019f7f61fa9b44279b2345`, matched the completed merge receipt |

The historical freshness algorithm hashed the declared NCBI taxdump plus seven shared mapping and profile files. The archived code and curation reproduced the saved data digest `d336a0b343e21a725c50b230d4173b277e722becad294e5750d0465736d3e76d`. The same algorithm using the December 10 checkout returned `254ce14b32d3a9389730998c5f520cf1f99831612b738894392b5129d523d97e`. The two changed shared inputs were `prefixmap.json` and `foodon_model_dispositions.tsv`. GTDB’s taxonomy hashes come from the separate protected snapshots. The whole historical freshness command exited 1, and the GTDB row in its output was `FRESH`.

Use the historical KG Python environment to invoke `scripts/adhoc/verify_gtdb_historical_inputs_20261210.py`. Supply `--historical` for the checkout at `1408e709`, `--kg` for the original production checkout, `--rebuild` for the September 29 production-rebuild directory, and `--release-manifest` for the September manifest. First supply the checked #776 pilot via `--membership` and a fresh private `--out`. Reopen the saved pilot before supplying it as `--verified-pilot` alongside the #776 full membership report and a new output path. The comparison reads retained source files. Individual scientific review and production credit each increase by zero.
