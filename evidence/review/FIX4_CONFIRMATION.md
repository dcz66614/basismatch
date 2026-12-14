# FIX-RR2 confirmation by Astra

Candidate main `02fa831249708ec443f393bad26008247e73e93d`. Local synthetic data only. STILL OPEN means independent closure evidence is incomplete. Neither open rating asserts a reproduced defect.

## Checks

- `.venv/bin/python -m pytest -q` passed 1,841 tests in 39.67 seconds, including the candidate integration tests.
- `PYTHONPATH=src .venv/bin/python scripts/validate_presets.py` passed 7/7 through both entry points. BM-A, B, D and G stayed RECONCILED, C stayed MISMATCH_UNRESOLVED and E and F stayed MATCH_DECLARED.
- For RR2-02 through RR2-05 I replayed the BM-F cases from rereview2_probes.py separately because the script asserts historical outcomes. I used separate git archives of each direct parent's src, schemas and examples, with each tree's src on PYTHONPATH in a fresh process. I ran run_audit_data twice per input and compared input_sha256. I used Draft 2020-12 validation for the single-valued JSON objects. Classes refer to the gate addendum.

## RR2-01 · 6257f57 · Class 6 · STILL OPEN

The candidate suite passed including test_io.py and test_privacy.py. I did not independently replay the masking probe, exercise the requested URL and report echo variants, or run the locking tests on 2241af2 and FIX-2f c6887c1. The merge message's historical count is unverified here.

## RR2-02 · fd634e9 · Classes 1 and 5 · CONFIRMED CLOSED

Parent 0cc59c3 returned MATCH_DECLARED for EUR then USD and UNKNOWN for USD then EUR in strategy currency. Candidate returned INVALID in both orders. Identical repeated frequency, target.compounding, strategy.calendar_id and whole series, strategy and benchmark members all changed from MATCH_DECLARED to INVALID. The series objects accompany the CSV rows in this fixture. All eight inputs had stable digests across repeated runs within each tree.

## RR2-03 · 3229f73 · Class 1 · CONFIRMED CLOSED

Parent fd634e9 accepted schema_version alone as MATCH_DECLARED. Candidate returned INVALID. Both keys together and a wrong schema literal were INVALID on both trees. The candidate schema rejected all three. Direct ContractFile construction with schema_version succeeded and all presets loaded.

## RR2-04 · f3339ef · Classes 2, 3 and 5 · CONFIRMED CLOSED

Parent 3229f73 allowed omission in the schema and returned MATCH_DECLARED. Candidate target.required includes compounding and omission returned INVALID. Both trees rejected arithmetic. I accept INVALID. Book §5.3 requires the target declaration. Without it the contract fails the structural check in plan §4.4 item 1, before item 2 considers UNKNOWN for missing or ambiguous metadata. Defaulting to geometric would supply an undeclared target.

## RR2-05 · e7ce71e · Class 3 · CONFIRMED CLOSED

Parent f3339ef rejected empty and three-space strategy labels despite schema acceptance. Candidate returned MATCH_DECLARED for both, as well as null and omission. Integer 1 was INVALID. All five candidate verdicts agreed with schema validity.

## RR2-06 · 2241af2 · Class 4 · STILL OPEN

The candidate integration tests passed. I did not independently replay the diagnostic probe or verify exception chains across parse_contract_json, parse_returns_csv, load_bundle and run_audit, or establish fail-before on e7ce71e. Value-free behavior across all entry points remains unconfirmed.

## Completion · independent privacy replay

These results supersede the two provisional ratings above. I ran fix4_privacy_tests.py from separate git archives with each archive as the working directory, PYTHONPATH=src and the checkout's .venv/bin/python. Pass 01 or 06 to select a finding. The default runs both and exits nonzero on any failed case. Candidate main was 02fa831. No production files changed.

### RR2-01 · STILL OPEN

