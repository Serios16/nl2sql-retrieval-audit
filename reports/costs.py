"""
reports/costs.py — model prices, so every dollar figure in this repository is recomputable.

PROVIDER-QUOTED, not measured. These are list prices read from each provider's public pricing
page on the date below; nothing here is derived from an invoice, and the cache discount Z.ai
applies is not published, so slot C's figure is an upper bound.

Quoted 2026-08-05. A price that moves does not retroactively change a published cost: the
published figures were computed at these rates, and a later rate
gets a new dated entry rather than an edit to this one.

Read again on 2026-12-16 for gemini-3.5-flash-lite, before the second run: unchanged. That
reading is a dated entry in REREAD below, and PRICES is not edited.

Gemini bills thinking ON TOP of completion (total = prompt + candidates + thoughts).
Z.ai bills reasoning INSIDE completion (prompt + completion == total). That difference cost
one wrong slot-B estimate before it was measured.
"""

QUOTED_ON = "2026-08-05"
SOURCE = "provider public pricing pages; provider-quoted, not invoiced"

# USD per million tokens
PRICES = {
    "gemini-3.5-flash-lite": {"input": 0.30, "output": 2.50, "thinking_billed": "on_top"},
    "gemini-3.6-flash":      {"input": 1.50, "output": 7.50, "thinking_billed": "on_top"},
    "glm-4.7":               {"input": 0.40, "output": 1.75, "thinking_billed": "inside_completion"},
}

# Later readings of a pricing page, one dated entry each, in date order. PRICES stays the rate
# every published figure was computed at. An entry whose rates differ from PRICES would need a
# price table of its own before any cost is computed at it; none does. Each page was read as a
# web page; the provider's API was not called.
REREAD = [
    {"read_on": "2026-12-16", "model": "gemini-3.5-flash-lite", "input": 0.30, "output": 2.50,
     "tier": "paid tier, standard",
     "thinking": "billed as output: the output price reads 'including thinking tokens'",
     "page": "https://aistudio.google.com/docs/pricing (ai.google.dev/gemini-api/docs/pricing "
             "redirects there)"},
]


def cost(model, prompt_tokens, completion_tokens, thinking_tokens=0):
    """Dollars at the quoted rates. Thinking is added to output only where the provider
    bills it separately; adding it for Z.ai would double-count."""
    p = PRICES[model]
    out = completion_tokens + (thinking_tokens if p["thinking_billed"] == "on_top" else 0)
    return prompt_tokens / 1e6 * p["input"] + out / 1e6 * p["output"]


if __name__ == "__main__":
    import json, os, sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    runs = [("C0_raw_v3.jsonl", "gemini-3.5-flash-lite"),
            ("C0_slotB_gemini-3.6-flash.jsonl", "gemini-3.6-flash"),
            ("C0_slotC_glm-4.7.jsonl", "glm-4.7"),
            ("C1_raw.jsonl", "gemini-3.5-flash-lite"),
            ("C2_raw.jsonl", "gemini-3.5-flash-lite"),
            ("C4_raw.jsonl", "gemini-3.5-flash-lite"),
            ("C4R_raw.jsonl", "gemini-3.5-flash-lite"),
            ("C5a_raw.jsonl", "gemini-3.5-flash-lite"),
            ("C5b_raw.jsonl", "gemini-3.5-flash-lite"),
    ("C5n_raw.jsonl", "gemini-3.5-flash-lite"),
    ("C0R_raw.jsonl", "gemini-3.5-flash-lite"),
    ("C4_slotC_glm-4.7.jsonl", "glm-4.7"),
    ("C5b_slotC_glm-4.7.jsonl", "glm-4.7"),
            ("C6_raw.jsonl", "gemini-3.5-flash-lite")]
    base = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "runs", "generation")
    print(f"prices quoted {QUOTED_ON} — {SOURCE}\n")
    for fn, model in runs:
        path = os.path.join(base, fn)
        if not os.path.exists(path):
            continue
        recs = [json.loads(l) for l in open(path) if l.strip()]
        pt = sum(r.get("prompt_tokens") or 0 for r in recs)
        ct = sum(r.get("completion_tokens") or 0 for r in recs)
        th = sum(r.get("thinking_tokens") or 0 for r in recs)
        print(f"  {fn:34} {model:22} ${cost(model, pt, ct, th):.3f}")
