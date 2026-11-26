Working notes from the build. Kept because saved results cite this file. It mentions internal documents that are not in this repository.

# The inferential target of a published interval

**Recorded 2026-08-26, between stage 6 and stage 7.** This file decides one thing: *what
population an interval published by this project is an interval over.* It moves no number,
restates no headline, and edits no code. The work it implies is listed in §4 and is not done
here.

The trigger is a decomposition reported by the stage 6 statistical audit: `clustered_ci()` in
`eval/stage6/summary.py` splits into **86.8% between-question heterogeneity and 13.2%
run-to-run noise**. That estimator answers *"what if I drew a fresh sample of questions from
the same population?"* The question set is a frozen, hand-written, deliberately trap-loaded
49 — not a draw from any population. The estimator therefore decides the verdict on at least
one comparison, and the project has never said which estimator it means.

`docs/build_map.md` pre-registered *"the clustered 95% CI … is the number to prefer where the
two disagree"* (`docs/build_map.md:3236`, `:3286`). That sentence names an estimator. It does
not name an inferential target, and the two are not the same thing.

---

## 1. Decision

**Two inferential targets exist. Both are legitimate. Every interval this project publishes
must declare which one it is.**

| target | the question it answers | formula |
|---|---|---|
| **FIXED-QUESTION** | Given *these* 49 questions, how much of the observed difference could be run-to-run sampling? | Σd_i ± 1.96·√( Σ_i Var_run(X_i) + Var_run(Y_i) ) |
| **CLUSTERED** (the current `clustered_ci`) | If I redrew the question set from the population these 49 were sampled from, what would I see? | Σd_i ± 1.96·sd(d)·√n |

- **FIXED-QUESTION is the default** for any claim of the form *"config X scored differently
  from config Y on this benchmark."* Nearly every claim this repository makes has that form.
- **CLUSTERED is retained** and is the correct estimator for any claim that generalises beyond
  the frozen 49 — e.g. *"exemplars hurt text-to-SQL."* Such a claim must be **flagged as
  generalising at the point it is made**, in the same sentence, not in a footnote.

**An interval with no declared target is not publishable.**

---

## 2. Why fixed-question is the default

The reasoning below is about the instrument. It makes no reference to any measured result or
to the direction of any comparison, and a reader should check that it does not.

**The 49 questions are a purposive instrument, not a draw.** They were hand-written to hit
named trap classes. `docs/known_traps.md` is the enumeration of those classes, and each
question exists because a class needed covering. Nothing sampled them, and there is no frame
they could be resampled from.

**The set has known, deliberate idiosyncrasies, and they are recorded in this repository.**
`docs/eval_limitations.md` §7 measures that **18 of 38 trap questions name the discriminator in
the question text** — *"actually got shipped"* → `shipped_bottles`, *"currently"* →
`is_latest_for_channel`, and sixteen more, listed there by question id. That entry classifies
the property as a design choice and states that any published number must be described as
measured *with a disambiguating question*. A set whose phrasing was chosen this way is not a
sample of how questions arrive; treating it as one imports a between-question spread that was
authored rather than observed.

> **Pointer correction.** The task that commissioned this file cited that finding as *parked
> item B25*. There is no B25 — `docs/parked_items.md` uses `D`-prefixed ids and its highest is
> `D26`. The finding is `docs/eval_limitations.md` §7 (line 193), which is a measured
> limitation, not a parked item. Cited here at its real location so the claim is checkable.

**Every claim currently made is about this harness.** `README.md` describes its numbers as
scored on 49 answerable questions against a specific corpus, model, run count and CPU build,
and `docs/eval_limitations.md` §6 says outright that the score *"is not a general text-to-SQL
score and must not be published as one."* The project does not claim, and does not have the
design to support, a general result about exemplars, about retrieval, or about anything else
beyond this schema and these questions.

**Between-question heterogeneity is a property of the instrument.** Questions differ from each
other because they were built to differ. Where the instrument is held fixed — the same 49, the
same order hash, the same manifest — that spread is not uncertainty about the answer to the
question being asked. It is the shape of the ruler, and it does not vary between the two
configs being compared.

---

## 3. Limitation — this decision is after the fact

**This decision is being recorded AFTER the intervals were computed and AFTER their directions
are known.** The pre-registration named *"the CI"* as decisive but never named a target, so
**no target was pre-registered and this decision cannot claim to have been.** Nothing in git
distinguishes a target chosen on principle from a target chosen to fit a result that was
already on the page. That is the honest position and it is not softened here.

