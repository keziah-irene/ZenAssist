"""Day 12 metadata filtering: search only one policy category when it is obvious.

    "What is the hotel limit?"       -> Finance
    "Can I expense a password app?"  -> no filter (Finance and IT both match)

A wrong filter hides the right policy completely, while no filter only leaves more chunks
to rank. So the category counts as obvious only if the question has keywords from exactly
one category, and words used by policies in several categories (laptop, vendor, approval,
manager, training) are deliberately not keywords.
"""

import re
from collections.abc import Iterable
from enum import StrEnum

from app.query_rewriting import expand_abbreviations


class PolicyCategory(StrEnum):
    """Categories a question can be filtered to."""

    FINANCE = "Finance"
    HR = "HR"
    IT = "IT"


# Stored 'category' metadata values (from the doc_id, e.g. POL-FIN-001) per category.
# Security incident reporting (SEC) is part of IT, so an IT question can still find it.
METADATA_VALUES: dict[PolicyCategory, tuple[str, ...]] = {
    PolicyCategory.FINANCE: ("FIN",),
    PolicyCategory.HR: ("HR",),
    PolicyCategory.IT: ("IT", "SEC"),
}
# Lowercase; a plural 's' also matches. Abbreviations are expanded before matching.
KEYWORDS: dict[PolicyCategory, tuple[str, ...]] = {
    PolicyCategory.FINANCE: (
        "airfare", "cab", "expense", "finance", "flight", "hotel", "invoice", "pol-fin",
        "procurement", "purchase", "quotation", "receipt", "reimburse", "reimbursed",
        "reimbursement", "taxi",
    ),
    PolicyCategory.HR: (
        "annual leave", "appraisal", "code of conduct", "conflict of interest", "core hour",
        "gift", "harassment", "holiday", "human resources", "induction", "maternity",
        "paid time off", "parental leave", "paternity", "performance review", "probation",
        "remote work", "sick day", "sick leave", "vacation", "work from home",
        "working from home",
    ),
    PolicyCategory.IT: (
        "byod", "data classification", "encrypt", "encrypted", "encryption",
        "information security", "malware", "multi-factor authentication", "passcode",
        "password", "personal device", "phishing", "pol-sec", "security incident", "software",
        "virus",
    ),
}
# Department names count only in capitals: 'it' is a common word and 'hr' can mean hour.
DEPARTMENT_NAMES = {PolicyCategory.HR: "HR", PolicyCategory.IT: "IT"}


def _keyword_pattern(keywords: Iterable[str]) -> re.Pattern[str]:
    """Pattern matching any keyword (or its plural) as whole words."""
    options = "|".join(re.escape(keyword) for keyword in keywords)
    return re.compile(rf"(?<!\w)(?:{options})s?(?!\w)", re.IGNORECASE)


KEYWORD_PATTERNS = {category: _keyword_pattern(words) for category, words in KEYWORDS.items()}


def names_department(question: str, category: PolicyCategory) -> bool:
    """True if the question names the department, e.g. 'HR'. Ignores all-capitals questions."""
    name = DEPARTMENT_NAMES.get(category)
    return bool(name and not question.isupper() and re.search(rf"\b{name}\b", question))


def detect_category(question: str) -> PolicyCategory | None:
    """Return the category of `question` if exactly one matches, else None."""
    text = expand_abbreviations(question)
    matches = [
        category
        for category, pattern in KEYWORD_PATTERNS.items()
        if pattern.search(text) or names_department(question, category)
    ]
    return matches[0] if len(matches) == 1 else None


def category_values(question: str) -> tuple[str, ...] | None:
    """Metadata values to filter on for `question`, or None to search every policy."""
    category = detect_category(question)
    return METADATA_VALUES[category] if category else None
