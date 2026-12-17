# AI Usage Review Log

| Day | Task | Prompt (summary) | AI output (summary) | What I checked | Defect found | Fix / evidence | Status |
|-----|------|------------------|---------------------|----------------|--------------|----------------|--------|
| 1 | Project structure | Create folders only, no files | 9 empty folders created | Folder list matches plan | None (empty folders not tracked by git) | Noted; no .gitkeep added | Done |
| 2 | Policy docs | Create 8 synthetic policies like existing 4 | 8 short .md policies, same front matter format | Synthetic data only; consistent with existing docs | Lost-device rule conflicted (24h vs 1h) | AUP aligned to POL-SEC-001 | Done |
| 2 | Rename policies | Rename files to doc_id | 12 files renamed to POL-xxx.md | File names match doc_id | None | `ls data/policies` | Done |
| 2 | loader.py | Load .md/.json, output metadata as JSON | loader.py with 6 output fields | Ran on 12 policies + test JSON | ruff/mypy not installed | 12 records returned | Done |
| 2 | Error handling | Empty file, bad extension, invalid JSON, no front matter | Skips file, reports reason, no crash | Tested each case in temp folder | None | All bad files skipped with reason | Done |
| 2 | Follow-ups | char_count, sort by doc_id, ignore hidden; add policy.xlsx | Sort + hidden-file skip added; xlsx test file | Sort order, hidden skip, xlsx skip | char_count already existed; xlsx is placeholder | Test run output | Done |
| 2 | Code explanation | Explain each function | Purpose of each function | Matches code | None | N/A | Done |
| 3 | models.py | Document, Question, Answer models; reject blank strings | Pydantic v2 models with blank/whitespace checks | 15 valid/invalid cases | Pydantic install failed (network); Field(min_length) may count spaces | Installed via `python -m pip`; custom min-length check | Done |
| 3 | Validation rules | Citations required unless abstained; confidence low/medium/high | model_validator + Literal | Valid/invalid answers tested | None | Test run output | Done |
| 3 | settings.py, .env.example | Load CLAUDE_MODEL, ANTHROPIC_API_KEY, data path from env | Settings class; CLAUDE_MODEL added to .env.example | Env vars, .env file, missing key; .env git-ignored | Empty-key message unclear; whitespace key accepted | Noted, not fixed | Done |
| 3 | document_report.py | Install pandas; docs and total chars per owner | pandas groupby table by owner | Ran on 12 policies + empty folder | Import failed (loader.py moved to tests/); `tests/loader` invalid syntax | Import fixed; counts total 12 | Done |
| 3 | test_load_documents.py | Load policies, validate with Document.model_validate() | Script + pytest test; prints docs, reports errors | 12 valid; bad records tested | Loader has no `type` field required by Document | `type` added from file extension in test | Done |
| 3 | test_models.py | 10 pytest cases for Answer (5 valid, 5 invalid) | 10 tests, each invalid checks exact error | `pytest -v`: 9 passed, 1 xfailed | Citation doc_id/section rule not in model; no output with `python test_models.py` | Rule 4 marked xfail; run via pytest | Open (rule 4) |
| 3 | Git history | Check git log | Found loader.py move in commits | Commit history vs files | None | `git log --stat` | Done |
| 4 | app/main.py | FastAPI app; GET /health, POST /ask stub using existing models | /health + /ask (Question in, Answer out) | Live curl: 200 valid, 422 blank/short/empty asked_by | httpx install failed (network); install stopped, done manually | curl output | Done |
| 4 | test_api.py | Test /health, /ask valid, /ask empty; check status + JSON | 3 TestClient tests | `pytest`: 3 passed, 1 warning | httpx deprecated (use httpx2) | Warning noted | Open (httpx2) |
| 4 | GitHub PR + merge | Draft PR description from branch diff; no invented results | PR description with real test results | Diff vs main; full suite 13 passed, 1 xfailed | requirements.txt saved as UTF-16 (from suggested `pip freeze >`) | PR #15 merged; still UTF-16 on main | Open (encoding) |
| 5 | New tests | Find test gaps; add loader, model, API tests | 15 tests added (tmp files, Document/Question, /ask 422 cases) | `pytest`: 32 passed, 1 xfailed | Pass-count estimate wrong (28 vs 32) | No app code changed | Done |
| 5 | XFAIL review | Why citation test is XFAIL | citations is list[str]; no doc_id/section model | Actual error: string_type | Rule 4 not in models.py | Not fixed | Open |
