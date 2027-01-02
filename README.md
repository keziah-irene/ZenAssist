# ZenAssist – Enterprise Knowledge Assistant

## 1. Project Overview

ZenAssist is an AI-powered enterprise knowledge assistant developed for ZenCorp Industries.

It helps employees find answers to HR, IT and company policy-related questions using internal policy documents.

## 2. Problem Statement

ZenCorp's HR and IT helpdesks receive approximately 400 repetitive questions every week. Employees struggle to find information in existing policy documents.

ZenAssist aims to reduce repetitive helpdesk queries by providing accurate, source-backed answers.

## 3. Key Features

- Policy document ingestion
- Natural language question answering
- Retrieval-Augmented Generation (RAG)
- Source citations
- Policy owner lookup
- Helpdesk ticket creation with user confirmation
- Evaluation and security controls

## 4. Technology Stack

- Python
- FastAPI
- Claude API
- Pydantic
- Vector Database
- MCP
- Streamlit
- Docker
- GitHub Actions
- Microsoft Azure

## 5. Project Structure

- app/ – Application code
- data/ – Policy documents
- prompts/ – Prompt templates
- mcp_server/ – MCP tools
- eval/ – Evaluation scripts
- tests/ – Automated tests
- infra/ – Deployment configuration
- docs/ – Project documentation

## 6. RAG Module

The RAG module answers a question using only the policy documents, and cites the sections it used.

### How it works

```
question -> retrieve top 4 chunks -> build prompt -> Claude -> check reply -> answer with citations
```

1. **Retrieve:** find the 4 policy chunks closest to the question.
2. **Check relevance:** if the best score is below 0.55, reply "not found" without calling Claude.
3. **Build the prompt:** fill `prompts/answer_v3.txt` with the question and the chunks. Each chunk includes its policy's title and owner.
4. **Answer:** Claude returns JSON with the answer and the IDs of the chunks it used. An unusable reply is retried once, then replaced by "not found".
5. **Cite:** the code builds the citations from the chunk IDs. An ID that was not retrieved makes the reply unusable.

| File | Purpose |
|---|---|
| `app/rag.py` | Retrieves chunks and builds the prompt |
| `app/rag_answer.py` | Gets the answer from Claude and adds citations |
| `app/retrieval.py` | Searches the vector database |
| `app/retriever_switch.py` | Chooses the retriever set in `RETRIEVER` |

### Use it

Set `OPENROUTER_API_KEY` and `CLAUDE_MODEL` in `.env` (see `.env.example`), then load the policies into the vector database:

```
python -m app.ingestion
```

Ask a question from Python. This makes a paid model call unless you use a free model:

```python
from app.rag_answer import answer_with_rag

answer = answer_with_rag("How many days of annual leave do I get?")
print(answer.answer, answer.citations, answer.abstained)
```

The API uses the same function in `POST /ask` and `POST /ask/stream`.

### Settings

| Setting | Where | Value |
|---|---|---|
| Retriever | `RETRIEVER` in `.env` | `vector` (default), `hybrid`, `rerank`, `rewrite` or `filter` |
| Dry run | `DRY_RUN` in `.env` | `false` (default), or `true` to show the ticket that would be created without creating it |
| Chunks per question | `RAG_TOP_K` in `app/rag.py` | 4 |
| Lowest score to answer | `MIN_RETRIEVAL_SCORE` in `app/rag_answer.py` | 0.55 |
| Prompt | `PROMPT_PATH` in `app/rag.py` | `prompts/answer_v3.txt` |

### Errors

| Error | Meaning |
|---|---|
| `InvalidQueryError` | The question is empty, too short or too long |
| `VectorStoreNotFoundError` | The policies have not been loaded; run `python -m app.ingestion` |
| `PromptTemplateError` | The prompt file is missing or lacks a placeholder |
| `StructuredOutputError` | The model call failed |

### Logging

| Logger | Level | What is logged |
|---|---|---|
| `app.rag` | INFO | Number of chunks, best score, time taken (`vector`, `rewrite` and `filter` only) |
| `app.rag` | WARNING | No chunks were found |
| `app.rag` | DEBUG | Chunk IDs, prompt file and prompt length |
| `app.rag_answer` | INFO | Request ID, whether it abstained, confidence, number of citations, best score |

