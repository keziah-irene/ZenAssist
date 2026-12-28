"""Day 12 query rewriting: expand abbreviations and synonyms before searching.

    "cab to airport" -> "taxi OR cab OR ground transportation airport"

Rules only, no model call: the same question always gives the same query. Abbreviations are
expanded first, so their full form can then pick up synonyms (PTO -> paid time off ->
annual leave). Common words are dropped from a rewritten query, as in the example above.
A question that matches no rule is returned unchanged.
"""

import re
from collections.abc import Iterable

from app.models import MAX_QUESTION_LENGTH

# Words that say nothing about the topic but are in most questions. Also used by BM25.
STOPWORDS = frozenset(
    {
        "a", "an", "and", "any", "are", "as", "at", "be", "been", "but", "by", "can", "do",
        "does", "for", "from", "had", "has", "have", "how", "i", "if", "in", "into", "is",
        "it", "its", "me", "must", "my", "of", "on", "or", "our", "should", "so", "than",
        "that", "the", "their", "them", "then", "there", "they", "this", "to", "up", "was",
        "we", "were", "what", "when", "where", "which", "who", "will", "with", "would", "you",
        "your",
    }
)
# Abbreviations employees use that the policies spell out. Ones the policies use themselves
# (HR, IT, IST, BYOD) are left alone. Keys are lowercase.
ABBREVIATIONS = {
    "2fa": "multi-factor authentication",
    "a/c": "account",
    "acct": "account",
    "aup": "acceptable use policy",
    "coc": "code of conduct",
    "infosec": "information security",
    "mfa": "multi-factor authentication",
    "mgr": "manager",
    "os": "operating system",
    "po": "purchase order",
    "pr": "purchase request",
    "pto": "paid time off",
    "pwd": "password",
    "t&e": "travel and expense",
    "wfh": "work from home",
}
# Each group holds terms with the same meaning, in the order they are written to the query.
# Any of them (or its plural) in a question is replaced by the whole group.
SYNONYM_GROUPS = (
    ("taxi", "cab", "ground transportation"),
    ("hotel", "accommodation", "lodging"),
    ("flight", "airfare", "plane ticket"),
    ("expense claim", "reimbursement"),
    ("annual leave", "paid time off", "vacation", "holiday"),
    ("sick leave", "medical leave"),
    ("medical certificate", "doctor's note", "sick note"),
    ("work from home", "remote work", "telework"),
    ("outside India", "abroad", "overseas"),
    ("outside employment", "side job", "second job", "moonlighting", "moonlight", "freelance"),
    ("harassment", "bullying"),
    ("performance review", "appraisal"),
    ("appeal", "contest", "dispute"),
    ("probation", "trial period"),
    ("induction", "orientation"),
    ("manager", "supervisor", "boss"),
    ("vendor", "supplier"),
    ("quotation", "quote"),
    ("password", "passcode"),
    ("security incident", "security breach", "data breach"),
    ("personal device", "own device", "own phone", "own laptop"),
)
WORD_PATTERN = r"\d+(?:[.,]\d+)*(?!\w)|\w+(?:['-]\w+)*"


def _phrase_pattern(phrases: Iterable[str]) -> str:
    """Pattern matching any phrase as whole words, longest phrase first."""
    ordered = sorted(phrases, key=lambda phrase: (-len(phrase), phrase))
    return rf"(?<!\w)(?:{'|'.join(re.escape(phrase) for phrase in ordered)})"


GROUP_BY_TERM = {term.lower(): group for group in SYNONYM_GROUPS for term in group}
ABBREVIATION_RE = re.compile(_phrase_pattern(ABBREVIATIONS) + r"(?!\w)", re.IGNORECASE)
TERM_OR_WORD_RE = re.compile(
    rf"(?P<term>{_phrase_pattern(GROUP_BY_TERM)})s?(?!\w)|{WORD_PATTERN}", re.IGNORECASE
)


def expand_abbreviations(text: str) -> str:
    """Replace each known abbreviation with its full form."""
    return ABBREVIATION_RE.sub(lambda match: ABBREVIATIONS[match.group().lower()], text)


def expand_synonyms(text: str) -> str:
    """Replace each known term with its group, joined by OR, and drop common words.

    A group is written once, even if several of its terms are in the text. Text without a
    known term is returned unchanged.
    """
    parts: list[str] = []
    used: set[tuple[str, ...]] = set()
    for match in TERM_OR_WORD_RE.finditer(text):
        term = match["term"]
        if term:
            group = GROUP_BY_TERM[term.lower()]
            if group not in used:
                used.add(group)
                parts.append(" OR ".join(group))
        elif match.group().lower() not in STOPWORDS:
            parts.append(match.group())
    return " ".join(parts) if used else text


def rewrite_query(question: str) -> str:
    """Return the search query for `question`, with abbreviations and synonyms expanded.

    The question itself is returned if no rule applies, or if the rewritten query would be
    longer than a question may be.
    """
    text = question.replace("\u2019", "'")
    rewritten = expand_synonyms(expand_abbreviations(text))
    if rewritten == text or len(rewritten) > MAX_QUESTION_LENGTH:
        return question
    return rewritten
