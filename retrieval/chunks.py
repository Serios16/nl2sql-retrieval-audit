"""
eval/stage5/chunks.py — the corpus chunker, and the assertions that make it a build step.

One chunk per table block, plus the preamble, plus the ambiguity register: 42 chunks.
Boundaries are the headings docs/schema.md already has — chunking never splits a table
block, which is assumption A3 promoted to an assertion (docs/build_map.md, stage-5 section).

The indexer takes an explicit whitelist of files. docs/known_traps.md is the evaluation
answer key and is NEVER indexed; the whitelist plus the reconstruction assertion make that
checkable rather than promised — the corpus is exactly schema.md, byte for byte, so nothing
else can be in it.

The nine `# Subject area N` heading lines are prepended to the first table chunk of their
area. That choice is what makes reconstruction exact ("".join(chunks) == the file), and the
area name is retrieval signal for its tables.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EVAL = os.path.dirname(HERE)
ROOT = os.path.dirname(HERE)
sys.path.insert(0, EVAL)

# The ONLY file the indexer may read. An indexer that globs docs/ indexes the answer key.
CORPUS_WHITELIST = [os.path.join(ROOT, "warehouse", "schema.md")]

DB_PATH = os.path.join(ROOT, "warehouse", "wine.duckdb")

PREAMBLE_ID = "_preamble"
REGISTER_ID = "_register"
REGISTER_HEADING = "# Ambiguity register"

# Same scale the context-budget table in docs/build_map.md uses: cl100k tokens scaled to
# Gemini-equivalent by the factor the provider's own prompt_tokens implies for the corpus.
GEMINI_SCALE = 31755 / 28147


def _cl100k_len(text, _enc=[]):
    if not _enc:
        import tiktoken
        _enc.append(tiktoken.get_encoding("cl100k_base"))
    return len(_enc[0].encode(text))


def build_chunks(whitelist=None):
    """Chunk the whitelisted corpus. Returns a list of dicts, in file order.

    Every chunk: {id, text, cl100k, gemini_est}. Raises AssertionError on any structural
    surprise — a split table block is a build failure, not a warning.
    """
    whitelist = CORPUS_WHITELIST if whitelist is None else whitelist
    assert whitelist == CORPUS_WHITELIST, (
        f"indexer whitelist must be exactly {CORPUS_WHITELIST}; got {whitelist}")
    [path] = whitelist
    text = open(path).read()
    lines = text.splitlines(keepends=True)

    # Boundary lines: every `## ` table heading, the register heading, and the first
    # subject-area heading (which ends the preamble). A subject-area line that is NOT
    # followed by content before the next table belongs to that table's chunk, so only
    # `## ` and the register START chunks; `# Subject area` lines glue to the next chunk.
    starts = []      # (line_index, chunk_id)
    pending_area = None
    for i, ln in enumerate(lines):
        if ln.startswith("## ") and i > 0:
            name = ln[3:].strip()
            starts.append((pending_area if pending_area is not None else i, name))
            pending_area = None
        elif ln.startswith("# Subject area"):
            pending_area = i
        elif ln.startswith(REGISTER_HEADING):
            starts.append((i, REGISTER_ID))

    # The preamble's own `## ` headings (Domain, Naming conventions, ...) precede the first
    # subject area and must NOT start chunks. Drop any start before the first subject area.
    first_area = next(i for i, ln in enumerate(lines) if ln.startswith("# Subject area"))
    starts = [(i, cid) for i, cid in starts if i >= first_area]

    chunks = [{"id": PREAMBLE_ID, "text": "".join(lines[:starts[0][0]])}]
    for n, (i, cid) in enumerate(starts):
        j = starts[n + 1][0] if n + 1 < len(starts) else len(lines)
        chunks.append({"id": cid, "text": "".join(lines[i:j])})

    for c in chunks:
        c["cl100k"] = _cl100k_len(c["text"])
        c["gemini_est"] = round(c["cl100k"] * GEMINI_SCALE)
    assert_chunks(chunks, text)
    return chunks


def assert_chunks(chunks, corpus_text):
    """The six build assertions. Each has an input that fails it (test_stage5.py drives
    them); none is satisfied by construction alone because the table list comes from the
    DATABASE, not from the file being chunked."""
    # [1] count and shape
    assert len(chunks) == 42, f"expected 42 chunks, got {len(chunks)}"
    table_chunks = [c for c in chunks if c["id"] not in (PREAMBLE_ID, REGISTER_ID)]
    assert len(table_chunks) == 40, f"expected 40 table chunks, got {len(table_chunks)}"
    for c in table_chunks:
        heads = [l for l in c["text"].splitlines() if l.startswith("## ")]
        assert len(heads) == 1 and heads[0][3:].strip() == c["id"], (
            f"chunk {c['id']} carries {len(heads)} table headings — a split or merged block")

    # [2] the 40 ids match the database exactly — the DB is the authority, not the file
    import duckdb
    con = duckdb.connect(DB_PATH, read_only=True)
    db_tables = {r[0] for r in con.execute("select table_name from duckdb_tables()").fetchall()}
    con.close()
    got = {c["id"] for c in table_chunks}
    assert got == db_tables, (f"chunk ids != database tables; "
                              f"missing {sorted(db_tables - got)}, extra {sorted(got - db_tables)}")

    # [3] byte-exact reconstruction — nothing dropped, nothing added, nothing reordered
    assert "".join(c["text"] for c in chunks) == corpus_text, (
        "chunks do not reconstruct the corpus byte-for-byte")

    # [5] the answer key is not in the corpus. Phrases are read HERE, at assert time, from
    # known_traps.md — this module never indexes them, it proves their absence. Each probe
    # phrase is verified absent from the PRISTINE schema.md on disk (not from the chunks
    # being checked — filtering against the checked text would let an injected phrase
    # disqualify itself as a probe, which test_stage5.py demonstrated), so the assertion
    # cannot pass vacuously on a phrase both files legitimately share.
    traps_path = os.path.join(ROOT, "grading", "known_traps.md")
    pristine = open(CORPUS_WHITELIST[0]).read()
    probes = _trap_probe_phrases(traps_path, pristine)
    assert len(probes) >= 3, f"only {len(probes)} usable trap probe phrases found"
    for phrase in probes:
        hits = [c["id"] for c in chunks if phrase in c["text"]]
        assert not hits, f"trap phrase {phrase!r} found in indexed chunks {hits}"


def _trap_probe_phrases(traps_path, corpus_text, want=5):
    """Literal lines from known_traps.md that do not occur in the corpus."""
    out = []
    for ln in open(traps_path):
        ln = ln.strip()
        if len(ln) > 60 and not ln.startswith(("#", "|", "-", ">")) and ln not in corpus_text:
            out.append(ln)
            if len(out) == want:
                break
    return out


if __name__ == "__main__":
    cs = build_chunks()
    total = sum(c["cl100k"] for c in cs)
    print(f"chunks: {len(cs)}   cl100k total: {total:,}")
    for c in cs:
        print(f"  {c['id']:32} {c['cl100k']:6}  ~{c['gemini_est']:6}")