`logs/agent_decisions.jsonl` holds every agent decision: the message, intent, tool, arguments and result. It contains what users wrote, so keep it private. Replay the latest conversation, or one by its ID, without calling a model or running a tool:

```
python -m app.decision_log [conversation_id]
```

The messages in the table above never contain the question, the answer or policy text. INFO and DEBUG messages are hidden until logging is turned on, for example in a script:

```python
import logging

logging.basicConfig(level=logging.INFO)
```

### Evaluation

| Check | Before the fixes | After the fixes |
|---|---|---|
| Owner questions answered correctly | 0 of 8 | 8 of 8 |
| Unclear rules: gives the rule and says what it leaves open | 2 of 7 | 6 of 7 |
| Answers judged faithful | 30 of 30 | 29 of 30 |

Faithfulness is judged by another language model, which can be wrong and biased, so a person should review its verdicts. See `docs/judge_limitations.md`. The failures and fixes are in `docs/failure_analysis.md`.

```
python eval/faithfulness_eval.py    # judge the answers; continues a stopped run
python eval/judge_agreement.py      # compare the judge with the human labels; no model calls
```

### Tests

```
pytest tests/test_rag.py tests/test_rag_answer.py tests/test_failure_regressions.py
```

## 7. MCP Server

`mcp_server/server.py` lets MCP clients such as Claude Code use the policy documents through two read-only tools. It makes no model calls and needs no API key.

| The user asks | Tool |
|---|---|
| "What is the hotel limit?" | `search_policies` |
| "Who owns POL-FIN-001?" | `get_policy_owner` |
| "Who owns the travel policy?" | `search_policies` to find the ID, then `get_policy_owner` |
| "Create a ticket for my laptop" | None: the server cannot create tickets |

### `get_policy_owner`

**Purpose:** find the team that owns a policy and how to contact it. It does not return the policy's rules.

**Input**

| Name | Type | Required | Rules |
|---|---|---|---|
| `doc_id` | string | Yes | A policy ID such as `POL-HR-001`, at most 50 characters. Letter case and outer spaces are ignored |

**Output:** one object.

```json
{
  "doc_id": "POL-FIN-001",
  "title": "Travel and Expense Policy",
  "owner": "Finance Operations",
  "contact": "finance-ops@zencorp.example"
}
```

**Errors:** the ID has the wrong format, no policy has that ID, or the owner has no contact listed.

**Risks**

- It shows a team's contact address to anyone who can use the server.
- A guessed ID can return the owner of the wrong policy. Check `title` in the output.
- The contact comes from `config/policy_contacts.json`, so it is wrong if that file is out of date.

### `search_policies`

**Purpose:** find the policy sections closest to a question, or find a policy's ID. It returns policy text, not a written answer.

**Input**

| Name | Type | Required | Rules |
|---|---|---|---|
| `query` | string | Yes | 3 to 1000 characters, with at least one letter or number |

**Output:** a list of up to 4 sections, best first. The list is empty if nothing is relevant enough (best score below 0.55).

```json
{
  "result": [
    {
      "doc_id": "POL-FIN-001",
      "title": "Travel and Expense Policy",
      "section": "3.2",
      "text": "Hotel limit is Rs 6,000 per night in metro cities (Mumbai, Delhi, Bengaluru, Chennai, Hyderabad, Kolkata) and Rs 4,500 per night in all other cities.",
      "score": 0.81
    }
  ]
}
```

**Errors:** the query is empty, too short, too long or only symbols; the policies have not been loaded (run `python -m app.ingestion`); or the search is unavailable.

**Risks**

- It can return unrelated sections for an unclear question. Check that the text answers the question.
- Results are out of date if a policy changed after the last `python -m app.ingestion`.
- The policy text goes straight to the model, so instructions hidden in a policy file could influence it. Load only trusted documents.
- It shows every loaded policy to anyone who can use the server. Do not load restricted documents.

### Set it up in Claude Code

Replace `D:/ZenAssist` with your project folder:

```
claude mcp add zenassist-tools -e PYTHONPATH=D:/ZenAssist -- D:/ZenAssist/.venv312/Scripts/python.exe D:/ZenAssist/mcp_server/server.py
```

Type `/mcp` in Claude Code to check that it is connected. Claude Code starts and stops the server itself.

The server has no login, so run it only on your own computer. See `docs/day18_mcp_security.md` for the security review and `docs/day18_mcp_test_log.md` for the malformed input tests.