| Tree | Cases | JSON marker hits | CSV marker hits | Missing query names | Failed cases |
| --- | ---: | ---: | ---: | ---: | ---: |
| FIX-2f c6887c1 | 73 | 55 | 0 | 0 | 55 |
| Direct parent 2241af2 | 73 | 49 | 0 | 0 | 49 |
| Candidate 02fa831 | 73 | 0 | 0 | 6 | 6 |

The 12 inputs covered three fields on each side. All 72 normalized exports matched clean BM-F. The additional strategy calendar_id mismatch produced the masked file parameter in differences and no CSV. Ordinary query and fragment controls passed 12/12, userinfo masking 6/6 and guide URL retention 6/6. Counts here use this independent matrix.

Marker removal passed 73/73. Parameter names survived in 25/31 masked query cases. All six nested URL echoes became the single token `[redacted-path]`, removing `next=` as well. I applied the requested name preservation rule to nested values too. This is a preservation failure only.

### RR2-06 · STILL OPEN

| Entry point | Cases | Failed on e7ce71e (2241af2^) | Failed on 02fa831 |
| --- | ---: | ---: | ---: |
| parse_contract_json | 4 | 3 | 0 |
| parse_returns_csv | 2 | 2 | 2 |
| load_bundle | 6 | 5 | 2 |
| run_audit | 6 | 0 | 0 |
| Total | 18 | 10 | 4 |

Currency, enum, unknown field and duplicate member went through JSON. Decimal and date went through CSV. Both combined entry points received all six. Parent failures comprised three direct strings and seven chains. Candidate direct exception strings passed 12/12 and audit warnings passed 6/6. Four of 12 candidate chains retained the marker for decimal and date through both CSV parsing and bundle loading. The check follows both __cause__ and __context__ even when traceback display is suppressed.

### Candidate regression checks

`.venv/bin/python -m pytest -q` passed 1,841 tests in 25.92 seconds. fix2f_privacy_tests.py ran 1,608 cases with zero SECRET or Private JSON hits and zero CSV marker hits, 264 preservation passes and 24 masked credential URLs.

## FIX-4b Astra confirmation

Candidate 842ecf8 includes a06858a and cc7d8b6. I ran the candidate's
fix4_privacy_tests.py against archived src and examples with PYTHONPATH=src,
selecting 01 on 2241af2 and 06 on e7ce71e. Pre-merge main b7c16f7 isolates
the residuals.

| Finding | Requested baseline failures | b7c16f7 failures | Candidate failures | Additional matrix failures |
| --- | --- | --- | --- | --- |
| RR2-01 · CONFIRMED CLOSED | 49/73 on 2241af2 | 6/73 | 0/73 | 0/36 |
| RR2-06 · CONFIRMED CLOSED | 10/18 on e7ce71e | 4/18 | 0/18 | 0/18 |

RR2-01 preserved all 31 query structures, including the six nested
parameters lost on b7c16f7. Across three fields on both sides, the additional
checks verified depth-two preservation, inner path masking, userinfo masking
at depths one and two, re-encoding of a sanitized %68ttps URL and whole-token
masking for unsupported nested FTP. All 36 normalized CSVs matched BM-F.

RR2-06 had three direct and seven chain failures on e7ce71e. Only decimal
and date chains through CSV parsing and bundle loading failed on b7c16f7.
The additional matrix exercised CSV decimal, date, header and excess-column
errors plus JSON duplicate member and invalid enum. All 12 parser and loader
exceptions passed direct checks and traversal of both `__cause__` and
`__context__` including suppressed contexts. All six audits returned INVALID
with marker-free warnings and no CSV. The two diagnostic matrices overlap.

```sh
PYTHONPATH=src .venv/bin/python evidence/review/fix4_privacy_tests.py
PYTHONPATH=src .venv/bin/python evidence/review/fix4b_privacy_tests.py
.venv/bin/python -m pytest -q
```

Full suite passed 1,851 tests in 16.74 seconds.
