"""
reports/paired_comparison.py — stage 6's reporter. Separate from stage 5's by design.

reports/by_reference_completeness.py carries THE_13 / BORDERLINE_5 / THE_18 and is the script every stage-5
number was produced by. Editing its population would silently restate C1, C2, C4 and C4R
against a set they were never scored on, so stage 6 gets its own with THE_ELEVEN and an
explicit SHAPE_ARTIFACTS line.

The shape artifacts are printed on every run and never counted. That is not cosmetic: T37
reached majority-pass under both C5 arms, so the pre-registered exclusion decided the sign of
stage 6's result and a reader must be able to see it.
"""
import math
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from core import gold_questions                                           # noqa: E402
from generation import orchestrator as orch                    # noqa: E402
from retrieval import freeze_manifest, metrics as mm                   # noqa: E402

THE_ELEVEN = "R03 T02 T08 T12 T20 T21 T26 T31 T33 T38 T40".split()
SHAPE_ARTIFACTS = ["T18", "T37"]
NEEDS_ABSENT_LITERAL = ["R03", "T12", "T31", "T40"]     # value sampling's population
NULL_ANY_OF_ELEVEN = 0.176


def counts(cfg):
    recs = orch.load_records(os.path.join(ROOT, "runs", "generation", f"{cfg}_raw.jsonl"))
    out, graded = {}, {}
    for i in sorted({r["run_index"] for r in recs}):
        for x in orch.grade_run(recs, i, "A", persist=False, partial=False)["results"]:
            graded.setdefault(x["question_id"], []).append(x["outcome"])
    for q, o in graded.items():
        out[q] = sum(v == "PASS" for v in o)
    return out, graded, recs


def clustered_ci(deltas):
    """95% CI on the TOTAL, clustered by question. Questions are the unit; five runs of one
    question are not five independent observations."""
    n = len(deltas)
    if n < 2:
        return 0.0, 0.0
    h = 1.96 * statistics.stdev(deltas) * math.sqrt(n)
    return sum(deltas) - h, sum(deltas) + h


def var_run_unbiased(x, n_runs):
    """Unbiased estimator of Var(Bin(n_runs, p)) from one observed pass count x.

    E[x(n-x)/(n-1)] = n*p*(1-p) exactly. This is the estimator the 2026-08-25 statistical
    audit used (as X(5-X)/4) to produce the published fixed-question intervals; it is written
    with a general (n_runs - 1) denominator so a config run at other than 5 runs cannot pass
    through it silently.
    """
    if n_runs < 2:
        raise ValueError(f"n_runs must be >= 2 to estimate a within-question variance; got {n_runs}")
    if not 0 <= x <= n_runs:
        raise ValueError(f"pass count {x} outside [0, {n_runs}]")
    return x * (n_runs - x) / (n_runs - 1)


