# AI Usage Review Log

Short version. The full entries for Days 1–14 are in git: `git show 5e0bf6d:ai_usage_review_log.md`.

| Day | AI-assisted work | What was checked | Defect found → fix | Status |
|-----|------------------|------------------|--------------------|--------|
| 1–2 | Folders, 8 synthetic policies, loader.py | Ran on 12 policies and bad files | Lost-device rule conflicted (24 h vs 1 h) → aligned to 1 h | Done |
| 3 | Pydantic models, settings, owner report | Valid and invalid cases | Import failed after loader.py moved → fixed | Done |
| 4–5 | FastAPI /health and /ask stub, more tests | Live curl; 32 tests passed | None in the app code | Done |
| 6 | OpenRouter client, temperature and model tests | Live runs; answers compared with policies | HTTP 402 because no max_tokens was set → 500 | Done |
| 7 | Prompts v1 and v2, compared on 10 questions | Scored by me: v1 27/30, v2 28/30 → v2 used | 9 scores were inconsistent → corrected | Done |
| 7 | .env check by AI | – | **2 API keys were printed in the AI chat** → both rotated, confirmed by me | Done |
| 8 | Validated JSON answers, one retry, safe fallback | 20 live questions: 20 valid, 17/17 citations right | Unescaped log IDs and 3 other validation gaps → fixed | Done |
| 9 | /ask and streaming, timeouts, retries | Mocked errors and live calls; no key in responses or logs | SDK waited up to 600 s and added its own retries → 30 s limit, SDK retries off | Done |
| 9 | Cost log, prompt caching, cost estimate | Logged tokens match API usage; about $0.24/month | Cached input is priced at the full rate, so cost is overstated | Done |
| 10 | Section chunks, embeddings, ChromaDB, search | 57 chunks, no duplicates on re-run; right clause first for 7 of 8 | Crashes on Python 3.15 → moved to 3.12 (.venv312) | Done |
| 11 | RAG answers, citations built in code, abstention | 15 questions run by me; cited answers compared with policies by AI | 14/15: Dubai clause not retrieved → new embedding model (BGE), 15/15 | Done |
| 11 | Async ingestion | Same stored result as sync | Slower on local files (338 vs 311 ms) → sync stays the default | Done |
| 12 | Hybrid, re-rank, rewrite and filter retrieval | AI-run, 15 hard questions: vector 14, hybrid 11, re-rank 13, rewrite 14, filter 14 | No variant beat vector search → vector stays the default | Done; expected chunks need a human check |
| 13 | 30-question golden dataset, dev/test split | AI-run checks; Q15–Q30 answers confirmed by me | First version did not match the guide → rebuilt | Done |
| 13 | Retrieval metrics, baseline vs improved | Test split: hit@4 1.00 for both; 5 questions worked by hand by AI, checked by me | Test questions too easy to show a difference | Done |
| 14 | Judged the 30 answers | Run by me with Haiku, then Nemotron: 30/30 faithful; AI read every claim check | Q14 is faithful but wrong (needs the owner lookup tool) | Done; Q14 fixed below |
| 14 | Rate limits and saved progress for the judge | 842 tests passed; retries and fallback tested with mocks only | A re-run overwrote the results → restored from git; runs now resume by default | Done |
| 14 | Judge checked against my hand labels | 10 real answers: 10/10 agree. 5 answers with a planted mistake: the judge caught 5/5; my first labels agreed on 2/5 | I missed 3 mistakes (A1, A3, A5) → labels corrected after AI explained them, so the final 15/15 is not fully independent | Done |
| 14 | Failure analysis and two fixes: policy owner added to the context, answer prompt v3 | Run by me with Haiku: owner questions 0/8 → 8/8; answers that say what the policy leaves open 2/7 → 6/7; 18 other questions unchanged | The first check for the prompt fix passed any "not found" → stricter check added | Done, categories confirmed by me; Q7 only partly fixed, needs clearer policy text |
| 14 | Faithfulness rerun and regression tests | Run by me with Nemotron: 29/30 faithful (30/30 before); undoing either fix makes the tests fail | Q9 judged unfaithful; I checked it: the answer is faithful, probably a judge error | Done |
| 14 | Judge prompt v2: rule for "the policy does not mention" statements | Tested with mocks only | – | **To do: run `eval/rejudge_v2.py`** (70 requests) |
| 14 | RAG logging, README section, judge limitations | 901 tests passed; logs hold no question, answer or policy text | Regenerated answers no longer matched my 10 hand labels → labelled answers frozen in their own file | Done |
| 15 | Tools `get_policy_owner` and `create_ticket` (mock, writes `tickets.jsonl`) | 928 tests passed; each tool run once by AI; Q14 owner and contact match the golden dataset | Policies have no contacts → added `config/policy_contacts.json`; 4 of 5 contacts are made up by AI | Done; contacts need a human check. Not connected to `/ask`; user confirmation not enforced in code |
| 15 | JSON schemas for both tools | AI checked them with a validator on 15 good and bad inputs | Descriptions did not clearly say when to use each tool → 4 descriptions rewritten | Done; tool choice not tested with a live model |
| 15 | Tool-use loop (`app/tool_loop.py`), separate from `/ask` | 953 tests passed; 7 cases in 6 live conversations run by AI with Haiku: right tool or no tool each time, asked before creating a ticket | None in the live runs | Done; each conversation ran once. Ticket confirmation depends on the prompt, and citations are not checked in code |
| 15 | Pydantic validation of tool arguments before any tool runs | 968 tests passed; 15 invalid inputs never reached a tool; 2 live conversations still work | Arguments that were JSON but not an object were sent back to the API unchanged → replaced with `{}` | Done; rejections tested with mocks only |
| 15 | Tool error handling, and a code check for invented ticket IDs and emails | 979 tests passed; 3 live conversations run by AI: unknown policy, failed ticket save and a request to guess were all explained, nothing invented | An unexpected error in a tool crashed the loop → now returned to Claude as an error | Done; other invented details (e.g. a wrong team name) rely on the prompt. Correction step tested with mocks only |
| 15 | 10-message tool-calling test (`eval/tool_calling_eval.py`) | 999 tests passed; one live run by AI with Haiku: 10/10 messages passed, 9/9 invalid requests rejected; AI compared the replies with the policies | No wrong replies found. The script could not connect when started by file path, cause unknown → run it with `python -m` | Done; each message sent once, invalid requests were scripted. Replies need a human check |
