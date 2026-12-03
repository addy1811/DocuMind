"""
Is retrieval repeatable?  Builds the same index several times and compares what comes back.
Free (no API calls).  Run from Backend/:

  python -m evals.check_stability evals/dataset.json --chunk-size 800 --builds 4

If two builds of IDENTICAL input return different chunks, every retrieval number is partly noise
and you should not trust small differences between configs.
"""
import os
os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")

import argparse
import json
from pathlib import Path

import numpy as np

from config import settings
from evals.run_evals import CONFIGS, build_collection
from utils import vectorStore as vs
from utils.pdfParser import ext_pdf_pages
from utils.pipeline import closest_distance


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset")
    ap.add_argument("--chunk-size", type=int, default=settings.PIECE_SIZE)
    ap.add_argument("--builds", type=int, default=4)
    ap.add_argument("--config", default="hybrid", choices=list(CONFIGS))
    ap.add_argument("--top-k", type=int, default=settings.TOP_K_RES)
    args = ap.parse_args()

    ds_path = Path(args.dataset)
    ds = json.loads(ds_path.read_text(encoding="utf-8"))
    cases = [c for c in ds["cases"] if not c.get("attack")]
    pages = ext_pdf_pages(str((ds_path.parent / ds["pdf"]).resolve()))

    runs = []      # one dict per build: question id -> (top-k chunk ids, nearest distance, exact nearest)
    for b in range(args.builds):
        col, n = build_collection(pages, args.chunk_size)
        stored = col.get(include=["embeddings"])
        emb = np.asarray(stored["embeddings"], dtype=np.float32)
        run = {}
        for c in cases:
            chunks = vs.retrieve_chunks(c["question"], col, top_k=args.top_k, doc_order=False, **CONFIGS[args.config])
            q = vs.embedding_model.encode([c["question"]], normalize_embeddings=True)[0].astype(np.float32)
            exact = float(1 - (emb @ q).max())                      # brute force over every stored chunk
            run[c["id"]] = (tuple((ch["page"], ch["chunk_idx"]) for ch in chunks), closest_distance(chunks), exact)
        runs.append(run)
        print(f"build {b + 1}/{args.builds}: {n} chunks")

    unstable = [qid for qid in runs[0] if len({r[qid][0] for r in runs}) > 1]
    drift = [qid for qid in runs[0] if max(r[qid][1] for r in runs) - min(r[qid][1] for r in runs) > 1e-4]
    off = [(f"{qid} (build {b + 1})", r[qid][1], r[qid][2]) for b, r in enumerate(runs) for qid in r if abs(r[qid][1] - r[qid][2]) > 1e-3]

    print(f"\n{len(cases)} questions x {args.builds} builds ({args.config}, {args.chunk_size} chars)")
    print(f"  different top-{args.top_k} chunks between builds : {len(unstable)}  {unstable or ''}")
    print(f"  different nearest-distance between builds   : {len(drift)}  {drift or ''}")
    print(f"  nearest-distance differs from brute force   : {len(off)}")
    for qid, got, exact in off[:10]:
        print(f"      {qid}: pipeline says {got:.3f}, brute force says {exact:.3f}")
    if not (unstable or drift or off):
        print("\nRetrieval is repeatable and exact: differences between eval runs come from elsewhere.")
    else:
        print("\nRetrieval is NOT repeatable/exact on this machine. Send me this output.")


if __name__ == "__main__":
    main()