def fixed_question_interval(x_counts, y_counts, n_runs):
    """FIXED-QUESTION 95% interval on the TOTAL. Sum(d_i) +- 1.96*sqrt(Sum_i Var_run(X_i)+Var_run(Y_i)).

    The target is `docs/estimator_target.md`'s DEFAULT: "given THESE questions, how much of the
    observed difference could be run-to-run sampling?" It uses only WITHIN-question run variance
    and never looks at between-question spread, which is why it is narrower than clustered_ci().

    Pure computation: it takes pass counts and returns the interval plus its intermediates. It
    reads no file and no published figure, so a reproduction against the audit is a comparison
    of two independent computations rather than a restatement of one.

    BIAS OF THE HALF-WIDTH -- DIRECTION KNOWN, MAGNITUDE UNMEASURED. Stated here at the point of
    use because it qualifies every interval this function returns:

      * var_run_unbiased() is UNBIASED for the variance: E[x(n-x)/(n-1)] = n*p*(1-p).
      * The half-width uses the SQUARE ROOT of a sum of those estimates. sqrt is concave, so by
        Jensen's inequality E[sqrt(V)] < sqrt(E[V]). The half-width is therefore DOWNWARD-biased
        even though the variance estimate feeding it is not. Unbiasedness does not survive the
        square root.
      * A degenerate draw -- x = 0 or x = n_runs -- returns exactly 0.0. That is correct when the
        true p is 0 or 1 and an underestimate whenever it is not: a question with true p = 0.03
        returns x = 0 about 86% of the time and contributes exactly zero, while its true
        run-to-run variance is 0.145. The estimate is thus zero-inflated and right-skewed, which
        WIDENS the Jensen gap rather than leaving it at its symmetric-case size.
      * MEASURED on the population this producer uses for C5b vs C4 (C5b's 38 reference-complete
        questions): 23 of those 38 are degenerate under BOTH configs and contribute exactly zero
        to the variance sum; 34 of 38 are degenerate under at least one. So most of the
        population contributes nothing to the width.
      * DIRECTION: the interval is TOO NARROW. MAGNITUDE: unmeasured -- no session has quantified
        the gap, and this docstring does not estimate it.
      * clustered_ci() does NOT have this property. It takes sd(d_i) ACROSS questions, which
        captures between-question spread regardless of whether any individual question's five
        runs were degenerate, so per-question degeneracy does not zero out its input.

    WHERE THIS BEARS. C5b - C4 is the one comparison whose verdict the estimator choice decides:
    it spans zero under clustered and EXCLUDES zero under fixed-question. That exclusion holds
    only under this estimator, and the bias direction above is toward FALSE EXCLUSION -- a
    too-narrow interval is more likely to exclude zero than a correctly-sized one. This is stated,
    not corrected: `docs/estimator_target.md` is committed and makes fixed-question the default,
    and no number here is widened or adjusted on account of it.
    """
    if set(x_counts) != set(y_counts):
        raise ValueError("x_counts and y_counts cover different questions; "
                         "a fixed-question interval over differing sets compares different questions")
    qs = sorted(x_counts)
    if not qs:
        raise ValueError("empty population")
    var_sum = sum(var_run_unbiased(x_counts[q], n_runs) + var_run_unbiased(y_counts[q], n_runs)
                  for q in qs)
    total = sum(x_counts[q] - y_counts[q] for q in qs)
    half = 1.96 * math.sqrt(var_sum)
    degenerate_both = sum(1 for q in qs
                          if x_counts[q] in (0, n_runs) and y_counts[q] in (0, n_runs))
    return {
        "lo": total - half, "hi": total + half, "total": total, "half_width": half,
        "var_sum": var_sum, "n": len(qs), "n_runs": n_runs,
        "degenerate_both": degenerate_both,
    }


def fixed_question_population(comp, bcomp):
    """Choose the population a fixed-question interval may honestly be computed over, and NAME it.

    Returns (population, label, identical). This exists as a named function rather than inline in
    main() because it is the decision that keeps a printed interval from comparing different
    questions, and a decision that matters is easier to test when it has a name.

      * Sets IDENTICAL -> the population is that set, and the interval is directly comparable to
        a clustered interval computed over the same set.
      * Sets DIFFER -> the only population on which both configs answer the SAME questions is
        their INTERSECTION. Sum(d_i) over the treatment's own set would pair each question with
        itself under a config whose reference set does not contain it, which is the defect
        STATUS.md's headline table warns about ("C1's 49.1% beside C4's 51.1% is a comparison
        over different questions and means nothing").

    The label is returned rather than left to the caller because `docs/estimator_target.md` makes
    an undeclared population unpublishable: an interval printed without saying what it is over is
    that same failure one level down.
    """
    if set(comp) == set(bcomp):
        return sorted(comp), f"the {len(comp)} reference-complete under BOTH", True
    common = sorted(set(comp) & set(bcomp))
    return common, f"the COMMON {len(common)}", False