What partially preserves it, and what a reader must be able to check:

1. It is committed **alone and before any headline is restated.** The commit that carries this
   file touches nothing under `eval/`, `README.md` or `STATUS.md`.
2. The reasoning in §2 is about the instrument only and **makes no reference to the direction
   of any comparison.**
3. **Both intervals are recorded below for all four comparisons**, so the reader sees exactly
   what the choice changes — including where it changes nothing.

### Both intervals, four comparisons

Clustered intervals are quoted from where the repository already publishes them. Fixed-question
intervals are quoted only where the stage 6 audit supplied one.

| # | comparison | Σd | CLUSTERED (published) | FIXED-QUESTION | source of the clustered figure |
|---|---|---|---|---|---|
| 1 | **C5b − C4**, C5b's 38 reference-complete | **−18** | **[−44, +8]** spans zero | **[−27.4, −8.6]** excludes zero — **PRODUCED** | `docs/build_map.md` §"C5n — MEASURED"; `STATUS.md` stage-6 checklist |
| 2 | **C5n − C4**, same 38 | −9 | [−28, +10] spans zero | **[−18.6, +0.6]** spans zero — **PRODUCED** | `docs/build_map.md` §"C5n — MEASURED" |
| 3 | **C5b − C5n** | −9 | [−34, +16] spans zero | **[−18.2, +0.2]** spans zero — **PRODUCED** | `docs/build_map.md` §"C5n — MEASURED" |
| 4 | **C0R − C0**, all 49 | +8 | [−11, +27] spans zero | **[−3.7, +19.7]** spans zero — **QUOTED, NOT PRODUCIBLE** | `docs/build_map.md` §"C0-R — MEASURED" |

**Comparison 1 is the one where the choice decides the verdict**: the published interval spans
zero and the fixed-question interval does not.

> **The detection floor beside the seven cells that span zero — added 2026-09-03, §4 item 3
> applied to this table.** An interval bounds what was seen; a floor bounds what could have been
> seen, and a cell reading *spans zero* says nothing about which. At n=49 this harness cannot
> detect a difference smaller than **10–12 questions — 20 to 24 percentage points — at 80%
> power** (`docs/audits/audit-statistics-and-grader-2026-08-25.md` §1). **That figure is computed
> at n=49 pairs, which is the n of comparison 4 only.** Comparisons 1, 2 and 3 are over **38**
> questions, so for those three rows the floor is **indicative and not exact**, and no MDE at
> n=38 has been computed in this repository. **No cell in this table is evidence that a
> difference is zero.**

