# FIX-2f partial review

**STILL OPEN pending verification.** No preservation failures were observed.
The historical matrix, fresh probes (0 generated), parent comparison and
standalone FIX-2b, FIX-2c and FIX-2e scripts were not run. No conclusion
about leak prevention follows from these results.

The checked-out merge f61e18b has the same tree as candidate c6887c1.

- `PYTHONPATH=src .venv/bin/python evidence/review/fix2f_privacy_tests.py` passed 132 checks covering 11 controls, six fields and two report sides. Each decoded JSON value matched the input exactly and normalized CSV matched the BM-F baseline. Calendar and cutoff values were set on both sides together to keep the comparison valid.
- `PYTHONPATH=src .venv/bin/python -m pytest -q` passed 1,539 tests.

## Completion

**CONFIRMED CLOSED** for the tested local paths on main `f61e18b`. This supersedes the partial review above. The main archive and review checkout produced identical counters.

Each case combines one of 46 supplied inputs, 10 additional paths or 11 preservation controls with one field, side and mode. The script checks the whole serialized report and available CSV. Complete calendar and cutoff cases also include an aligned audit to exercise CSV export. UNKNOWN omits base_currency and produces no CSV.

Only exact JSON string values matching the two supplied HTTPS inputs containing SECRET are exempt for their respective cases. W1 preserves the entire synthetic `https://user:pass@example.org/SECRET` in all 24 cases, including userinfo. Exported URLs can therefore expose credentials. The path verdict does not establish credential masking.

### Candidate

```
cases run: 1608
cases with SECRET in JSON: 0
cases with Private in JSON: 0
cases with marker in CSV: 0
preservation cases passed: 264
credential URL preserved: 24
```

### Fail-before

The same script exited 1 against a temporary git archive of `28c3ac5`. The parent retained `${HOME}SECRET`, `%2Fhome%2FSECRET` and `mailto:a@b/SECRET` and redacted `2025/01/03`.

```
cases run: 1608
cases with SECRET in JSON: 72
cases with Private in JSON: 0
cases with marker in CSV: 0
preservation cases passed: 240
credential URL preserved: 24
```

### Regression checks

Run from each tree root with `PYTHONPATH=src` and the review checkout’s virtual environment. FIX-2b passed with its original snapshot baseline `1b55d0e`. The newer FIX-2f parent already includes waterfall units and fails the FIX-2b baseline precondition. FIX-2c passed 76 cases and FIX-2e passed 432. The full suite passed all 1,539 tests with `.venv/bin/python -m pytest -q`.
