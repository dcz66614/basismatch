# P049 FIX-2e independent confirmation · Astra

**R-04 STILL OPEN** on main `e0bfce1d9bf1c8fffd7836746f70311b8995f4a9` under the supplied §7.3 marker criterion.

The sole failing input was `${HOME}SECRET`. With no separator after the brace, the exporter returned the entire string unchanged in all 12 combinations. The two regular BM-F reports for `fx_fixing` also repeated the value in the differences, giving 14 JSON occurrences. Both supplied braced forms with separators passed.

| Revision | Cases | Failed cases | JSON SECRET | JSON Private | CSV marker hits |
|---|---:|---:|---:|---:|---:|
| 8367945 | 432 | 204 | 238 | 0 | 0 |
| e0bfce1 | 432 | 12 | 14 | 0 | 0 |

[The script](fix2e_privacy_tests.py) runs 26 path inputs and 10 preservation controls (including an additional HTTP control) across label, source_name and fx_fixing on each side, with and without base_currency. All 120 preservation checks passed on both revisions. The count excludes the exact preserved URL string `https://example.org/x,/home/SECRET/y` per [FIX-2d](FIX2D_CONFIRMATION.md). Each revision produced 216 unchanged normalized CSVs and no CSV for the 216 UNKNOWN cases.

## Reproduction

Run from the candidate root. Both FIX-2e invocations exit 1 on marker failures. FIX-2b requires its historical baseline before waterfall units were added.

```sh
root=$PWD
py=$root/.venv/bin/python
review=$root/evidence/review
export PYTHONPATH=src
tmp=$(mktemp -d)
git archive 8367945 | tar -x -C "$tmp"
(cd "$tmp" && "$py" "$review/fix2e_privacy_tests.py")
"$py" "$review/fix2e_privacy_tests.py"
mkdir "$tmp/old"
git archive 1b55d0e | tar -x -C "$tmp/old"
(cd "$tmp/old" && "$py" "$review/fix2b_variants.py" > baseline)
"$py" "$review/fix2b_variants.py" "$tmp/old/baseline"
"$py" "$review/fix2c_privacy_tests.py"
unset PYTHONPATH
.venv/bin/python -m pytest -q
```

FIX-2b passed all nine path variants. FIX-2c passed 76/76. Pytest passed 729/729 in 9.81 seconds.
