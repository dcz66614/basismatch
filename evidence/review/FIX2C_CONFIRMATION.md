# FIX-2c independent review by Astra

**STILL OPEN for confirmation.** No marker leak or P2 prose defect was observed in the checks run. The requested fresh adversarial matrix remains unverified. This verdict records a coverage gap, not a reproduced defect.

Tested main 128032faa9ca8fe2351bef5551c6ba926898041d containing 152fdd8 on p049-fix2c-confirm using local synthetic presets and Python 3.12.3.

## Results

- FIX-2b replay exited 0. All nine patterns returned zero in all four leak counters and passed the warning check. The replay covered 108 complete and 108 missing-base_currency metadata cases plus nine warnings.
- The candidate suite passed all 628 tests, including whole-report marker checks, normalized CSV comparisons, warning and required_evidence checks, and Streamlit AppTest preview, audit and evidence rendering without exceptions. The suite overlaps the replay. It includes comma and prose, multiple paths, field-start paths and quoted text.
- The new script passed 150 preservation cases. Six inputs across six fields, both sides and both report modes gave 144 cases, plus six paired warning and evidence cases. HTTP and HTTPS text survived byte-for-byte after JSON decoding. Prose including base/local and ratio 1/2 stayed intact. Every emitted CSV matched unmodified BM-F.
- No fresh adversarial path cases were generated. Mixed separators, adjacent URL and path without whitespace, brackets, NBSP, tabs, drive-relative, named-home and parent-relative cases remain outside this independent confirmation.
- On isolated a82fa5d with only the two candidate test files overlaid, 114 failed and 217 passed. Failures comprised 96 metadata matrix cases, nine warning and evidence cases, three UI cases and six other R-04 assertions.
- Against 1b55d0e all seven parsed reports matched exactly after removing the candidate's added waterfall.units value of decimal_return. A/B/D/G remained RECONCILED, C MISMATCH_UNRESOLVED and E/F MATCH_DECLARED.

## Replay from repository root

The parent run is expected to fail.

```bash
export PYTHONPATH=src STREAMLIT_BROWSER_GATHER_USAGE_STATS=false
py="$PWD/.venv/bin/python"
probe="$PWD/evidence/review/fix2b_variants.py"
d=$(mktemp -d)
mkdir "$d/base" "$d/parent"
git archive 1b55d0e | tar -xC "$d/base"
(cd "$d/base" && "$py" "$probe") > "$d/base.json"
"$py" "$probe" "$d/base.json"
"$py" evidence/review/fix2c_variants.py
"$py" -m pytest -q
git archive a82fa5d | tar -xC "$d/parent"
files="tests/integration/test_io.py tests/e2e/test_app_flow.py"
git archive 128032f $files | tar -xC "$d/parent"
(cd "$d/parent" && "$py" -m pytest -q --tb=no $files)
```

## Completion

**STILL OPEN.** The supplied privacy checks reproduced marker exposure in report JSON on 86e883c. The expected SECRET count was zero. Normalized CSV matched the unmodified preset whenever emitted.

| Revision | Cases | With SECRET | With Private | Failed |
| --- | ---: | ---: | ---: | ---: |
| 86e883c | 76 | 12 | 9 | 12 |
| a82fa5d (temporary git archive) | 76 | 15 | 9 | 15 |

Counts are per audit. Marker columns overlap. Four strategy inputs failed across label, source_name and fx_fixing on the current revision. The 51 strategy cases covered 17 inputs. Six benchmark checks, six missing-base_currency UNKNOWN checks and 13 preservation controls passed. HTTP and HTTPS preservation checks passed.

Run `PYTHONPATH=src .venv/bin/python evidence/review/fix2c_privacy_tests.py` from the repository root. Both revisions returned exit status 1. The FIX-2b replay against the 1b55d0e baseline passed with all nine patterns at zero. The full pytest suite passed all 628 tests.
