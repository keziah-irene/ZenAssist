"""ZenAssist FastAPI application."""

from fastapi import FastAPI

from app.models import Answer, Question

app = FastAPI(title="ZenAssist")

STUB_ANSWER = Answer(
    answer="[stub] Not implemented yet.",
    citations=[],
    confidence="low",
    abstained=True,
)


@app.get("/health")
def health() -> dict[str, str]:
    """Report that the service is running."""
    return {"status": "ok"}


@app.post("/ask", response_model=Answer)
def ask(question: Question) -> Answer:
    """Answer an employee question. Returns a fixed stub until answering is implemented."""
    return STUB_ANSWER