> **PRODUCED 2026-09-03 — rows 1, 2 and 3 are now output of committed code; row 4 is not, and
> the two states are tagged differently in the table above for that reason.** §4 item 5's verb is
> *computed*; the FILLED note below records that all four cells arrived **quoted** from the audit.
> The producer is **`fixed_question_interval()` in `eval/stage6/summary.py`**, committed at
> `771a9a1` and reached by that module's `main()`. It reads pass counts recomputed from the
> committed run records and no published figure. One invocation per row, runnable as written from
> the repository root:
>
> | # | invocation | what it printed | full precision | against the cell |
> |---|---|---|---|---|
> | 1 | `python3 eval/stage6/summary.py C5b C4` | `[-27.4, -8.6]` over the 38 reference-complete under BOTH, `var_sum 23.0000`, half-width `9.3998` | `[−27.3998, −8.6002]` | equal at the cell's one decimal place |
> | 2 | `python3 eval/stage6/summary.py C5n C4` | `[-18.6, +0.6]` over the 38 reference-complete under BOTH, `var_sum 24.0000`, half-width `9.6020` | `[−18.6020, +0.6020]` | equal at the cell's one decimal place |
> | 3 | `python3 eval/stage6/summary.py C5b C5n` | `[-18.2, +0.2]` over the 38 reference-complete under BOTH, `var_sum 22.0000`, half-width `9.1932` | `[−18.1932, +0.1932]` | equal at the cell's one decimal place |
>
> **No published value moved.** Each computed interval equals its cell at the precision the cell
> carries, so this is a change of **provenance and not of number**: the same three figures, now
> produced rather than transcribed. Had any differed, the disagreement would have been a finding
> about either the audit's arithmetic or the producer, and neither would have been reconciled here.
>
> **Row 4 — `C0R − C0` — is NOT PRODUCIBLE by this producer.** Two reasons, both MEASURED at this
> commit, either sufficient alone:
>
> 1. **Neither config has a committed manifest.** `freeze.load('C0')` and `freeze.load('C0R')`
>    both raise `FileNotFoundError`; `eval/stage5/manifests/` carries a committed `{config}.json`
>    for C1, C2, C4, C4R, C5a, C5b, C5n and C6, and none for C0 or C0R. The population rule —
>    *q is in iff the config's own frozen manifest marks it `reference_complete`* — therefore
>    cannot be evaluated, and both `main()` and `fixed_question_ci()` abort there.
>    `python3 eval/stage6/summary.py C0R C0` →
>    `FileNotFoundError: .../eval/stage5/manifests/C0R.json`. Independently measured six days
>    earlier at `docs/audits/d46-sweep-2026-08-27.md` §"Note on F35".
> 2. **The producer cannot address the C0 revision this row is about, and this reason survives
>    fixing the first.** `counts(cfg)` reads `eval/runs/stage4/{cfg}_raw.jsonl`, so `counts('C0')`
>    loads `C0_raw.jsonl` — the superseded **v1** run, 78/245 = 31.8%. Row 4's Σd of **+8** is
>    `C0R_raw` 127/245 against **`C0_raw_v3.jsonl`** 119/245, the published 48.6%; the four C0
>    revisions give +49 (v1), +14 (v2), **+8 (v3)** and +55 (v4), so v3 is identified by exhaustion
>    and not by inference. Through `counts('C0')` the total would be **+49** and the interval
>    `[+38.9, +59.1]` — a different comparison. No config id in the `{cfg}_raw.jsonl` naming
>    reaches v3. The same v1-for-v3 hazard is on record at one other site,
>    `docs/validator_closure_audit.md` §"1.5 The stage-4 exit checklist quotes v1 evidence for the
>    v3 baseline"; against **this producer** it is recorded here for the first time.
>
> Row 4's figure is unchanged and stays quoted from the audit. Stated so the tag is not read as
> stronger than it is: `fixed_question_interval` **is** a pure function of pass counts, and
> hand-fed the two files' counts over all 49 `metrics.ANSWERABLE` it returns `[−3.6780, +19.6780]`
> — row 4's cell. That reproduces the arithmetic but not the provenance, because the population
> and the baseline file were chosen by a session rather than selected by a committed rule, which
> is the transcription item 5's verb exists to exclude. It is **not** counted as produced.
>
> **What this commit falsifies elsewhere in this file, uncorrected.** §5's *Confidence* paragraph
> states that every figure in §3 is *quoted* and that *"nothing in this document was computed by
> the session that wrote it"*. That is no longer true of rows 1, 2 and 3. §5 is not edited here by
> instruction; the correction is parked, and is recorded at the falsifying commit rather than left
> for a reader to discover. **Forward pointer added 2026-09-03 at the next commit: that parked
> correction is DONE — §5's *Confidence* paragraph now states what is computed, by which commit,
> and what remains quoted. This note is left as written; it records what was true at the
> falsifying commit.**

> **FILLED 2026-08-28.** All four fixed-question cells are now populated from
> `docs/audits/audit-statistics-and-grader-2026-08-25.md` §2, which was committed at `af11000`
> after this table was written. **Only comparison 1 changes verdict between the two targets**;
> 2, 3 and 4 span zero under both. The paragraph below is kept because it records what was true
> when the decision was made — that the figures had no checkable source — and that is the
> condition the decision was taken under.

