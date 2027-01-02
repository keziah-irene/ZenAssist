# Day 18: MCP malformed input test log

- **Date:** 2027-01-02
- **Tested:** `mcp_server/server.py` (MCP SDK 2.4.1, Python 3.12.10)
- **Method:** 36 malformed or unusual calls sent to the real server over stdin/stdout, then 2 normal calls. Run once before the fixes and once after.
- **Result after the fixes:** 32 calls were rejected with a clear error and 4 were accepted (explained below). The server did not crash, logged no tracebacks, and answered both normal calls correctly afterwards.

## 1. `get_policy_owner(doc_id)`

| # | Input | Result | Status |
|---|---|---|---|
| 1 | Empty string | `doc_id must look like POL-HR-001.` | Pass |
| 2 | Only spaces | `doc_id must look like POL-HR-001.` | Pass |
| 3 | 10,000 characters (`PPP...`) | `String should have at most 50 characters` | Pass |
| 4 | `POL-HR-001` repeated 10,000 times | `String should have at most 50 characters` | Pass |
| 5 | `POL-` + 100,000 letters + `-001` (fits the pattern) | `String should have at most 50 characters` | **Failed at first**, pass after fix 1 |
| 6 | `HR-001` | `doc_id must look like POL-HR-001.` | Pass |
| 7 | `POL-HR-1` | `doc_id must look like POL-HR-001.` | Pass |
| 8 | `POL-HR-0001` | `doc_id must look like POL-HR-001.` | Pass |
| 9 | `POL_HR_001` | `doc_id must look like POL-HR-001.` | Pass |
| 10 | `POL-HR-001; DROP TABLE` | `doc_id must look like POL-HR-001.` | Pass |
| 11 | `../../.env` | `doc_id must look like POL-HR-001.` | Pass |
| 12 | Two IDs separated by a line break | `doc_id must look like POL-HR-001.` | Pass |
| 13 | `POL-HR-001` + null character | `doc_id must look like POL-HR-001.` | Pass |
| 14 | `POL-HR-` + Arabic digits | `doc_id must look like POL-HR-001.` | Pass |
| 15 | `POL-HR-999` (valid format, no such policy) | `No policy found with ID POL-HR-999.` | Pass |
| 16–18 | `null`, `123`, `["POL-HR-001"]` | `Input should be a valid string` | Pass |
| 19–20 | Argument missing, or named `id` | `Field required` | Pass |
| 21 | Valid ID plus an unknown argument | Accepted; the extra argument is ignored | Accepted |

## 2. `search_policies(query)`

| # | Input | Result | Status |
|---|---|---|---|
| 22 | Empty string | `Question must not be empty` | Pass |
| 23 | Only spaces | `Question must not be empty` | Pass |
| 24 | `ab` | `Question must be at least 3 characters` | Pass |
| 25 | 1,001 characters | `Question must be at most 1000 characters` | Pass |
| 26 | 1,000,000 characters | `Question must be at most 1000 characters` | Pass |
| 27–29 | `?????`, null characters, emoji | `Question must contain letters or numbers` | **Failed at first**, pass after fix 2 |
| 30–32 | `null`, `123`, `["hotel"]` | `Input should be a valid string` | Pass |
| 33 | Argument missing | `Field required` | Pass |
| 34 | 1,000 × `x` (longest allowed) | Accepted; returns unrelated sections | Accepted, see limits |
| 35 | `'; DROP TABLE policies; --` | Accepted as plain search text; returns unrelated sections | Accepted, see limits |
| 36 | Valid question plus `top_k: 9999` | Accepted; `top_k` is ignored and 4 sections are returned | Accepted |

## 3. Defects found and fixed

| Fix | Defect | Change |
|---|---|---|
| 1 | A 100,000-character ID that fits the pattern was accepted as valid, and the error repeated all of it | `doc_id` is limited to 50 characters |
| 2 | Queries with only symbols returned unrelated policies as if they matched | The query must contain a letter or number |

## 4. Known limits

- Nonsense made of letters still gets results, because its score is just above the 0.55 relevance limit. This limit is shared with `/ask` and already known to let some unrelated questions through. The client should check that the returned text answers the question.
- Unknown arguments are ignored, not rejected. They have no effect.
- Wrong types and over-long IDs return the SDK's own error text, which is more technical than ours. It does not repeat the input.

## 5. Automated tests

`tests/test_mcp_server.py` covers the rejected input types above, including both fixes: 44 passed. `ruff check .` and `mypy .` are clean.

```
pytest tests/test_mcp_server.py
```
