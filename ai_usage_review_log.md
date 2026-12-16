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
