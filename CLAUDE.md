# CLAUDE.md – ZenAssist Project Instructions

## Project Purpose

Build ZenAssist, an enterprise knowledge assistant that answers employee questions using internal company policy documents.

## Technology Stack

- Python 3.11+
- FastAPI
- Pydantic
- Claude API
- Vector database
- Pytest

## Coding Standards

1. Use Python for backend development.
2. Use type hints wherever possible.
3. Write small, reusable functions.
4. Follow clean code principles.
5. Use meaningful variable and function names.
6. Separate application logic by responsibility.
7. Handle exceptions properly.
8. Avoid unnecessary code duplication.

## Project Structure

- app/: Backend application
- data/: Policy documents
- prompts/: Prompt templates
- mcp_server/: MCP tools
- eval/: Evaluation scripts
- tests/: Automated tests
- infra/: Deployment files
- docs/: Documentation

## Testing Rules

- Use pytest for testing.
- Write tests for new functionality.
- Test both successful and failure scenarios.
- Do not accept generated code without running it.

## Security Rules

- Never hardcode API keys or credentials.
- Never commit .env files.
- Use synthetic data only.
- Never expose sensitive information in logs.

## Development Guidelines

- Explain the purpose of generated code.
- Review changes before accepting them.
- Do not modify unrelated files.
- Keep functions simple and maintainable.

## Commands

Run tests:

pytest

Run linting:

ruff check .

Run type checking:

mypy .