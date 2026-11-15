"""
eval/stage5/retriever.py — dense ranking, RRF fusion, budget-fill.

Dense: sentence-transformers/all-MiniLM-L6-v2 on CPU. The chunk embeddings are computed here,
once per Retriever, and kept in memory; every chunk is ranked against the question by cosine
distance, exactly, ties broken by chunk id. There is no index: with 42 chunks an exhaustive
ranking costs nothing, and an approximate index can answer with fewer chunks than it holds,
which silently drops them from the fused ranking. The frozen manifest is the evidence.

Fusion: reciprocal rank fusion, hand-implemented. score(d) = sum over rankers of
1/(K + rank), K = 60, ranks 1-based, ties broken by chunk id.

Budget-fill — THE MISS POLICY, stated before measurement: chunks enter the context in
fused-rank order while cumulative gemini_est + PROMPT_OVERHEAD stays <= BUDGET; the first
chunk always enters. No reference-aware injection, no special case for any question. At
6,500 the computed worst case (T04, 5,201 with register and overhead) fits, so a missed
reference table at this budget is a RANKING failure, never a budget failure.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EVAL = os.path.dirname(HERE)
ROOT = os.path.dirname(HERE)
sys.path.insert(0, EVAL)

from retrieval import bm25 as bm25_mod                        # noqa: E402
from retrieval import chunks as chunks_mod                    # noqa: E402

EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
RRF_K = 60
BUDGET = 6500          # gemini-est tokens, mid-band of the 6-7k owned by build_map.md
PROMPT_OVERHEAD = 297  # rules + question + framing, measured median (build_map.md)


class Retriever:
    def __init__(self, chunk_list=None):
        self.chunks = chunk_list if chunk_list is not None else chunks_mod.build_chunks()
        self.ids = [c["id"] for c in self.chunks]
        self.by_id = {c["id"]: c for c in self.chunks}
        self.bm25 = bm25_mod.BM25([bm25_mod.tokenize(c["text"]) for c in self.chunks])
        self._embeddings = None
        self._model = None

    # ---------------- dense ---------------- #
    def _ensure_dense(self):
        if self._embeddings is not None:
            return
        import numpy as np
        from sentence_transformers import SentenceTransformer
        self._model = SentenceTransformer(EMBED_MODEL, device="cpu")
        emb = self._model.encode([c["text"] for c in self.chunks], normalize_embeddings=True)
        self._embeddings = np.asarray(emb, dtype=np.float64)

    def model_revision(self):
        self._ensure_dense()
        cfg = getattr(self._model, "model_card_data", None)
        try:
            return self._model[0].auto_model.config._name_or_path
        except Exception:
            return EMBED_MODEL

    # ---------------- rankings ---------------- #
    def bm25_ranking(self, question):
        return [i for i, _ in self.bm25.rank(bm25_mod.tokenize(question), self.ids)]

    def dense_ranking(self, question):
        self._ensure_dense()
        import numpy as np
        emb = self._model.encode([question], normalize_embeddings=True)
        # cosine distance of every chunk to the question, from the embeddings held in memory
        # (both sides are unit vectors); float64, so no ordering depends on float32 rounding
        dists = (1.0 - self._embeddings @ np.asarray(emb[0], dtype=np.float64)).tolist()
        # order by distance ascending, ties by id — deterministic
        ranking = [i for i, _ in sorted(zip(self.ids, dists), key=lambda t: (t[1], t[0]))]
        if len(ranking) != len(self.ids):
            raise RuntimeError(f"dense ranking holds {len(ranking)} chunks, the corpus has "
                               f"{len(self.ids)}: refusing to rank an incomplete corpus")
        return ranking

    def rrf(self, *rankings):
        score = {}
        for ranking in rankings:
            for rank, cid in enumerate(ranking, start=1):
                score[cid] = score.get(cid, 0.0) + 1.0 / (RRF_K + rank)
        return sorted(score, key=lambda cid: (-score[cid], cid))

    # ---------------- the retrieved set ---------------- #
    def budget_fill(self, ranking, budget=BUDGET, overhead=PROMPT_OVERHEAD):
        """Fused-rank order, HARD STOP at the first chunk that does not fit.

        Not first-fit: a hard stop refuses to let a small rank-20 chunk in after a large
        rank-5 chunk was refused, because that would mean the context's composition depends
        on block sizes rather than on relevance order alone. Stated as the miss policy
        before any measurement was taken; the measurement does not get to change it
        silently. The first chunk always enters, even if oversized."""
        picked, total = [], overhead
        for cid in ranking:
            cost = self.by_id[cid]["gemini_est"]
            if picked and total + cost > budget:
                break
            picked.append(cid)
            total += cost
        return picked, total

    def retrieve(self, question, k=None):
        """k caps the fused ranking BEFORE budget-ordered inclusion. C1 runs k=5."""
        b = self.bm25_ranking(question)
        d = self.dense_ranking(question)
        fused = self.rrf(b, d)
        picked, total = self.budget_fill(fused if k is None else fused[:k])
        return {
            "chunks": picked,
            "gemini_est_total": total,
            "register_retrieved": chunks_mod.REGISTER_ID in picked,
            "bm25_ranking": b,
            "dense_ranking": d,
            "fused_ranking": fused,
        }

    def context_text(self, chunk_ids):
        """Chunks concatenated in CORPUS ORDER, not rank order — the model reads a schema
        fragment that keeps the file's own structure."""
        order = {c["id"]: n for n, c in enumerate(self.chunks)}
        return "".join(self.by_id[cid]["text"] for cid in sorted(chunk_ids, key=order.get))
