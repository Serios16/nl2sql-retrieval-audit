"""
configs/rerank_cross_encoder.py — C4's cross-encoder rerank over a union candidate set.

Candidate set: BM25 top-15 UNION dense top-15, table chunks only. No fusion weight is changed
(D21 stays parked and independent); fusion's rank is retained only as a tie-break. `_preamble`
and `_register` are never candidates — never reranked, never evicted — so `register_retrieved`
keeps the meaning it had at C1 and C2.

TRUNCATION: maxP over windows, and the alternative was audited rather than assumed.
`cross-encoder/ms-marco-MiniLM-L-6-v2` takes 512 wordpiece tokens; 25 of the 40 table blocks
exceed that. Under head-tail truncation (256 head + 254 tail) **38 columns that a reference
query actually names** fall in the dropped middle — `visit_activity.status` and `.visit_date`
(7 questions each), `depletion_measurement.data_source_name` (the panel-provider filter), and
`rep_quarter_summary.completed_visit_count`, which is the same column D19 records C2's
narrowing dropping. Head-tail would reproduce C2's failure one layer earlier: the reranker
would score a table on text missing the thing that makes it relevant.

maxP scores every window and takes the maximum, so no column is ever unseen. Windows are cut
on line boundaries (a column line is never split) and each carries the block's heading and
header, so a later window is not scored as an anonymous list of columns.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

CROSS_ENCODER = "cross-encoder/ms-marco-MiniLM-L-6-v2"
TOP_K_EACH = 15         # per ranker, before the union
WINDOW = 450            # wordpiece tokens of block body per window
OVERLAP = 50
MAX_LEN = 512


class Reranker:
    def __init__(self, retriever):
        self.r = retriever
        self.by_id = {c["id"]: c for c in retriever.chunks}
        self._model = None

    def _ensure(self):
        if self._model is None:
            from sentence_transformers import CrossEncoder
            self._model = CrossEncoder(CROSS_ENCODER, device="cpu", max_length=MAX_LEN)
            self._model.model.eval()
        return self._model

    def revision(self):
        m = self._ensure()
        try:
            return m.model.config._name_or_path
        except Exception:
            return CROSS_ENCODER

    # ---------------- candidates ---------------- #
    def union_candidates(self, question, top_k=TOP_K_EACH):
        b = [x for x in self.r.bm25_ranking(question) if not x.startswith("_")][:top_k]
        d = [x for x in self.r.dense_ranking(question) if not x.startswith("_")][:top_k]
        return sorted(set(b) | set(d))

    # ---------------- windows ---------------- #
    def windows(self, chunk_id):
        """Line-aligned windows, each prefixed with the block's heading + header block.

        A column line is never split across windows, and every window is self-identifying:
        without the heading a later window is just a list of column names and the model has
        nothing to match the question's table intent against.
        """
        tk = self._ensure().tokenizer
        lines = self.by_id[chunk_id]["text"].splitlines(keepends=True)
        header, body = [], []
        for ln in lines:
            if ln.startswith("## ") or ln.startswith("**Type") or ln.startswith("**Grain") \
                    or ln.startswith("**Description"):
                header.append(ln)
            else:
                body.append(ln)
        head_txt = "".join(header)
        head_n = len(tk.encode(head_txt, add_special_tokens=False))
        budget = max(64, WINDOW - head_n)

        counts = [len(tk.encode(ln, add_special_tokens=False)) for ln in body]
        out, i = [], 0
        while i < len(body):
            n, j = 0, i
            while j < len(body) and n + counts[j] <= budget:
                n += counts[j]
                j += 1
            if j == i:                      # a single line longer than the budget
                j = i + 1
            out.append(head_txt + "".join(body[i:j]))
            if j >= len(body):
                break
            back, k = 0, j
            while k > i + 1 and back + counts[k - 1] <= OVERLAP:
                back += counts[k - 1]
                k -= 1
            i = k
        return out or [head_txt]

    # ---------------- scoring ---------------- #
    def score(self, question, candidate_ids):
        """maxP: max over each block's windows. Returns {chunk_id: score}."""
        model = self._ensure()
        pairs, owner = [], []
        for cid in candidate_ids:
            for w in self.windows(cid):
                pairs.append((question, w))
                owner.append(cid)
        raw = model.predict(pairs, batch_size=32, show_progress_bar=False)
        best = {}
        for cid, s in zip(owner, raw):
            s = float(s)
            if cid not in best or s > best[cid]:
                best[cid] = s
        return best

    def rerank(self, question, fused_ranking):
        """Reranked candidate order: score desc, fusion rank asc as tie-break, id."""
        cands = self.union_candidates(question)
        scores = self.score(question, cands)
        rank_of = {c: i for i, c in enumerate(fused_ranking)}
        order = sorted(cands, key=lambda c: (-scores[c], rank_of.get(c, 10**6), c))
        return order, scores, cands