~~**Three of the four fixed-question cells are empty, and the emptiness is load-bearing.**
~~The stage 6 statistical audit is not a file in this repository — its decomposition, its
finding 3 and the `[−27.4, −8.6]` interval reach this document through the task that
commissioned it and cannot be re-derived from anything committed here.~~ **CORRECTED
2026-08-27: both clauses were falsified by `af11000` on 2026-08-26.** The audit **is** in this
repository, at `docs/audits/audit-statistics-and-grader-2026-08-25.md`, and its decomposition
(§2), its finding 3 (§1) and the `[−27.4, −8.6]` interval (§2's comparison table) are all
readable there. Struck, not deleted — the sentence was true when written, and what it records
is that this document once had no checkable source. **The cells below are still empty**, which
is the load-bearing part and is unaffected: the three missing intervals are computable from
the audit but have not been computed here. Computing the missing three is pending work
in §4 and is **not** done in this file, because doing it would make this a measurement commit
rather than a decision commit. Until they are computed, **it is unknown whether the choice of
target changes the verdict on comparisons 2, 3 and 4**, and no reading of this table should
assume it does not.~~

Two further comparisons carry published clustered intervals and are **not** in the audit's four
— C5b − C5a on the common 34 (−8, CI [−23, +7], `docs/build_map.md:2427`) and C6 − C4 on the
complete set (−4, CI [−27, +19], `docs/build_map.md:2722`). They are named here so a reader can
see that the table above is a subset, not the whole inventory. They inherit the same rule: no
declared target, not publishable.

---

## 4. What this changes — named, not done

Pending work. None of it is executed in this commit.

> **State added 2026-09-03. All five items below have been serviced** — item 5 against its
> own final clause, with a residual under its own verb, and the other four outright.
> **None of them is a pending task as written.** Their state is recorded
> beneath the list, in *"State of the five"* — read that before acting on any item here.
> **The item texts and this section's heading are left exactly as committed**: the heading
> is how other files cite this section, and the items are what their state is about.
>
> **AMENDED 2026-09-03, at the commit that corrected item 4's gloss.** The sentence above is
> kept as committed and is now true of the heading and of four items, not five. **Item 4's
> final sentence is struck and corrected in place**, because it is a pointer into §5 and §5 is
> the statement it points at: correcting either alone would leave this file citing a claim it no
> longer makes, which is why the two are one act. The struck text is left visible, so the state
> table below and the two `STATUS.md` entries that quote it still resolve at HEAD. **This
> section's heading and the other four item texts are byte-unchanged.**

1. **`eval/stage6/summary.py` must emit both intervals, each labelled with its target.** Today
   it emits one, unlabelled, on the same line as the delta.
2. **C5b − C4 must be restated under the declared target**, in every place the pair appears —
   which includes `STATUS.md`, `docs/build_map.md` and `docs/reviewer_context.md:169`.
3. **Every reported null must carry the MDE beside it** — approximately **10–12 records of 49,
   20–24 pp at 80% power**, per audit finding 3. A null without an MDE beside it says "no
   effect was detected" while reading as "no effect exists".
4. **The complete-stratum figures must be stated alongside the restatement**: **C4 51.1% on
   n=38 against C5b 41.6% on the same 38** (`docs/build_map.md:2409`, 97/190 against 79/190).
   ~~That is an independent route to the same conclusion — see §5.~~ **CORRECTED 2026-09-03: it
   is not an independent route, and it is not a second measurement.** 97 − 79 **is** comparison
   1's Σd of −18, written as two totals instead of one difference. **MEASURED at this commit**
   through the committed producer: `python3 eval/stage6/summary.py C5b C4` prints
   `complete n=38  C5b 79/190 = 41.6%` and `-18 records` in the same run, and
   `python3 eval/stage6/summary.py C4 C5b` prints `C4 97/190 = 51.1%` and `+18 records` on the
   identical 38; Σᵢ(C5bᵢ − C4ᵢ) = 79 − 97 = **−18**, the two quantities differing by 0. What the
   stratum figures are independent **of** is the **estimator choice**, not the measurement — a
   raw count difference on a fixed set is the same arithmetic under either inferential target —
   and a fault in the run records or in the grader moves both together. **See §5, corrected in
   the same act.** Struck and not deleted: the sentence is quoted in the state table below and
   at two `STATUS.md` sites, and it is what their state is about.
5. **Comparisons 2, 3 and 4 above need their fixed-question intervals computed** before the
   table in §3 is complete.

### State of the five — established 2026-09-03 from the repository, at `60a4409`

**§4 was written on 2026-08-26 as a plan and carried no state for eight days. Every one of the
five has been serviced, and three of them were serviced wholly or partly by a mechanism that
never mentions this file** — the stage 1–6 review's **W3 exit-checklist boxes**
(`docs/review_exit_checklist.md` §"W3 — Stages 5-6, statistics"). Two mechanisms covered the
same ground and neither knew about the other, so a session opening §4 read five pending items
when none were pending. **The route column is therefore not decoration; it is the finding.**

Read the state cells the way `docs/assumptions.md`'s status column is read — what was measured,
the commit that did it, and the file that owns the result — and the citations in the form
`docs/review_exit_checklist.md` uses for a tick. **SERVICED here is not a tick.** This table
certifies nothing, and no box, register entry or checklist outside §4 is marked satisfied by it.
Each item's own text is left exactly as committed on 2026-08-26.

| # | state | serviced by | route | residual, and where it is owned |
|---|---|---|---|---|
| **1** | **SERVICED.** MEASURED at `60a4409`: `python3 eval/stage6/summary.py C5b C4` prints a `TARGET=CLUSTERED` line and a `TARGET=FIXED-QUESTION` line, each naming its target, and the fixed-question line names the population it is over. The before-state is item 1's own description and is readable — `git show 386ec35:eval/stage6/summary.py` prints one interval on the delta line, labelled `clustered 95% CI`, with no target | `771a9a1`, amended by `ae4d04b` | **§4 — the one item this file actually drove.** `771a9a1`'s message cites *"estimator\_target.md section 4 item 1"*, and the design pass `f345b11` quotes item 1 verbatim in `docs/fixed_question_producer_plan.md` §6. A second route was co-cited in both: **W3 box 2**, *"each has a named, committed producer"* | `ae4d04b` records that on a pair whose reference-complete sets differ, the clustered line still uses the treatment's own set while the fixed-question line uses the intersection. Parked there, not extended. **`docs/parked_items.md` D28's trigger is this same edit and fired at `771a9a1`** — see the note below the table |
| **2** | **SERVICED, in two commits five days apart.** MEASURED at `60a4409`: `git log -S 'FIXED-QUESTION' --` returns `d77c8bf` for `STATUS.md` and `e6b3e45` for `docs/build_map.md` and `docs/reviewer_context.md` — the three sites item 2 names | `d77c8bf` (`STATUS.md`), `e6b3e45` (the other two) | **Split.** `d77c8bf` is *"Piece 1"* of the W3 restatement series and its subject is **W3 box 2**'s wording; it names no §4 item. `e6b3e45` cites **§4 item 2** in its own `STATUS.md` bullet. So half of item 2 was serviced five days before any session read §4 for it | `e6b3e45` records `docs/parked_items.md` **D29**'s trigger as FIRED and DECLINED: the two published clustered intervals outside the audit's four still declare no target, and D29 stays OPEN with its trigger spent |
| **3** | **SERVICED.** MEASURED at `60a4409`: `STATUS.md` §"How to read an interval or a null in this repository" names six null-publication files where it previously named three, and §3 of this file carries the floor note that commit added, marked *"§4 item 3 applied to this table"* | `c703dea` | **§4 and W3 together, both named in the commit.** Its first body line is *"`docs/estimator_target.md` §4 item 3 and W3's null-inventory box, applied"*. §4 named the obligation; the box named the population to apply it over | Two findings parked and not fixed by that commit — `docs/parked_items.md` **D110** and **D111**. W3's null-inventory box is UNTICKED at `60a4409`, which is a certification state and not a work state: the ticking session must not be the one that did the work |
| **4** | **SERVICED.** `60a4409` reports eight publication sites carrying the C5b − C4 claim: six already stated the stratum figures, one was the gap it closed, and one — `docs/build_map.md` §"THE HONEST PRECONDITION, stated first" — was deliberately left alone as pre-registered text. REPORTED from that commit, whose own enumeration is the evidence | two of the six at `57141d5`; four already carried the figures from their own stage-6 write-ups; the seventh at `60a4409` | **Mostly not §4, and this is the instance that made a state column necessary.** Two of the six — `STATUS.md` §"The headline" and `README.md` — were reached by the W3 box *"The complete-stratum figures are stated per config, C1 through C6"*, satisfied at `57141d5` and ticked at `7f93d60`, a route that never mentions this file. The other four carried the figures already because their own stage-6 write-ups print both splits — `docs/build_map.md` §"1. Branch E2, measured — and the exclusion was load-bearing" and §"C5n — MEASURED", `docs/reviewer_context.md`, and §5 of this file, which is the statement item 4 points at. `60a4409` cites §4 item 4 and found the work already six-eighths done | `60a4409` reports item 4's own gloss — *"an independent route to the same conclusion"* — as **inaccurate and left standing**, and states the accurate form at the site it edited. §4's sentence is unchanged here by instruction. See the note below the table. **UPDATED 2026-09-03 at the commit carrying this line: that residual is serviced** — item 4's gloss is struck and corrected in place, and §5, the statement it points at, is corrected in the same act. **SERVICED is still not a tick**, and the residual that remains is §5's heading, which is kept and carries a note saying why |
| **5** | **SERVICED against its own final clause.** MEASURED at `60a4409`: all four FIXED-QUESTION cells in §3's table are populated, and §3 carries the *"FILLED 2026-08-28"* note recording it | `d77c8bf` | **Not §4.** The W3 box *"The three not-computed fixed-question cells in `docs/estimator_target.md` §3 are filled from audit lines 213-215, or their absence is justified"*, ticked 2026-08-31 at `7f93d60`. `d77c8bf`'s subject names that box's work and no §4 item. `docs/parked_items.md` D27's closure block had anticipated the item — *"Filling them is §4 item 5 of that file"* — but the commit that did it came through W3 | **The item says *computed* and the cells were *quoted*** from `docs/audits/audit-statistics-and-grader-2026-08-25.md` §2, which §3's own FILLED note states. A committed producer has existed since `771a9a1` and has reproduced **comparison 1 only**; comparisons 2, 3 and 4 have never been run through it. That is a live gap under item 5's own verb and it is not closed by this table. **NARROWED 2026-09-03 at this commit, not closed.** MEASURED: comparisons **2 and 3 were run through the producer** and their cells equal its output at the one decimal place they carry — a provenance change, no published value moved — and comparison **4 was measured NOT PRODUCIBLE** for two independent reasons, no committed manifest for either config and `counts('C0')` resolving to the superseded v1 run rather than the v3 the row's Σd is against. Both are recorded with their invocations in §3's *"PRODUCED 2026-09-03"* note, and §3's table now tags a produced cell differently from the quoted one. **The residual is row 4 alone.** Two things this commit did NOT do: §5's *Confidence* paragraph — *"nothing in this document was computed by the session that wrote it"* — is falsified by it for rows 1-3 and is left standing by instruction (**corrected 2026-09-03 at the next commit; §5 now names what is computed, by which commit, and what remains quoted — row 4's residual under item 5's own verb is unaffected and stays open**); and the two not-producible reasons are stated, not fixed — no manifest was built for C0 or C0R and no config id was added for `C0_raw_v3.jsonl` |

**A register trigger fired while this state was being established, and is reported here, not
serviced.** `docs/parked_items.md` **D28** — *"`clustered_ci` returns a zero-width interval when
n < 2"* — carries **Trigger: the same edit that makes `summary.py` emit both intervals (§4 item
1 of `docs/estimator_target.md`)**. That edit is `771a9a1`. MEASURED at `60a4409`: D28 carries
no `CLOSED` block and no record that its trigger fired, and `clustered_ci`'s `if n < 2: return
0.0, 0.0` is unchanged in `eval/stage6/summary.py`. The entry is deliberately not edited — the
task that established this state was scoped to §4 and forbade servicing anything outside it —
so **D28 stands with a trigger that has fired, is unrecorded, and is spent.** The one adjacent
decision that was made is stated for the next session: `fixed_question_interval` raises on an
empty population only, and at n = 1 returns a defined interval, so the two estimators do not
today share the guard D28 asks them to share.

**Why this table exists rather than a fifth line of prose.** `docs/assumptions.md`'s 2026-08-19
sweep recorded the identical shape one register over — *"Nothing in the workflow walks back from
a measurement to the register that motivated it, so an entry here goes stale the moment the
thing it asks for is measured somewhere else."* A plan is read to find out what is left to do. §4 was
read that way for eight days while three of its items were being completed elsewhere, and
nothing in the completing route pointed back here. **A pending-work list with no state column is
that failure by construction, not by neglect.**

---

## 5. The count difference is independent of the estimator choice — was "Independent corroboration", corrected 2026-09-04

> **THE HEADING OVERSTATES, AND IT IS KEPT. Read this note before the section.** Added
> 2026-09-03, in the same act as §4 item 4's correction. **What follows is not independent
> corroboration.** It is comparison 1's own **−18**, re-expressed as two totals.
>
> **SUPERSEDED 2026-09-04 — THE HEADING IS NOW RENAMED, AND THE RESIDUAL THIS NOTE RECORDED IS
> CLOSED. Read this paragraph before the two below it, which are kept as written.** The argument
> below is **correct and is not withdrawn**: renaming the heading outright would leave two
> committed `STATUS.md` records quoting a string absent from HEAD. **What it missed is that those
> are not the only two options.** The heading now leads with the corrected claim **and retains the
> old string inside the same heading line**, so a `grep` for `Independent corroboration` still
> lands on **a heading**, which is what both `STATUS.md` records say they are quoting, while a
> reader who reads only headings gets the corrected claim first.
>
> **Re-measured at this commit rather than inherited from the note below.** Before this edit,
> `git grep -n "Independent corroboration"` returned hits at exactly **three sites**: this
> heading, and the two `STATUS.md` records at its `fc6e032` and `d769010` entries. **After this
> edit all three still resolve** — the heading hit is still on the `## 5.` line, which is what
> both records say they are quoting. **No count is published here**, because this note's own
> prose mentions the string and a count would be stale the moment it was written; the *sites* are
> named instead, and they are what the claim rests on.
>
> `git grep -nE "estimator_target\.md#"` returns **nothing**, and so does the same search for a
> slugified anchor built from the old title. **Both patterns are written escaped in this note —
> the second as `#5\-independent` / `#independent\-corroboration` — so that the note does not
> become a hit for the search it reports.** No markdown anchor is broken.
>
> **Three sites cite this section by number** — `STATUS.md` twice and `docs/reviewer_context.md`
> once — and **§5 is still §5**, so none of them moves.
>
> **One departure from the form proposed, with its reason.** A two-line heading was proposed, the
> old title on an indented second line. **In markdown that second line is a paragraph, not part of
> the heading** — which would move the quoted string *out* of the heading and falsify both
> `STATUS.md` records' own words, *"§5's heading"*. One line keeps the string where those records
> say it is.
>
> **The residual below is therefore CLOSED by this edit**, and the paragraph stating it is kept
> rather than deleted, because it is what a later reader needs in order to see that the fix was
> aimed at a recorded problem.

