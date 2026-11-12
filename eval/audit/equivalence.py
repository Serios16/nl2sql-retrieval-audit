"""
eval/audit/equivalence.py — rule E1, entity identifier substitution.

E1 adjudicates one grading grain: a candidate that returns the SAME entities as the
reference, named by a different attribute of those entities. The reference for T21 returns
`FR000000000009`; fourteen candidates return `Rep 9`, over the reference's own table and the
reference's own date window. Under strict grading those are FAIL_WRONG_RESULT, because
`harness.normalize` compares cell values and the two strings differ.

WHAT E1 IS NOT. It does not touch the shape gate, which runs unchanged and before it. It does
not forgive a different route to the right answer — the ten T21 records that reach the
reference result via `territory_assignment_current` or via `effective_start_date` are
PASS_WRONG_SHAPE and stay that way, correctly (`effective_*` disagrees with `valid_*` on 290
of 312 rows; the agreement on this one territory is coincidence).

DIRECTION. E1 only ever ADMITS an equivalence. It removes none. So the adjudicated pass set is
a superset of the strict pass set by construction, and the re-grade asserts that rather than
arguing it.

DERIVATION. The trigger comes from question text alone and nothing else — no run file, no
verdict, no reference. Applied blind to all 49 it selects exactly one question, T21, because
seven of the eight entity-interrogative questions name their output attribute in the question
("Give me the rep id", "the producer id and name"). That is a property of how the question set
was written, not a threshold tuned to a wanted answer.
"""
import csv
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
INVENTORY = os.path.join(ROOT, "docs", "column_inventory.csv")

# The question asks for an entity.
ENTITY_ASK = re.compile(r"\b(who|whose|who's|which)\b", re.I)
# ...and names the attribute it wants that entity rendered as. Naming it means the reference's
# choice is the question's choice, and there is nothing to adjudicate.
FORM_NAMED = re.compile(r"\b(id|ids|identifier|identifiers|name|names|code|codes)\b", re.I)


def triggers(question_text):
    """True iff E1 may adjudicate this question. Question text only — nothing else is read."""
    return bool(ENTITY_ASK.search(question_text)) and not FORM_NAMED.search(question_text)


def _inventory():
    """(table -> primary key column, table -> [non-key attribute columns]).

    A witness column must be a NON-KEY column of the entity's own table. That is what makes
    it an attribute OF the entity rather than a pointer to a different one: without this
    guard, `field_representative.line_manager_representative_id` would witness a candidate
    that returned somebody else entirely, because it sits on the same row.
    """
    pk, attrs = {}, {}
    with open(INVENTORY) as fh:
        for row in csv.DictReader(fh):
            t, c, k = row["table_name"], row["column_name"], row["is_key"]
            if k == "primary":
                pk[t] = c
            elif k == "no":
                attrs.setdefault(t, []).append(c)
    return pk, attrs


def _single_column_values(rows):
    """The cell values of a normalized result whose rows are all single-celled, else None."""
    vals = []
    for r in rows:
        if len(r) != 1:
            return None
        vals.append(r[0][1])
    return vals


def witness(con, ref_rows, cand_rows):
    """The (table, key_column, attribute_column) that renames reference values into candidate
    values, or None.

    Requires a BIJECTION: same row count, reference values distinct, and the key->attribute
    map carrying the reference values onto exactly the candidate values, injectively. A
    many-to-one collapse is not a renaming and is refused.
    """
    ref = _single_column_values(ref_rows)
    cand = _single_column_values(cand_rows)
    if ref is None or cand is None:
        return None
    if len(ref) != len(cand) or not ref:
        return None
    if len(set(ref)) != len(ref):          # ambiguous source; cannot establish a bijection
        return None
    if sorted(map(str, ref)) == sorted(map(str, cand)):
        return None                        # identical already — strict grading handles it
    want = sorted(map(str, cand))
    pk, attrs = _inventory()
    for table, key in pk.items():
        if table not in attrs:
            continue
        try:
            present = con.execute(
                f'SELECT count(DISTINCT "{key}") FROM "{table}" WHERE "{key}" IN '
                f"({','.join('?' * len(ref))})", list(ref)).fetchone()[0]
        except Exception:
            continue
        if present != len(ref):
            continue
        for attr in attrs[table]:
            if attr == key:
                continue
            try:
                pairs = con.execute(
                    f'SELECT "{key}", "{attr}" FROM "{table}" WHERE "{key}" IN '
                    f"({','.join('?' * len(ref))})", list(ref)).fetchall()
            except Exception:
                continue
            mapped = {k: v for k, v in pairs}
            if len(mapped) != len(ref):
                continue
            image = [mapped.get(r) for r in ref]
            if any(v is None for v in image):
                continue
            if len(set(map(str, image))) != len(image):   # not injective
                continue
            if sorted(map(str, image)) == want:
                return (table, key, attr)
    return None


def equivalent(con, question_text, ref_rows, cand_rows):
    """True iff E1 admits this candidate result as equivalent to the reference result."""
    if not triggers(question_text):
        return False
    return witness(con, ref_rows, cand_rows) is not None
