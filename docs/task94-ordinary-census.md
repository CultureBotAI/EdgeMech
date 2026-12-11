# September ordinary-review census after Task94

Eight completed ordinary reviews bring the authored count from 221 to 229. There are 488 historical originals, one of which is also authored, and four additional originals with public completion metadata only. The combined ledger covers 720 distinct originals in the 16,044,752 eligible release rows.

The reader binds each public assessment, independent source check and runtime check to the matching physical release row. It carries forward the previous 712 records intact. All eight returned cases have six assessed axes, 19 required details and an observed outer exit of zero. Their exact outer finish times remain unknown. The source limits in the public return accompany each added record. This step adds zero formal, calibration or production credit.

Set `ROOT` to the private evidence directory, `CENSUS` to the September census directory, `RETURN` to the authenticated public final return and `OUT` to a private output directory. Run the pilot and verify its newly enrolled row before running the full join.

```sh
python scripts/adhoc/extend_ordinary_census_task94_20261211.py --root "$ROOT" --census "$CENSUS" --owner-return "$RETURN" --pilot --out "$OUT/pilot-229.json"
python scripts/adhoc/extend_ordinary_census_task94_20261211.py --root "$ROOT" --census "$CENSUS" --owner-return "$RETURN" --verified-pilot "$OUT/pilot-229.json" --out "$OUT/full-229.json"
```