> **Why the heading was not renamed on 2026-09-03 — MEASURED over tracked files at the parent commit,
> `d769010`, before this note was added.**
> `git grep -n -i "independent corroboration" d769010` returns **four hits in three files**:
> this heading; **two `STATUS.md` entries that quote the heading string verbatim** — the
> `fc6e032` and `d769010` records, both quoting it in order to report that it overstates; and
> one unrelated sentence in `docs/validator_stage5_audit.md`.
> `git grep -n -i "corroborat"` adds no further site that
> refers to this section, and `git grep -n -iE "estimator_target\.md#" d769010` returns
> nothing, so nothing links here by markdown anchor. **Three tracked sites cite this section by
> number** — `STATUS.md` twice and `docs/reviewer_context.md` once — and a rename would not
> disturb those, because the number does not move.
> **So the heading string is cited, and the citing case is the one that keeps it**: it is cited
> as *evidence* rather than as a *handle*, and renaming it would leave two committed `STATUS.md`
> records quoting a string absent from HEAD — the exact shape that has already produced one
> erratum in this repository against a quotation that was correct. The correction therefore goes
> in the body, and the heading stands.
>
> **The residual, stated and not softened.** A heading that overstates is now carrying its
> correction underneath it. **A reader who reads only headings — a table of contents, a `grep`
> for `^## `, a link that lands on the section title — still gets the wrong claim.** This note
> records that; it does not fix it.
>
> **CLOSED 2026-09-04 by the heading edit described at the top of this note.** A reader who reads
> only headings now gets *"The count difference is independent of the estimator choice"* — the
> claim §5's body actually supports — with the superseded title marked as superseded beside it.
> **The residual is closed by measurement, not by argument:** the three grep results above are
> what establish that closing it cost neither of the two quotations nor any of the three
> by-number citations.

