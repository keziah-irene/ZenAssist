# CLAUDE.md – ZenAssist Project Instructions

## Project Purpose

Build ZenAssist, an enterprise knowledge assistant that answers employee questions using internal company policy documents.

## Technology Stack

- Python 3.12, in the `.venv312` virtual environment
- FastAPI and Pydantic
- Claude models through the OpenRouter API (`claude_client.py`)
- ChromaDB vector store with local embeddings
- MCP server for read-only policy tools
- Pytest, Ruff and mypy

## Project Structure

- `app/`: backend application (API, router, RAG, tools, logging)
- `claude_client.py`: the only place that calls the model API
- `loader.py`: reads the policy files
- `mcp_server/`: read-only MCP tools
- `prompts/`: versioned prompt templates
- `config/`: model prices and policy contacts
- `data/policies/`: synthetic policy documents
- `eval/` and `experiments/`: evaluation scripts, which make paid model calls
- `tests/`: automated tests
- `docs/`: documentation and results; start with `docs/architecture.md`
- `infra/`: deployment files

## Commands

Run these from the project folder. Use the Python in `.venv312`, not the system Python.

```
.venv312/Scripts/python -m pytest                      # all tests, about 45 seconds
.venv312/Scripts/python -m pytest tests/test_rag.py    # one test file
.venv312/Scripts/python -m ruff check .                # linting
.venv312/Scripts/python -m mypy .                      # type checking
.venv312/Scripts/python -m app.ingestion               # load the policies into ChromaDB
.venv312/Scripts/python -m uvicorn app.main:app        # start the API
```

## Automatic Checks

Set up as hooks in `.claude/settings.json`. The scripts are in `.claude/hooks/`:

- **After each file edit:** `check_edited_file.py` runs Ruff on the edited Python file.
- **When Claude finishes:** `check_project.sh` runs Ruff and all tests, if any file they depend on has changed.

If a check fails, fix the cause. Never skip, delete or weaken a test, or turn off a hook, to make a check pass. The hooks do not run mypy, so run it after changing Python code.

## Coding Standards

1. Use Python for backend development.
2. Use type hints on all functions.
3. Write small, reusable functions with meaningful names.
4. Separate application logic by responsibility.
5. Handle exceptions properly. Errors shown to users must not contain file paths, keys or provider messages.
6. Avoid unnecessary code duplication.
7. To change a prompt, add a new version (such as `answer_v4.txt`) and keep the old one.

## Testing Rules

- Write pytest tests for new functionality.
- Test both successful and failure scenarios.
- Tests must not call the real model API. Use mocks.
- Do not accept generated code without running it.

## Security Rules

- Never hardcode API keys or credentials.
- Never read out, print or commit `.env`.
- Use synthetic data only.
- Never expose sensitive information in logs. `logs/` contains what users wrote, so never commit it.
- Create a ticket only after the user clearly says yes. Code must check this, not a prompt.

## Development Guidelines

- Ask before running anything that makes paid model calls, such as the scripts in `eval/`.
- Explain the purpose of generated code.
- Review changes before accepting them.
- Do not modify unrelated files.
- Keep functions simple and maintainable.
- Record AI-assisted work in `ai_usage_review_log.md`. Do not say that a person checked something unless they did.
