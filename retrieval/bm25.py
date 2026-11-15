"""
retrieval/bm25.py — BM25Okapi, hand-implemented.

rank_bm25 is the reference to check against, not the implementation: retrieval_checks.py feeds
the same tokenised corpus to both and asserts score equality to 1e-9 on all 55 question
texts. After that check, nothing imports rank_bm25.

Tokeniser: lowercase, extract [a-z0-9_]+ runs, and for every token containing an underscore
also emit its parts — so a question's "producer id" meets the schema's `producer_id`, while
the full identifier is kept for exact hits. No stemming; that is a stated limitation, not an
omission ("visits" does not match "visit" unless the substring token appears).
"""
import math
import re

_TOKEN = re.compile(r"[a-z0-9_]+")

K1 = 1.5
B = 0.75


def tokenize(text):
    out = []
    for tok in _TOKEN.findall(text.lower()):
        out.append(tok)
        if "_" in tok:
            out.extend(p for p in tok.split("_") if p)
    return out


class BM25:
    """Okapi BM25 over a tokenised corpus. Formula and constants match rank_bm25.BM25Okapi
    (k1=1.5, b=0.75, epsilon=0.25): idf = ln((N - df + 0.5)/(df + 0.5) + 1); negative idf
    is floored at epsilon * average_idf, exactly as the reference does."""

    def __init__(self, corpus_tokens, k1=K1, b=B, epsilon=0.25):
        self.k1, self.b = k1, b
        self.doc_len = [len(d) for d in corpus_tokens]
        self.avgdl = sum(self.doc_len) / len(corpus_tokens)
        self.doc_freqs = []
        df = {}
        for doc in corpus_tokens:
            freqs = {}
            for t in doc:
                freqs[t] = freqs.get(t, 0) + 1
            self.doc_freqs.append(freqs)
            for t in freqs:
                df[t] = df.get(t, 0) + 1
        n = len(corpus_tokens)
        self.idf = {}
        negative = []
        total_idf = 0.0
        for t, f in df.items():
            idf = math.log(n - f + 0.5) - math.log(f + 0.5)
            self.idf[t] = idf
            total_idf += idf
            if idf < 0:
                negative.append(t)
        avg_idf = total_idf / len(self.idf)
        for t in negative:
            self.idf[t] = epsilon * avg_idf

    def scores(self, query_tokens):
        out = [0.0] * len(self.doc_freqs)
        for t in query_tokens:
            idf = self.idf.get(t)
            if idf is None:
                continue
            for i, freqs in enumerate(self.doc_freqs):
                f = freqs.get(t, 0)
                if f == 0:
                    continue
                denom = f + self.k1 * (1 - self.b + self.b * self.doc_len[i] / self.avgdl)
                out[i] += idf * (f * (self.k1 + 1)) / denom
        return out

    def rank(self, query_tokens, ids):
        """Descending scores, ties broken by id so the ranking is deterministic."""
        s = self.scores(query_tokens)
        return sorted(zip(ids, s), key=lambda t: (-t[1], t[0]))