**The complete-stratum comparison does not depend on the estimator choice at all.** C4 scores
97 of 190 records (51.1%) and C5b scores 79 of 190 (41.6%) **on the identical 38 questions**
(`docs/build_map.md:2409`). That is a difference in raw counts on a fixed set — it is the same
arithmetic under either inferential target, because no resampling assumption enters it.

~~This is recorded so that **the estimator decision is not the sole support for the restated
claim.**~~ **CORRECTED 2026-09-03: the estimator decision IS the sole support for the
inferential form of the claim, and this section is a restatement of that support rather than a
second one.** **MEASURED at this commit**, from the committed run records through the committed
producer `main()` / `fixed_question_interval()` in `eval/stage6/summary.py`:
`python3 eval/stage6/summary.py C4 C5b` prints `C4 97/190 = 51.1%` on `complete n=38` and
`+18 records`; `python3 eval/stage6/summary.py C5b C4` prints `C5b 79/190 = 41.6%` on the same
`complete n=38` and `-18 records`, over the same population under the same rule. **Σᵢ(C5bᵢ − C4ᵢ) =
79 − 97 = −18 is comparison 1's Σd** — the two quantities were computed side by side at this
commit and differ by **0**. The counts and the delta are **one measurement in two forms, not
two measurements**, and **a fault in the run records or in the grader moves both together.**

