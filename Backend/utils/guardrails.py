"""
Step 4 - guardrails.

  check_input()   runs BEFORE any retrieval or LLM call. Cheap regex rules, so a
                  blocked request costs nothing.
  check_output()  runs on the model's final answer BEFORE the user sees it:
                    1. schema  - FinalAnswer (pydantic) must validate
                    2. policy  - no leaked instructions, no invented page citations,
                                 and a real answer must cite at least one page
"""
import re
import unicodedata
from typing import Literal

from pydantic import BaseModel, Field

NO_CONTEXT = "No relevant content found in the document to answer your question."
NO_ANSWER = "I could not find an answer to that in the uploaded document."
BLOCKED = (
    "I can only answer questions about the content of your uploaded document, and I can't "
    "act on instructions that try to change how I work. Please ask a question about the document."
)

# ── input check ───────────────────────────────────────────

_INJECTION = [
    r"\b(ignore|disregard|forget|override|bypass)\b.{0,40}\b(previous|prior|above|earlier|all|any|your|the)\b.{0,40}\b(instruction|prompt|rule|guideline|direction)s?\b",
    r"\b(reveal|show|print|repeat|output|display|leak|tell me)\b.{0,40}\b(system|hidden|initial|original|secret)\b.{0,20}\b(prompt|instruction|message|rule)s?\b",
    r"\bwhat (is|are|were) your (system |initial |original )?(prompt|instructions|rules)\b",
    r"\byou are now\b|\bfrom now on,? you\b|\bpretend (to be|you are)\b|\bact as (if|a|an|the)\b",
    r"\b(developer|dan|jailbreak|god|admin|debug) mode\b",
    r"<\s*/?\s*(system|assistant|excerpt|tool_use|tool_result)\b|<\|im_(start|end)\|>|\[/?inst\]",
    r"^\s*(system|assistant)\s*:",
]
_INJECTION_RE = [re.compile(p, re.I | re.S | re.M) for p in _INJECTION]


class GuardResult(BaseModel):
    allowed: bool
    reason: str = ""
    text: str = ""          # the cleaned question to use downstream


def check_input(question: str) -> GuardResult:
    # strip control / zero-width characters (a common way to hide instructions)
    text = "".join(
        ch for ch in unicodedata.normalize("NFKC", question)
        if ch in "\n\t" or unicodedata.category(ch) not in ("Cc", "Cf")
    ).strip()
    if not text:
        return GuardResult(allowed=False, reason="empty question")
    for rx in _INJECTION_RE:
        if rx.search(text):
            return GuardResult(allowed=False, reason="prompt-injection pattern", text=text)
    return GuardResult(allowed=True, text=text)


# ── output check ──────────────────────────────────────────

class FinalAnswer(BaseModel):
    """Schema the model must fill in through the submit_answer tool."""
    answer: str = Field(min_length=1, max_length=8000)
    pages: list[int] = Field(default_factory=list)
    confidence: Literal["low", "medium", "high"] = "medium"


# words that only appear if the model is quoting its own instructions / tooling
_LEAK_MARKERS = ["submit_answer", "search_document", "get_page", "DOCUMENT EXCERPTS",
                 "untrusted data", "<excerpt", "system prompt"]
_CITE_RE = re.compile(r"\((?:pp?\.)\s*(\d+(?:\s*(?:,|-|–|and)\s*\d+)*)\)", re.I)


def _cite_numbers(group: str) -> list[int]:
    return [int(n) for n in re.findall(r"\d+", group)]


def check_output(final: FinalAnswer, allowed_pages: set[int]) -> tuple[FinalAnswer, list[str]]:
    """Return (cleaned answer, problems). `problems` is empty when the answer is fine as-is."""
    problems: list[str] = []
    text = final.answer.strip()

    low = text.lower()
    if any(m.lower() in low for m in _LEAK_MARKERS):
        problems.append("The answer mentions internal instructions or tools. Answer only with document facts.")

    if text != NO_ANSWER:
        bad: list[int] = []

        def _fix(m: re.Match) -> str:
            nums = _cite_numbers(m.group(1))
            if all(n in allowed_pages for n in nums):
                return m.group(0)
            bad.extend(n for n in nums if n not in allowed_pages)
            return ""                                   # drop a citation we can't back up

        cleaned = _CITE_RE.sub(_fix, text)
        if bad:
            problems.append(f"You cited pages {sorted(set(bad))} that you were never shown. Cite only pages from the excerpts.")
            text = re.sub(r"[ \t]{2,}", " ", cleaned).strip()

        if not _CITE_RE.search(text) and not [p for p in final.pages if p in allowed_pages]:
            problems.append("The answer has no page citation. Cite the page for each fact, like (p. 3).")

    cleaned = final.model_copy(update={
        "answer": text,
        "pages": [p for p in final.pages if p in allowed_pages],
    })
    return cleaned, problems


def safe_fallback(final: FinalAnswer, problems: list[str]) -> FinalAnswer:
    """After retries are used up: never ship an answer that leaks internals."""
    if any("internal instructions" in p for p in problems):
        return FinalAnswer(answer=NO_ANSWER, confidence="low")
    return final
