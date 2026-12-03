"""
Step 2 - cut cost.

  classify()     picks the model tier: easy lookups -> small model, everything else -> strong model.
  AnswerCache    identical question on the same document -> no retrieval, no LLM call.
"""
import re
import time
from collections import OrderedDict

from config import settings

# questions that need synthesis, comparison or multi-step reasoning.
# ("how many / how much" are NOT here: they are fact lookups, and sending them to the strong model
#  cost ~30x more for the same answer; "between" is covered by "difference" / "compare".)
_HARD = re.compile(
    r"\b(compare|contrast|difference|differences|versus|vs\.?|why|how (does|do|did|can|would|should)|"
    r"explain|analy[sz]e|evaluate|assess|implication|impact|relationship|advantages?|disadvantages?|"
    r"pros and cons|summari[sz]e|overview|steps?|process|procedure|list (all|the)|all the|each of|"
    r"calculate|total|sum|both|impl|critic)\b",
    re.I,
)


def classify(question: str, chunks: list[dict]) -> str:
    """'simple' or 'complex', from the question's wording and length only.
    (Page spread of the retrieved chunks is NOT used: top-k chunks span several pages
    even for one-line lookups, which sent every question to the strong model.)"""
    q = question.strip()
    if len(q) > 180 or q.count("?") > 1 or _HARD.search(q):
        return "complex"
    return "simple"


def pick_model(tier: str) -> str:
    if settings.ROUTING and tier == "simple":
        return settings.SMALL_MODEL
    return settings.LLM_MODEL


def _norm(q: str) -> str:
    return " ".join(re.findall(r"\w+", q.lower()))


class AnswerCache:
    """Tiny in-process LRU with TTL, keyed by (doc, normalised question)."""

    def __init__(self):
        self._d: OrderedDict[tuple[str, str], tuple[float, object]] = OrderedDict()

    def get(self, doc_id: str, question: str):
        if settings.ANSWER_CACHE_TTL <= 0:
            return None
        key = (doc_id, _norm(question))
        hit = self._d.get(key)
        if not hit:
            return None
        if time.time() - hit[0] > settings.ANSWER_CACHE_TTL:
            del self._d[key]
            return None
        self._d.move_to_end(key)
        return hit[1]

    def put(self, doc_id: str, question: str, value) -> None:
        if settings.ANSWER_CACHE_TTL <= 0:
            return
        self._d[(doc_id, _norm(question))] = (time.time(), value)
        while len(self._d) > settings.ANSWER_CACHE_SIZE:
            self._d.popitem(last=False)

    def invalidate_doc(self, doc_id: str) -> None:
        for k in [k for k in self._d if k[0] == doc_id]:
            del self._d[k]


answer_cache = AnswerCache()