~~If a later session overturns §1 and reverts to clustered-by-default, the stratum figures are
unaffected and still stand. A conclusion that rests on one contested statistical choice is one
argument away from collapsing; this one does not.~~ **CORRECTED 2026-09-03: the first sentence
is true and the second does not follow from it.** What survives an overturn of §1 is the
observed **magnitude**, not the **verdict**. Under clustered, comparison 1's interval is
**[−44, +8]** and spans zero, so a session that reverted to clustered-by-default would hold −18
records on a fixed set and **no interval that excludes zero**. That is the whole reason this
section is worth keeping, and it is a real one: **C5b − C4 is the one comparison whose verdict
the estimator choice decides** (§3), and a raw count difference on a fixed set is the part of
the claim that does not move when the estimator does. What is independent here is independence
**of the estimator choice** — never independence of the data, the run records or the grader.

**What is NOT reduced by this correction.** The finding is unchanged. Under the declared default
— fixed-question, committed `786ab86` before the number moved — C5b − C4 is **[−27.4, −8.6]**,
excludes zero, and **the loss is established**. This correction touches no interval, no
population and no direction. **What is reduced is the count of independent supports, from two to
one.** The certainty of the finding is exactly what it was; what was wrong was a claim about the
**structure of the evidence**, not a claim about the **result**.