def fixed_question_ci(cfg, base, expect_n):
    """Load run files and manifests, apply the population rule, return fixed_question_interval().

    WHAT THIS REQUIRES BEYOND COMMITTED CODE AND COMMITTED RUN FILES -- stated here at the point
    of use, because a reader who runs this should learn what the number depends on before they
    quote it:

      * A BUILT DATABASE. counts() calls orchestrator.grade_run, which regrades every record
        against `warehouse/wine.duckdb`. That file is GITIGNORED (.gitignore:2). Cloning the repository
        and running this does not reproduce the interval; it fails to open the database.
      * `warehouse/build_meta.json`, ALSO GITIGNORED (.gitignore:12), which supplies the build anchor.
        `grading/dates.py`'s build_anchor() falls back to `datetime.date.today()` when that sidecar
        is missing -- the WALL CLOCK -- against CLAUDE.md's "Nothing reads the wall clock. Every
        date derives from the build anchor."
      * MEASURED 2026-09-02, and this is why the fallback matters here: with the correct database
        present but `warehouse/build_meta.json` absent, this function returns a DIFFERENT interval and
        raises nothing -- [-28.5015, -9.4985], total -19, var_sum 23.5000, against the at-anchor
        [-27.3998, -8.6002], total -18, var_sum 23.0000. One question moves (T03, 4/5 -> 2/5
        under C5b). Nothing in this path detects it, and the wrong number is wall-clock dependent,
        so it would differ again on another day.

    So the honest statement of the interval's provenance is: recomputed from the committed run
    records and the committed frozen manifests, THROUGH a regrade that requires a correctly built
    database at the recorded fingerprint and its gitignored anchor sidecar. It is not reproducible
    from committed artifacts alone. No guard is added here for it -- the absence of a fingerprint
    check on this path is already recorded as `eval/stage4/cold_review_checks.py`'s X3, and adding
    one is separate work.

    POPULATION, BY RULE AND NEVER BY A COUNT: q is in iff q is in metrics.ANSWERABLE and the
    config's OWN frozen manifest marks it reference_complete -- the same rule main() already
    applies. `expect_n` is a TRIPWIRE, not the definition: the rule selects, and expect_n only
    asserts that it selected what the caller believed. A population that drifts raises here
    instead of silently producing an interval over a different set of questions.
    """
    c, cgraded, _ = counts(cfg)
    b, bgraded, _ = counts(base)
    man, bman = freeze_manifest.load(cfg), freeze_manifest.load(base)
    comp = [q for q in mm.ANSWERABLE if man["entries"][q]["reference_complete"]]
    bcomp = [q for q in mm.ANSWERABLE if bman["entries"][q]["reference_complete"]]
    if len(comp) != expect_n:
        raise ValueError(
            f"population rule selected {len(comp)} questions, expected {expect_n}. "
            f"The rule is the definition and it has drifted; the count is a tripwire and it fired.")
    if set(comp) != set(bcomp):
        raise ValueError(
            f"{cfg} and {base} reference-complete sets differ "
            f"(symmetric difference {sorted(set(comp) ^ set(bcomp))}); "
            f"a fixed-question interval over them would compare different questions")
    runlens = {len(cgraded[q]) for q in comp} | {len(bgraded[q]) for q in comp}
    if len(runlens) != 1:
        raise ValueError(f"run count is not uniform across the population: {sorted(runlens)}")
    n_runs = runlens.pop()
    return fixed_question_interval({q: c[q] for q in comp}, {q: b[q] for q in comp}, n_runs)


