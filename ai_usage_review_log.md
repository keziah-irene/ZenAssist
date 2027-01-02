# AI Usage Review Log

Short version. The full entries are in git: Days 1–13 in `git show 5e0bf6d:ai_usage_review_log.md`, Days 14–18 in `git show 5f0c124:ai_usage_review_log.md`.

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
| 12 | Hybrid, re-rank, rewrite and filter retrieval | AI-run, 15 hard questions: vector 14, hybrid 11, re-rank 13, rewrite 14, filter 14 | No variant beat vector search → vector stays the default | Done; expected chunks checked by me, 2027-01-01 |
| 13 | 30-question golden dataset, dev/test split | AI-run checks; Q15–Q30 answers confirmed by me | First version did not match the guide → rebuilt | Done |
| 13 | Retrieval metrics, baseline vs improved | Test split: hit@4 1.00 for both; 5 questions worked by hand by AI, checked by me | Test questions too easy to show a difference | Done |
| 14 | Judged the 30 golden answers; judge checked against my hand labels | Run by me: 30/30 faithful. Judge caught 5/5 planted mistakes | I missed 3 of the 5 → labels corrected after AI explained them, so that check is not fully independent | Done |
| 14 | Failure analysis; policy owner added to the context, prompt v3 | Run by me: owner questions 0/8 → 8/8; unclear rules 2/7 → 6/7 | One reply was cut off at 500 tokens → limit 1,000 | Done; v3 kept over v4. Q7 is a documented limitation, agreed by me |
| 14 | Judge prompt v2, regression tests, RAG logging, README | Run by me: 30/30 faithful with v2; logs hold no question or policy text | v1 judged Q9 wrongly → rule added in v2. A re-run overwrote results → runs now resume | Done; each answer judged once |
| 15 | Tools `get_policy_owner` and `create_ticket` (mock), schemas, argument validation | 15 invalid inputs never reached a tool | Policies have no contacts → `config/policy_contacts.json` added | Done; synthetic contacts accepted by me |
| 15 | Tool-use loop and error handling | Live by AI: 10/10 messages passed, 9/9 invalid requests rejected; replies checked by me | A tool error crashed the loop → now returned to Claude | Done; each message sent once |
| 16 | Workflow vs agent comparison, intent classifier, router | Live by AI: 54/54 intents right; router 15/15 in 3 runs | "Please raise a ticket" and "WFH" went the wrong way → prompt rules added | Done; fixed workflow chosen. AI wrote most test messages; the 15 expected results were checked by me |
| 16 | Claim approval requests | R10 checked live by AI | R10 was expected to be refused but gave a ticket → I decided a ticket is right; the reply now says ZenAssist cannot approve claims | Done; found by keywords, so some wordings are missed |
| 17 | Conversation memory and two-step tickets (proposal, then a clear "yes") | Live by AI: earlier facts recalled; no ticket without a yes | Claude said to confirm a dropped proposal → prompt fixed | Done; memory is not saved after a restart |
| 17 | Safety controls: 5 tool calls per message, 3 tickets per hour, tool allow-list, dry run, decision log | 1241 tests passed; unsafe inputs tried live by AI, allow-list tested offline only | The old limit counted rounds, not calls → fixed. A fake password was logged → now masked | Done; no sign-in, so users share one limit. Unusual passwords can still be logged |
| 18 | MCP server with two read-only tools, registered in Claude Code | Both tools called live by AI; `create_ticket` is not available | The given command failed (wrong Python, `app/` not found) → registered with `.venv312` and `PYTHONPATH` | Done; SDK v2 calls FastMCP `MCPServer` |
| 18 | MCP security review, malformed input tests, README tool docs | 1301 tests passed, 2 skipped; 36 malformed calls by AI: 32 rejected, 4 harmless ones accepted | A 100,000-character ID and symbol-only queries were accepted → both now rejected | Done; whether Claude picks the right tool by itself is not tested yet |
| 19 | Architecture diagram and data flow for a policy question and a ticket request (Mermaid) | Traced from the code by AI; all 3 diagrams rendered in Edge. The two flows were not run live | Router arrows passed behind other boxes → chat parts grouped; one arrow still clips a box corner | Done; not yet checked by me. Shows that there is no web UI and that `/ask` does not use the router |
| 19 | Model selection table with Day 6, 9 and 16 cost and latency | Figures taken by AI from the project's reports and usage log; missing ones marked "Not measured" | The task expected a capable model for answers, but every app step uses Haiku → documented as it is. Reason added by me: no Claude API key, and OpenRouter limits ran out | Done; not yet checked by me. Sonnet not tested with policy text. Day 9 latency comes from a log that is not committed |
