"""
Draft an eval dataset from a PDF.  Run from the Backend folder:

  python -m evals.make_dataset evals\yourfile.pdf --n 20 --out evals/dataset.json

It samples chunks spread across the document, asks the model for one question
per chunk, and keeps only questions whose "evidence" really appears in the chunk.
IMPORTANT: this is a DRAFT. Generated questions are easier than real ones.
Open the file, delete weak questions, and add 5-10 of your own hard ones
(vague wording, multi-sentence answers, numbers) before trusting the scores.
"""
import argparse
import asyncio
import json
import os
from pathlib import Path

from config import settings
from evals.run_evals import norm, parse_json
from utils.llm import complete
from utils.pdfParser import ext_pdf_pages, chunk_pages

PROMPT = """Below is an excerpt from a document.

Write ONE question a real reader might ask that this excerpt answers.
Rules:
- Paraphrase: do NOT reuse distinctive phrases from the excerpt in the question.
- The question must make sense without seeing the excerpt.
- "reference" is the correct answer in one or two sentences.
- "evidence" is an EXACT substring of the excerpt, at most 8 words, containing the key fact.

Return JSON only, no other text: {{"question": "...", "reference": "...", "evidence": "..."}}

EXCERPT:
{chunk}"""

# Off-topic questions: correct behaviour is to refuse. Delete any your PDF can answer.
UNANSWERABLE = [
    "What is the capital city of Australia?",
    "Who won the 2018 FIFA World Cup?",
    "What is the boiling point of water at sea level in Fahrenheit?",
]


async def draft_case(chunk: dict, idx: int, model: str):
    try:
        out = parse_json(await complete(PROMPT.format(chunk=chunk["text"]), model=model, max_tokens=400))
    except Exception as e:
        print(f"  skipped chunk {idx}: {e}")
        return None
    if norm(out.get("evidence", "")) not in norm(chunk["text"]):
        print(f"  skipped chunk {idx}: evidence not found verbatim")
        return None
    return {
        "id": f"q{idx}",
        "question": out["question"],
        "reference": out["reference"],
        "evidence": [out["evidence"]],
        "pages": [chunk["page"]],
        "answerable": True,
    }


async def run(args):
    if not settings.ANTHROPIC_API_KEY:
        raise SystemExit("Set ANTHROPIC_API_KEY in .env first.")
    pages = ext_pdf_pages(args.pdf)
    chunks = [c for c in chunk_pages(pages, 800, 80) if len(c["text"]) >= 300]
    if not chunks:
        raise SystemExit("No usable text chunks in this PDF.")

    step = max(1, len(chunks) // args.n)
    cases = []
    for i, ch in enumerate(chunks[::step][: args.n], 1):
        case = await draft_case(ch, i, args.model)
        if case:
            cases.append(case)
        await asyncio.sleep(args.delay)

    for j, q in enumerate(UNANSWERABLE, 1):
        cases.append({"id": f"u{j}", "question": q, "answerable": False})

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        pdf_ref = os.path.relpath(Path(args.pdf).resolve(), out.parent.resolve())
    except ValueError:  # different drive on Windows
        pdf_ref = str(Path(args.pdf).resolve())
    out.write_text(json.dumps({"pdf": pdf_ref.replace("\\", "/"), "cases": cases},
                              indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nWrote {len(cases)} cases to {out}. Review and edit it before using it.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--out", default="evals/dataset.json")
    ap.add_argument("--model", default=settings.LLM_MODEL)
    ap.add_argument("--delay", type=float, default=1.0)
    asyncio.run(run(ap.parse_args()))