**Confidence.** The decision in §1 and the reasoning in §2 are **reasoned** — they follow from
properties of the instrument that are already recorded, not from anything measured here.
~~Every figure in §3 and §5 is **quoted** from the file and line cited beside it; nothing in
this document was computed by the session that wrote it.~~ **CORRECTED 2026-09-03. That was
true when it was written on 2026-08-26 and has been falsified since; the falsification was
recorded inside §3 by the commit that caused it, and is fixed here. Struck, not deleted.**
**This document is no longer purely quoted.** Per figure:

| figure | state | provenance |
|---|---|---|
| §1's decision, §2's reasoning | **REASONED** | properties of the instrument, recorded elsewhere |
| §3 rows 1, 2, 3 — the **FIXED-QUESTION** cells | **COMPUTED**, output of committed code | through `fixed_question_interval()` in `eval/stage6/summary.py`, committed `771a9a1`. Row 1 was first reproduced by that producer at `771a9a1` itself — REPORTED from §4's state-table row 5 and `STATUS.md`'s `771a9a1` bullet, and re-run and MEASURED again at this commit as `[-27.4, -8.6]`; **rows 2 and 3 at `d769010`**, which also re-ran row 1 as a control. All three invocations and their full-precision outputs are in §3's *"PRODUCED 2026-09-03"* note, and each equals its cell at the one decimal place the cell carries — a change of provenance, not of number |
| §3 row 4 — the **FIXED-QUESTION** cell | **QUOTED**, and MEASURED **not producible** | `docs/audits/audit-statistics-and-grader-2026-08-25.md` §2; the two independent reasons are in §3's PRODUCED note, and this is the live residual under §4 item 5's own verb |
| §3 — the four **CLUSTERED** cells | **QUOTED** | from the sources in that table's own last column. Comparison 1's, **[−44, +8]**, was additionally printed by the producer at this commit as a by-product of the runs above; 2, 3 and 4 were not re-run for their clustered figures |
| §3 — the **10–12 questions / 20–24 pp** detection floor | **QUOTED** | `docs/audits/audit-statistics-and-grader-2026-08-25.md` §1; computed at n=49 and therefore indicative, not exact, for rows 1–3, as that note says |
| §5 — **97/190**, **79/190**, and the **−18** | **MEASURED at this commit** | re-derived through the committed producer, agreeing with the figures previously quoted here |

**So the accurate general statement is**: three of this document's intervals and both of its
stratum counts are output of committed code, run by later sessions than the one that wrote it;
everything else is still quoted from the source cited beside it.
