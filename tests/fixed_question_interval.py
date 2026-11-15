"""
tests/fixed_question_interval.py — checks for the FIXED-QUESTION estimator producer.

Every check below names, in its own docstring, THE INPUT THAT MAKES IT FAIL. A check with no
such input is the class `docs/eval_limitations.md` 18 tracks (8 instances, 9 checks, four of
them written while fixing the previous one), and the moment of writing a guard is the
high-risk moment rather than a safe one.

T1, T2, T3, T4 and T5 are negative controls by construction: each plants a violation and the
check passes only if the producer rejects it. T1 additionally discriminates the (n-1)
denominator from n, which is the single most likely implementation error.

Run: python3 tests/fixed_question_interval.py
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "reports"))

import paired_comparison as S                                        # noqa: E402

FAILURES = []
RESULTS = []


def check(label, ok, detail):
    RESULTS.append((label, ok, detail))
    if not ok:
        FAILURES.append(label)
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}: {detail}")


def raises(fn, *a, **k):
    try:
        fn(*a, **k)
    except Exception as e:
        return type(e).__name__, str(e)
    return None, None


def t1_analytic():
    """T1 — analytic hand case, and it discriminates the denominator.

    4 questions, X_i = 2 and Y_i = 3 for all i, n_runs = 5.
      unbiased (n-1)=4:  per q  2*3/4 + 3*2/4 = 3.0   -> var_sum 12.0
                         half = 1.96*sqrt(12) = 6.789639..., total = -4
                         interval [-10.789639, +2.789639]
      plug-in     n=5:   per q  2*3/5 + 3*2/5 = 2.4   -> var_sum  9.6
                         half = 1.96*sqrt(9.6) = 6.072858..., interval [-10.07, +2.07]

    FAILS IF: the producer uses the n denominator instead of (n-1), or any other estimator —
    every one of them moves var_sum off 12.0 and the interval off the hand-computed value.
    The expected numbers here were computed by hand in the plan at f345b11, BEFORE this code
    existed, so they are not a restatement of what the code happens to return.
    """
    x = {f"Q{i}": 2 for i in range(4)}
    y = {f"Q{i}": 3 for i in range(4)}
    r = S.fixed_question_interval(x, y, 5)
    exp_half = 1.96 * math.sqrt(12.0)
    ok = (abs(r["var_sum"] - 12.0) < 1e-9 and abs(r["total"] - (-4)) < 1e-9
          and abs(r["half_width"] - exp_half) < 1e-9
          and abs(r["lo"] - (-4 - exp_half)) < 1e-9)
    check("T1 analytic hand case (discriminates /(n-1) from /n)", ok,
          f"var_sum={r['var_sum']:.4f} (hand: 12.0000; /n form would give 9.6000), "
          f"interval [{r['lo']:.6f}, {r['hi']:.6f}] (hand: [-10.789639, +2.789639])")


def t2_population_drift():
    """T2 — planted population drift: the rule selects 38, the caller asserts 37.

    FAILS IF: the producer returns an interval instead of raising. A producer that proceeds
    has encoded the count as the definition, which is the equivalence audit's "the 14" that
    selected 31.
    """
    name, msg = raises(S.fixed_question_ci, "C5b", "C4", 37)
    ok = name == "ValueError" and "tripwire" in msg
    check("T2 population drift raises", ok, f"{name}: {msg[:88] if msg else 'DID NOT RAISE'}")


def t3_non_identical_sets():
    """T3 — planted non-identical question sets between the two configs.

    FAILS IF: the producer computes an interval across sets that differ. Sum(d_i) over
    differing sets compares different questions, which is the defect STATUS.md's own headline
    table warns about ("C1's 49.1% beside C4's 51.1% ... means nothing").
    """
    x = {"A": 2, "B": 3}
    y = {"A": 2, "C": 3}
    name, msg = raises(S.fixed_question_interval, x, y, 5)
    ok = name == "ValueError" and "different questions" in msg
    check("T3 non-identical sets raise", ok, f"{name}: {msg[:88] if msg else 'DID NOT RAISE'}")


def t4_degenerate():
    """T4 — every question degenerate: all X_i = 0 and Y_i = 0.

    Correct behaviour is a ZERO-width interval, visibly a point. This is not an error; it is
    the honest output of the unbiased estimator on a fully degenerate draw, and the docstring
    on fixed_question_interval says what it costs.

    FAILS IF: the producer returns any non-zero width — that would mean it carries a variance
    floor or a smoothing term it does not declare, and it would no longer reproduce the
    published figure.
    """
    x = {f"Q{i}": 0 for i in range(6)}
    y = {f"Q{i}": 0 for i in range(6)}
    r = S.fixed_question_interval(x, y, 5)
    ok = r["var_sum"] == 0.0 and r["half_width"] == 0.0 and r["lo"] == r["hi"] == 0
    check("T4 fully degenerate gives zero width", ok,
          f"var_sum={r['var_sum']}, half={r['half_width']}, "
          f"interval [{r['lo']}, {r['hi']}], degenerate_both={r['degenerate_both']}/{r['n']}")


def t5_out_of_range_and_runcount():
    """T5 — a pass count outside its own denominator, and a run count too small to estimate.

    x = 6 at n_runs = 5 means the grading path is wrong; n_runs = 1 makes the (n-1)
    denominator zero and no within-question variance is estimable at all.

    FAILS IF: either returns a number. x=6 at n=5 would give 6*(5-6)/4 = -1.5, a NEGATIVE
    variance, which would silently shrink var_sum; n_runs=1 would raise ZeroDivisionError
    from arithmetic rather than a stated ValueError.
    """
    n1, m1 = raises(S.var_run_unbiased, 6, 5)
    n2, m2 = raises(S.var_run_unbiased, 2, 1)
    ok = n1 == "ValueError" and n2 == "ValueError"
    check("T5 out-of-range count and n_runs<2 raise", ok,
          f"x=6,n=5 -> {n1}; x=2,n=1 -> {n2}")


def t6_reproduction():
    """T6 — reproduction of the audit's published fixed-question interval for C5b - C4.

    Target [-27.4, -8.6], tolerance +-0.05 per endpoint, from the audit publishing to one
    decimal place (docs/fixed_question_producer_plan.md section 5).

    EVERY quantity here is recomputed from the run records and the frozen manifests. No value
    is read from any audit file or from anything downstream of one; the audit's 23.0014 and
    0.6053 appear nowhere in the code path and are printed only for the reader's comparison.

    FAILS IF: the producer returns anything outside the tolerance. Per the plan, a miss is a
    FINDING and nothing in the producer is adjusted to close it.
    """
    r = S.fixed_question_ci("C5b", "C4", 38)
    lo_ok = abs(r["lo"] - (-27.4)) <= 0.05
    hi_ok = abs(r["hi"] - (-8.6)) <= 0.05
    check("T6 reproduces the audit's [-27.4, -8.6] within +-0.05", lo_ok and hi_ok,
          f"n={r['n']} total={r['total']:+d} var_sum={r['var_sum']:.4f} "
          f"half={r['half_width']:.4f} -> [{r['lo']:.4f}, {r['hi']:.4f}]")
    print(f"        recomputed var_sum {r['var_sum']:.4f}  vs  audit-derived 23.0014 "
          f"(38 x its reported E[within] 0.6053) -- printed for comparison, not used")
    print(f"        {r['degenerate_both']}/{r['n']} questions degenerate under both configs")


def t7_population_chooser():
    """T7 — fixed_question_population picks the intersection when the sets differ, and says so.

    FAILS IF: it returns the treatment's own set on a differing pair, or reports identical=True
    for sets that are not identical. Either would put main() back to printing an interval that
    pairs a question with itself under a config whose reference set does not contain it.
    """
    same_pop, same_lab, same_id = S.fixed_question_population(["A", "B"], ["B", "A"])
    diff_pop, diff_lab, diff_id = S.fixed_question_population(["A", "B", "C"], ["B", "C", "D"])
    ok = (same_pop == ["A", "B"] and same_id is True
          and diff_pop == ["B", "C"] and diff_id is False and "COMMON" in diff_lab)
    check("T7 population chooser takes the intersection on differing sets", ok,
          f"identical -> {same_pop} identical={same_id}; "
          f"differing -> {diff_pop} identical={diff_id} label='{diff_lab}'")


def t8_main_does_not_print_over_differing_sets():
    """T8 — REGRESSION for F1. main() must not print a fixed-question interval over the
    treatment's set when the two configs' complete sets differ.

    C5b vs C1 differ by B01 T02 T06 T26 T35. The honest population is their intersection, 33,
    on which the total is -8 -- the same total the existing COMMON SET line reports.

    FAILS IF: main() prints the fixed-question interval over C5b's 38, which is what 771a9a1
    did. That produced [-10.9, +6.9] on a total of -2, a pair fixed_question_ci refuses. The
    check asserts the population is named in the printed line AND that the interval's centre is
    the common-set total, so reverting the fix fails it on both counts.
    """
    out = S.main("C5b", "C1")
    fqline = [ln for ln in out.split("\n") if "TARGET=FIXED-QUESTION" in ln]
    ok_line = len(fqline) == 1 and "COMMON 33" in fqline[0]
    ok_warn = "are not comparable" in out and "sets DIFFER" in out
    comp = [q for q in S.mm.ANSWERABLE if S.freeze_manifest.load("C5b")["entries"][q]["reference_complete"]]
    bcomp = [q for q in S.mm.ANSWERABLE if S.freeze_manifest.load("C1")["entries"][q]["reference_complete"]]
    pop, _, ident = S.fixed_question_population(comp, bcomp)
    c, _, _ = S.counts("C5b")
    b, _, _ = S.counts("C1")
    r = S.fixed_question_interval({q: c[q] for q in pop}, {q: b[q] for q in pop}, 5)
    treatment_total = sum(c[q] - b[q] for q in comp)
    ok_centre = r["total"] == -8 and r["n"] == 33 and treatment_total == -2
    check("T8 main() uses the common set on a differing pair (F1 regression)",
          ok_line and ok_warn and ok_centre,
          f"printed population named COMMON 33: {ok_line}; not-comparable warning: {ok_warn}; "
          f"common-set total {r['total']:+d} on n={r['n']} "
          f"(treatment-set total would be {treatment_total:+d} on n={len(comp)})")


if __name__ == "__main__":
    print("FIXED-QUESTION estimator — checks (each names its own failing input)")
    print("=" * 78)
    for fn in (t1_analytic, t2_population_drift, t3_non_identical_sets,
               t4_degenerate, t5_out_of_range_and_runcount, t6_reproduction,
               t7_population_chooser, t8_main_does_not_print_over_differing_sets):
        fn()
    print("=" * 78)
    print(f"{len(RESULTS) - len(FAILURES)}/{len(RESULTS)} passed"
          + (f"   FAILURES: {FAILURES}" if FAILURES else ""))
    sys.exit(1 if FAILURES else 0)