def main(cfg, base="C4"):
    c, graded, recs = counts(cfg)
    b, bgraded, _ = counts(base)
    man, bman = freeze_manifest.load(cfg), freeze_manifest.load(base)
    a = []
    p = a.append
    p("=" * 78)
    p(f"STAGE 6 — {cfg} against {base}")
    p("=" * 78)
    hashes = {r.get("question_order_hash") for r in recs}
    p(f"  order hash {hashes}   manifest {sorted({r.get('retrieval_manifest_sha') for r in recs})}")
    p("")
    fired = [q for q in THE_ELEVEN if c[q] >= 3]
    p(f"  FALSIFIER — any of the ELEVEN at majority-pass (null {NULL_ANY_OF_ELEVEN})")
    p(f"    {fired or 'none'}  ->  {'DISPROVED' if fired else 'not fired'}")
    p("    " + "  ".join(f"{q} {c[q]}/5" for q in THE_ELEVEN))
    p("")
    p("  SHAPE ARTIFACTS — reported, never counted toward a firing:")
    for q in SHAPE_ARTIFACTS:
        flag = "  <-- MAJORITY-PASS; excluded in advance, and the exclusion is load-bearing" \
               if c[q] >= 3 else ""
        p(f"    {q} {c[q]}/5   ({base} {b[q]}/5){flag}")
    p("")
    comp = [q for q in mm.ANSWERABLE if man["entries"][q]["reference_complete"]]
    inc = [q for q in mm.ANSWERABLE if not man["entries"][q]["reference_complete"]]
    bcomp = [q for q in mm.ANSWERABLE if bman["entries"][q]["reference_complete"]]
    common = sorted(set(comp) & set(bcomp))
    p("  CONDITIONED on reference_complete:")
    for lab, qs in (("complete", comp), ("incomplete", inc)):
        n = len(qs) * 5
        p(f"    {lab:11} n={len(qs):2}  {cfg} {sum(c[q] for q in qs)}/{n} = "
          f"{100*sum(c[q] for q in qs)/n:.1f}%")
    p("")
    d = [c[q] - b[q] for q in comp]
    lo, hi = clustered_ci(d)
    p(f"  vs {base} on {cfg}'s {len(comp)} complete: {sum(d):+d} records, "
      f"TARGET=CLUSTERED 95% CI [{lo:+.0f}, {hi:+.0f}]"
      f"{'  <- spans zero' if lo < 0 < hi else ''}")
    fqpop, fqlabel, fqident = fixed_question_population(comp, bcomp)
    nr = {len(graded[q]) for q in fqpop} | {len(bgraded[q]) for q in fqpop}
    if not fqpop:
        p(f"     TARGET=FIXED-QUESTION not computed: {cfg} and {base} share no "
          f"reference-complete question")
    elif len(nr) != 1:
        p(f"     TARGET=FIXED-QUESTION not computed: run count not uniform {sorted(nr)}")
    else:
        fq = fixed_question_interval({q: c[q] for q in fqpop}, {q: b[q] for q in fqpop},
                                     sorted(nr)[0])
        p(f"     TARGET=FIXED-QUESTION 95% CI [{fq['lo']:+.1f}, {fq['hi']:+.1f}] over {fqlabel}"
          f"{'  <- spans zero' if fq['lo'] < 0 < fq['hi'] else '  <- EXCLUDES zero'}"
          f"   (the DEFAULT target, docs/estimator_target.md)")
        if not fqident:
            p(f"       ^ the two reference-complete sets DIFFER (symmetric difference "
              f"{sorted(set(comp) ^ set(bcomp))}), so this is computed on their intersection —"
              f" NOT on {cfg}'s {len(comp)}, which the clustered figure above uses. "
              f"The two lines are over DIFFERENT question sets and are not comparable.")
        p(f"     its inputs, recomputed from the run records: sum_i Var_run(X_i)+Var_run(Y_i) = "
          f"{fq['var_sum']:.4f}, half-width {fq['half_width']:.4f}")
        p(f"     {fq['degenerate_both']}/{fq['n']} questions degenerate under BOTH configs and "
          f"contributing exactly 0 -- see fixed_question_interval's docstring: the half-width is "
          f"downward-biased, direction known, magnitude unmeasured")
    if set(comp) != set(bcomp):
        dc = [c[q] - b[q] for q in common]
        lo2, hi2 = clustered_ci(dc)
        p(f"  COMMON SET n={len(common)} (the sets differ — the above is NOT a like-for-like "
          f"comparison): {sum(dc):+d}, CI [{lo2:+.0f}, {hi2:+.0f}]")
    p("")
    fr = sum(1 for q in mm.ANSWERABLE for o in graded[q] if o == "DECLINE_INCORRECT")
    p(f"  FALSE REFUSALS {fr} of {len(mm.ANSWERABLE)*5}   "
      f"(C0 0 / C1 53 / C2 20 / C4 30 / C4R 52)")
    p(f"  REGISTER retrieved {sum(man['entries'][q]['register_retrieved'] for q in mm.ANSWERABLE)}/49")
    p("")
    p("  VALUE-SAMPLING POPULATION — the eleven split by whether an absent literal blocks them:")
    p(f"    needs an absent literal ({len(NEEDS_ABSENT_LITERAL)}): {' '.join(NEEDS_ABSENT_LITERAL)}")
    other = [q for q in THE_ELEVEN if q not in NEEDS_ABSENT_LITERAL]
    p(f"    does not ({len(other)}): {' '.join(other)}")
    p("    A value-sampling result would speak to the first group only.")
    return "\n".join(a)


if __name__ == "__main__":
    print(main(sys.argv[1] if len(sys.argv) > 1 else "C5b",
               sys.argv[2] if len(sys.argv) > 2 else "C4"))
