import re
import fitz


def ext_pdf_pages(file_path: str) -> list[dict]:
    """Return [{"page": 1-based page number, "text": page text}] for non-empty pages."""
    pages = []
    with fitz.open(file_path) as doc:
        for i, page in enumerate(doc, start=1):
            text = page.get_text().strip()
            if text:
                pages.append({"page": i, "text": text})
    return pages


# ── splitting a page into units (a sentence or one bullet item) ──────────────

_BULLET_GLYPHS = set("•●▪■◦·‣∙○▸►*-–—")
# a line that STARTS a list item: "• x", "- x", "1. x", "2) x", "a) x", "(b) x"
_BULLET_RE = re.compile(r"^(?:[•●▪■◦·‣∙○▸►*\-–—]\s+|\d{1,3}[.)]\s+|\(?[a-zA-Z]\)\s+)")
# a line that ends a sentence (or introduces a list), so the next line is a new unit
_END_RE = re.compile(r"[.!?:;]['\")\]]?\s*$")
_INLINE_BULLET = re.compile(r"\s+(?=[•●▪■◦‣∙]\s)")          # "Includes: • Dams • Shelters"
# split after . ! ? before a capital/digit/quote -- but NOT right after a list number like "1." at the start
_SENT_SPLIT = re.compile(r"(?<!^\d\.)(?<!^\d\d\.)(?<!^\d\d\d\.)(?<=[.!?])\s+(?=[A-Z0-9“\"‘'(•])")


def _is_item(unit: str) -> bool:
    return bool(_BULLET_RE.match(unit))


def _hard_split(text: str, max_len: int) -> list[str]:
    """Cut an over-long unit at a space, never in the middle of a word."""
    out = []
    while len(text) > max_len:
        cut = text.rfind(" ", 0, max_len)
        if cut < max_len // 2:          # no sensible space: cut at the limit
            cut = max_len
        out.append(text[:cut].rstrip())
        text = text[cut:].lstrip()
    if text:
        out.append(text)
    return out


def _sentences(text: str, max_len: int) -> list[str]:
    units = []
    for part in _INLINE_BULLET.split(text):
        for sent in _SENT_SPLIT.split(part):
            sent = sent.strip()
            if sent:
                units.extend(_hard_split(sent, max_len))
    return units


def _split_units(text: str, max_len: int) -> list[str]:
    """
    Turn page text into units. Wrapped PDF lines are joined back into one sentence,
    but every list item ("• ...", "1. ...") stays its own unit.
    """
    units: list[str] = []
    for para in re.split(r"\n\s*\n", text):
        cur: str | None = None
        pending_bullet = False
        for raw in para.splitlines():
            line = " ".join(raw.split())
            if not line:
                continue
            if line in _BULLET_GLYPHS:          # the bullet sign alone on its own line
                pending_bullet = True
                continue
            if pending_bullet:
                line = "• " + line
                pending_bullet = False
            if cur is not None and not _is_item(line) and not _END_RE.search(cur):
                cur += " " + line               # a wrapped line of the same sentence / item
            else:
                if cur is not None:
                    units.extend(_sentences(cur, max_len))
                cur = line
        if cur is not None:
            units.extend(_sentences(cur, max_len))
    return units


def _join(units: list[str]) -> str:
    """Join units; list items stay on their own lines."""
    out = units[0]
    for prev, unit in zip(units, units[1:]):
        out += ("\n" if _is_item(prev) or _is_item(unit) else " ") + unit
    return out


def _total(units: list[str]) -> int:
    return sum(len(u) for u in units) + max(0, len(units) - 1)


# ── chunking ─────────────────────────────────────────────────────────────────

def default_overlap(piece_size: int) -> int:
    """About 15% of the chunk, at least 50 characters."""
    return max(50, round(piece_size * 0.15))


def _overlap_tail(cur: list[str], overlap: int) -> list[str]:
    """What the next chunk repeats from the end of this one (at most `overlap` characters)."""
    if overlap <= 0 or not cur:
        return []
    tail: list[str] = []
    used = 0
    for unit in reversed(cur):
        add = len(unit) + (1 if tail else 0)
        if used + add > overlap:
            break
        tail.insert(0, unit)
        used += add
    if tail:
        return tail
    # not even one whole unit fits: repeat the last few words of the final unit instead
    piece = ""
    for word in reversed(cur[-1].split(" ")):
        cand = f"{word} {piece}".strip()
        if len(cand) > overlap:
            break
        piece = cand
    return [piece] if piece else []


def chunk_pages(pages: list[dict], piece_size: int = 500, piece_overlap: int | None = None) -> list[dict]:
    """
    Build chunks that end on sentence / list-item boundaries and never cross a page,
    so every chunk can be cited as "page N".
    Consecutive chunks of a page repeat up to `piece_overlap` characters (None = 15% of the size),
    so an answer that sits on a boundary still appears whole in one chunk.
    """
    overlap = default_overlap(piece_size) if piece_overlap is None else piece_overlap
    overlap = min(overlap, piece_size // 2)
    chunks: list[dict] = []
    idx = 0

    for page in pages:
        cur: list[str] = []
        for unit in _split_units(page["text"], piece_size):
            if cur and _total(cur) + 1 + len(unit) > piece_size:
                chunks.append({"text": _join(cur), "chunk_idx": idx, "page": page["page"]})
                idx += 1
                cur = _overlap_tail(cur, overlap)
                while cur and _total(cur) + 1 + len(unit) > piece_size:
                    cur = cur[1:]               # drop the oldest repeated part until the new unit fits
            cur.append(unit)
        if cur:
            chunks.append({"text": _join(cur), "chunk_idx": idx, "page": page["page"]})
            idx += 1

    return chunks