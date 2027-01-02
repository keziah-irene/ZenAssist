"""Day 11 RAG pipeline: retrieve policy chunks and build the prompt from them.

    chunks = retrieve_chunks(question)
    prompt = build_prompt(question, chunks)

All search work (question checks, embedding, ChromaDB query, ranking) is done by
app/retrieval.py. The answer rules live in prompts/answer_v3.txt, which is used
unchanged: only its {context} and {question} placeholders are filled in. v3 is v2 plus rule 7
(do not narrow or widen a rule); the evidence is in docs/fix_comparison.md.

Logs hold counts, scores, chunk IDs and timings, never question or policy text. Errors are
raised, not logged here: app/main.py logs them once.
"""

import logging
import re
import time
from collections.abc import Sequence
from pathlib import Path

from app.category_filter import category_values
from app.ingestion import DEFAULT_EMBEDDING_MODEL, DEFAULT_VECTOR_DB_DIR, Embedder
from app.query_rewriting import rewrite_query
from app.retrieval import SearchResult, clean_question, get_embedder, search
from app.settings import PROJECT_ROOT

logger = logging.getLogger(__name__)

# Separate from retrieval.DEFAULT_TOP_K (3), which the Day 10 search review relies on.
RAG_TOP_K = 4
PROMPT_PATH = PROJECT_ROOT / "prompts" / "answer_v3.txt"
PLACEHOLDERS = ("{context}", "{question}")
PLACEHOLDER_RE = re.compile("|".join(re.escape(name) for name in PLACEHOLDERS))
# The tags that separate data from rules in the prompts, e.g. </context>.
DELIMITER_TAG_RE = re.compile(
    r"<(?=\s*/?\s*(?:context|question|ticket_result|conversation_summary)\b)", re.IGNORECASE
)


class PromptTemplateError(Exception):
    """The prompt file is missing, unreadable or lacks a placeholder."""


def retrieve_chunks(
    question: str,
    store_dir: Path = DEFAULT_VECTOR_DB_DIR,
    embedder: Embedder | None = None,
    rewrite: bool = False,
    filter_category: bool = False,
) -> list[SearchResult]:
    """Return the RAG_TOP_K chunks most relevant to `question`, most relevant first.

    Each result has chunk_id, doc_id, section, text and score. Fewer are returned if
    the store holds fewer chunks. Raises the same errors as app.retrieval.search().

    With `rewrite`, abbreviations and synonyms are expanded before searching. With
    `filter_category`, only that category is searched if the question's category is obvious.

    The default embedder is always DEFAULT_EMBEDDING_MODEL, so a store built with another
    model is an error: its scores could not be compared with the abstention threshold.
    """
    started = time.perf_counter()
    query = rewrite_query(clean_question(question)) if rewrite else question
    chunks = search(
        query,
        top_k=RAG_TOP_K,
        store_dir=store_dir,
        embedder=embedder or get_embedder(DEFAULT_EMBEDDING_MODEL),
        categories=category_values(question) if filter_category else None,
    )
    if not chunks:
        logger.warning("Retrieval found no chunks; the vector store may be empty")
        return chunks
    logger.info(
        "Retrieved chunks. count=%d best_score=%.3f latency_ms=%d rewrite=%s filter_category=%s",
        len(chunks), chunks[0].score, round((time.perf_counter() - started) * 1000),
        rewrite, filter_category,
    )
    logger.debug("Retrieved chunk_ids=%s", [chunk.chunk_id for chunk in chunks])
    return chunks


def escape_delimiters(text: str) -> str:
    """Escape the tags in DELIMITER_TAG_RE so text cannot close its own data block."""
    return DELIMITER_TAG_RE.sub("&lt;", text)


def format_source(chunk: SearchResult) -> str:
    """'doc_id section - text', then the policy's title and owner if they are stored.

    The owner is only in the policy's front matter, not in any section, so without this line
    the model cannot answer who owns a policy.
    """
    entry = f"{chunk.doc_id} {chunk.section} - {chunk.text}"
    owner = chunk.metadata.get("owner")
    if not owner:
        return entry
    return f"{entry}\nPolicy: {chunk.metadata.get('title') or chunk.doc_id}. Owner: {owner}."


def format_chunk(chunk: SearchResult) -> str:
    """One context entry: chunk ID, then the source as in the prompt's examples.

    doc_id and section are kept separate because the prompt cites them as [doc_id section].
    """
    return f"[chunk_id: {chunk.chunk_id}]\n{escape_delimiters(format_source(chunk))}"


def assemble_context(chunks: Sequence[SearchResult]) -> str:
    """Join the chunks, in the order given, with a blank line between them."""
    return "\n\n".join(format_chunk(chunk) for chunk in chunks)


def load_prompt_template(path: Path = PROMPT_PATH) -> str:
    """Read the prompt file and check it has each placeholder exactly once."""
    try:
        template = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise PromptTemplateError(
            f"Could not read prompt file {path} ({type(error).__name__})"
        ) from error
    for name in PLACEHOLDERS:
        if template.count(name) != 1:
            raise PromptTemplateError(f"Prompt file {path} must contain {name} exactly once")
    return template


def build_prompt(
    question: str, chunks: Sequence[SearchResult], prompt_path: Path = PROMPT_PATH
) -> str:
    """Return the prompt with the chunks and the question filled in.

    Raises InvalidQueryError for an unusable question and PromptTemplateError for a
    bad prompt file. With no chunks the context is empty, so rule 2 (abstain) applies.
    """
    values = {
        "{context}": assemble_context(chunks),
        "{question}": escape_delimiters(clean_question(question)),
    }
    # One pass, so a literal "{question}" inside a policy is never filled in.
    prompt = PLACEHOLDER_RE.sub(
        lambda match: values[match.group()], load_prompt_template(prompt_path)
    )
    logger.debug(
        "Built prompt. template=%s chunks=%d characters=%d",
        prompt_path.name, len(chunks), len(prompt),
    )
    return prompt
