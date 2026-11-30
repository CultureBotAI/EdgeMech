# Distinct current-runtime measurement validation

Issues #220/#228/#206; 2026-11-29 UTC. The new external measurement entry point reuses the reviewed inspector and bounded process runner. It does not change the frozen science package/source, retry setup, install dependencies, launch a reviewer or perform scientific SAVE/CHECK/scoring. Original setup remains failed; no new actual runtime measurement has executed at this source-validation boundary.

Exact helper SHA256 `d897e1074bd84d441b4dd75204a729b2b7feae0f9d7b33e0baef7526fbceb52e`; test SHA256 `108b7732dad58b6bc2c5c1898bc5336bfe469b9ada2695bbce151376ae36e3b3`.

| Evidence | Result |
|---|---|
| Complete offline suite | 2555 passed in518.04s; exit0; receipt475923615fd101c2046f16aedbc9a662d0d444bf06c7766c91daa3c0cb9692e4 |
| Coordinator focused suite | 32 passed in46.38s; exit0; receipte9065504452546c830e5aa6aaf5fdc0aaa94d02bc8d11d1e924a3325a96dbb80 |
| Independent focused suite | 32 passed in47.39s; exit0; receiptc23e113fac70688fbfa7d151ba9c037e1d8e27727f78712e3c9a6e421a11b31b |
| Repository lint | exit0; receipt6e428a0ff849b6f902bfb03182956f7a662c52e9ef91e83a6ce5eff49249c95e |
| Offline wheel/source distribution | exit0; receiptdae1d81ed9f15437ae9ed46edd2dcd38d2fd907bf79cb525e5ed2c83b0062d87 |
| Retained unchanged contract inputs | 16 verified at pinned CLAW4fad8df5; receipt842627da2588e82cfd6792a127aa6a37c8cae7a0686ef414512e5e19a564113c |
| New actual runtime observation | Not executed; requires exact independent plan/invocation and published-source gates |

The complete suite ran from12:17:28.993982 to12:26:07.792192 UTC. Complete stdout SHA2568a982e842adfca8048a476c46507f07e39b738055f82aa7089b0b368a6fdd4d3; stderr empty. All fixtures/cache/build state stayed in owned durable directories, with the complete-suite fixtures outside the tested repository. The build snapshot binds the exact code/tests; final validation/provenance text is separately reviewed.

Two pre-fix controls failed meaningfully in a fresh process: an unpinned original failed-probe receipt and a valid but changed original invocation were wrongly accepted. Both controls now pass. The initial25-test result, negative controls, initial lint failure and intermediate test-placement failure remain retained with their exact executed sources. [Findings and dispositions](science-clone-current-runtime-measurement-findings-20261129.md) were recorded before fixes. No live action was replayed to create evidence.

Independent source/test/privacy review passed at the exact helper/test pins; report SHA2564f63d062bce48bafe21a574207102189f96c2ab5cf40fca317c53a5213fecb78, completion6bf188a4971338ecaba3707993650694c0f19fb6fa99855506b096467fd09ff6. The private request/plan/invocation received conditional prospective acceptance. Final narrative/provenance publication review, exact published-head/CI verification and fresh immediate ownership/pin/absence checks remain required before any new measurement. The private plan binds603 frozen source entries,32 preserved inputs,14 runtime fields and16 contract expectations; it is a proposed observation, not evidence that the current installed clone has passed those checks.

All14 canonical files in the actual PR comparison base remain in scope for append-only verification. Original20initial pairs/10drafts, thresholds and historical evidence remain unchanged. Boundary4 separate-distribution choice is resolved; accepted historical verifier-return still has outerFAILED1/childUNKNOWN. Production0, all694 and A/B/cutoffnull remain; neither source validation nor a future runtime observation grants scientific readiness or merge/release permission.
