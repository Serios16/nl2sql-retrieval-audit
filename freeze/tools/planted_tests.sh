#!/usr/bin/env bash
# freeze/tools/planted_tests.sh — planted violations for acceptance.py and ast_compare.py.
#
#     bash freeze/tools/planted_tests.sh CAPTURE
#
# CAPTURE is the scratch folder of a full acceptance run made at the current HEAD. Run from the
# repository root with a clean tree. Each test doctors a copy of the capture (or a copy of the
# fixture, or a scratch clone of the repository) and replays it; nothing is re-run, except the
# direct tests F3, S1x and ARG1-4, which start the harness itself and expect it to refuse.
# S1x runs `git clean -fdX`, so the built database is removed. Everything else happens in a
# temporary folder that is deleted at the end.
#
# One line per test:  id | want | exit | mismatches | verdict | description | first mismatch
# "pass" means the replay found no mismatch (exit 3); "FAIL" means it found at least one
# (exit 1); "refuse" or "exit N" means the command had to end with that status. The verdict is
# `as-wanted` or `UNEXPECTED`. The script exits 0 only if no line says UNEXPECTED. Read the last
# column too: it shows what each failure was caught by.
if [ $# != 1 ] || [ ! -f "$1/record.json" ]; then echo "usage: bash freeze/tools/planted_tests.sh CAPTURE" >&2; exit 2; fi
if [ -n "$(git status --porcelain)" ]; then echo "planted_tests: the tree is not clean" >&2; exit 2; fi
BASE=$(cd "$1" && pwd); REPO=$(pwd); S=$(mktemp -d) || exit 2; H=freeze/tools/acceptance.py; E=$S/pl.expected.json; CL=$S/clone
LOG=$S/lines.txt; : > $LOG
export PYTHONDONTWRITEBYTECODE=1
cat > $S/forge.py <<'PY'
"""Make a doctored capture's record consistent again: recompute the output hashes and set the
head to the HEAD of the repository in the current folder."""
import hashlib, json, os, subprocess, sys
d = sys.argv[1]; r = json.load(open(f"{d}/record.json"))
r["head"] = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
r["outputs"] = {n: hashlib.sha256(open(f"{d}/{n}", "rb").read()).hexdigest()
                for n in sorted(os.listdir(d)) if n.endswith((".stdout", ".stderr", ".side"))}
r.setdefault("frozen_after", [])
json.dump(r, open(f"{d}/record.json", "w"), indent=1)
PY
say() { echo "$1" | tee -a $LOG; }
fresh() { rm -rf $S/pl; mkdir $S/pl; cp $BASE/*.stdout $BASE/*.stderr $BASE/*.side $BASE/record.json $S/pl/; cp freeze/expected.json $E; }
forge() { python3 $S/forge.py $S/pl; }
py() { python3 - "$@"; }
# t <id> <want: pass|FAIL> <description> [replay args]
t() { local id=$1 want=$2 desc=$3; shift 3
      python3 $H --replay $S/pl "$@" > $S/pl.out 2>&1; local rc=$?
      local n=$(sed -n 's/^MISMATCHES: //p' $S/pl.out)
      local first=$(sed -n '/^MISMATCHES/,$p' $S/pl.out | sed -n 's/^  - //p' | head -1 | cut -c1-150)
      local verdict=UNEXPECTED
      { [ $want = pass ] && [ $rc = 3 ]; } && verdict=as-wanted
      { [ $want = FAIL ] && [ $rc = 1 ] && [ "${n:-0}" -ge 1 ]; } && verdict=as-wanted
      say "$id | $want | $rc | ${n:-?} | $verdict | $desc | $first"; }
# x <id> <wanted exit> <description> <command...>: a command that must end with that status
x() { local id=$1 want=$2 desc=$3; shift 3; "$@" > $S/pl.out 2>&1; local rc=$?
      local verdict=UNEXPECTED; [ $rc = $want ] && verdict=as-wanted
      say "$id | exit $want | $rc | - | $verdict | $desc | $( (grep -m1 -A1 DIFFERENT $S/pl.out || grep -m1 -A1 -E 'REVIEW|refusing|cannot start|does not hold|error:' $S/pl.out) | tr '\n' ' ' | cut -c1-170)"; }

echo "## the original six"
fresh; t P0 pass "control: the capture as it is"
fresh; sed -i 's|C4 mean 19.40/38 =  51.1%|C4 mean 19.40/38 =  51.2%|' $S/pl/s2_s5summary_C4.stdout; forge
t P1 FAIL "changed number 51.1% -> 51.2% in s2_s5summary_C4 stdout"
fresh; sed -i '/COMMON SET n=34/d' $S/pl/s2_s6summary_C5b_vs_C5a.stdout; forge
t P2 FAIL "COMMON SET line removed from s2_s6summary_C5b_vs_C5a stdout"
fresh; py $E <<'PY'
import json,sys
p=sys.argv[1]; d=json.load(open(p)); del d['producers']['prices']['cost_usd']['C6_raw']; json.dump(d,open(p,'w'),indent=1,ensure_ascii=False)
PY
t P3 FAIL "extra key: prices.cost_usd.C6_raw deleted from the fixture copy" --expected $E
fresh; py $S/pl/record.json <<'PY'
import json,sys
p=sys.argv[1]; d=json.load(open(p)); d['rows']['s2_01_verify']['exit']=1; json.dump(d,open(p,'w'))
PY
t P4 FAIL "s2_01_verify recorded as exit 1"
fresh; py $S/pl/record.json <<'PY'
import json,sys
p=sys.argv[1]; d=json.load(open(p)); d['rewrites']['s4_02_c3_dryrun']['after']=None; json.dump(d,open(p,'w'))
PY
t P5 FAIL "s4_02_c3_dryrun leaves no file after the delete"
fresh; py $E <<'PY'
import json,sys
p=sys.argv[1]; d=json.load(open(p)); d['new_block']={'value':7}; d['producers']['brand_new']={'n':1}; json.dump(d,open(p,'w'),indent=1,ensure_ascii=False)
PY
t P6 FAIL "two keys added to the fixture copy that nothing compares or declares" --expected $E

echo "## the SET_ORDER set"
fresh; py $S/pl <<'PY'
import re,sys
d=sys.argv[1]
for f in ('s2_20_c4_measure','s4_02_c3_dryrun'):
    p=f'{d}/{f}.stdout'; L=open(p).read().split('\n')
    i=[k for k,l in enumerate(L) if re.search(r'^\s+B07 -> ',l)]; assert len(i)==2 and i[1]==i[0]+1,i
    L[i[0]],L[i[1]]=L[i[1]],L[i[0]]; open(p,'w').write('\n'.join(L))
p=f'{d}/s2_41_test_stage5.stdout'; L=open(p).read().split('\n'); n=0
for k,l in enumerate(L):
    if 'T02 == exactly' in l or 'T01 has 2 tables' in l:
        L[k]=re.sub(r'\{([^{}]*)\}', lambda m:'{'+', '.join(reversed([x.strip() for x in m[1].split(',')]))+'}', l); n+=1
assert n==2; open(p,'w').write('\n'.join(L))
PY
forge; t S0 pass "member order reversed in all three SET_ORDER ids of the capture"
fresh; sed -i 's/B07 -> producer /B07 -> producex /' $S/pl/s2_20_c4_measure.stdout; forge
t S1 FAIL "changed member in s2_20_c4_measure (producer -> producex)"
fresh; sed -i 's/B07 -> portfolio /B07 -> portfolix /' $S/pl/s4_02_c3_dryrun.stdout; forge
t S2 FAIL "changed member in s4_02_c3_dryrun (portfolio -> portfolix)"
fresh; sed -i "/T02 == exactly/s/'visit_activity'/'visit_activitx'/" $S/pl/s2_41_test_stage5.stdout; forge
t S3 FAIL "changed member on the T02 line of s2_41_test_stage5"
fresh; sed -i "/T01 has 2 tables/s/'territory_assignment_current'/'territory_assignment_history'/" $S/pl/s2_41_test_stage5.stdout; forge
t S4 FAIL "changed member on the T01 line of s2_41_test_stage5"
fresh; py $S/pl/s2_20_c4_measure.stdout <<'PY'
import sys
p=sys.argv[1]; L=open(p).read().split('\n')
i=next(k for k,l in enumerate(L) if 'T09 -> portfolio' in l); L[i],L[i+1]=L[i+1],L[i]; open(p,'w').write('\n'.join(L))
PY
forge; t S5 FAIL "two OTHER adjacent rows of s2_20_c4_measure swapped (not covered by the rule)"

echo "## the twenty of 2026-11-12"
fresh; t R0 pass "control: the capture as it is ($(python3 $H --replay $S/pl | grep -c REPLAY) lines of the summary say REPLAY)"
fresh; printf ' ' >> $S/pl/s2_21_prices.stdout; t R1 FAIL "a captured output changed after the run, record not updated"
fresh; forge; py $S/pl/record.json <<'PY'
import json,sys
p=sys.argv[1]; d=json.load(open(p)); d['head']='0'*40; json.dump(d,open(p,'w'))
PY
t R2 FAIL "the record names another HEAD"
fresh; py $S/pl/record.json <<'PY'
import json,sys
p=sys.argv[1]; d=json.load(open(p)); d['frozen_after']=['docs/schema.md: sha256 differs from freeze/tools/frozen.sha256']; json.dump(d,open(p,'w'))
PY
t F1 FAIL "a frozen file changed during the run (recorded at its end)"
fresh; py $S/pl/record.json <<'PY'
import json,sys
p=sys.argv[1]; d=json.load(open(p)); r=d['rewrites']['pf_02_token_ratio']; r['before']=r['after']='b'*64; json.dump(d,open(p,'w'))
PY
t F2 FAIL "a row rewrote its file with bytes other than the pinned ones"
python3 - <<'PY'
p='eval/runs/stage4/C1_raw.jsonl'; b=open(p,'rb').read(); open(p,'wb').write(bytes([b[0]^1])+b[1:])
PY
python3 $H --scratch $S/never > $S/pl.out 2>&1; rc=$?; python3 $H --replay $BASE > $S/pl2.out 2>&1; rc2=$?
git checkout -- eval/runs/stage4/C1_raw.jsonl
v=UNEXPECTED; [ $rc = 2 ] && [ $rc2 = 2 ] && [ ! -e $S/never ] && v=as-wanted
say "F3 | refuse | $rc and $rc2 (replay) | - | $v | direct: one byte of a pinned run log changed in the working tree; restored, porcelain [$(git status --porcelain)] | $(head -1 $S/pl.out | cut -c1-110)"
i=0; for a in "--replya $BASE" "--expected $E" "--scratch $S/x --replay $BASE" "--rep $BASE"; do i=$((i+1)); python3 $H $a > $S/pl.out 2>&1; rc=$?
  v=UNEXPECTED; [ $rc = 2 ] && v=as-wanted; say "ARG$i | refuse | $rc | - | $v | direct: arguments [$(echo $a | sed "s|$S|SCRATCH|g;s|$BASE|CAPTURE|g")] | $(tail -1 $S/pl.out | sed "s|$S|SCRATCH|g;s|$BASE|CAPTURE|g" | cut -c1-110)"; done
fresh; sed -i 's/27 also within/28 also within/' $S/pl/s2_04_trap_firing.stdout $S/pl/s2_05_trap_firing_verbose.stdout; forge; py $E <<'PY'
import json,sys
p=sys.argv[1]; d=json.load(open(p)); d['ci_checks']['trap_firing']['within_band']=28
for k in ('s2_04_trap_firing','s2_05_trap_firing_verbose'):
    c=d['commands'][k]; c['stdout_numeric_lines']=[l.replace('27 also within','28 also within') for l in c['stdout_numeric_lines']]
json.dump(d,open(p,'w'),ensure_ascii=False)
PY
t L1 FAIL "trap script prints 28 within band and the fixture copy agrees; the rows say 27" --expected $E
fresh; sed -i 's/(11 carry none)/(12 carry none)/' $S/pl/s2_04_trap_firing.stdout $S/pl/s2_05_trap_firing_verbose.stdout; forge; py $E <<'PY'
import json,sys
p=sys.argv[1]; d=json.load(open(p)); d['ci_checks']['trap_firing']['no_band']=12
for k in ('s2_04_trap_firing','s2_05_trap_firing_verbose'):
    c=d['commands'][k]; c['stdout_numeric_lines']=[l.replace('(11 carry none)','(12 carry none)') for l in c['stdout_numeric_lines']]
json.dump(d,open(p,'w'),ensure_ascii=False)
PY
t L2 FAIL "the same for no_band: printed 12, fixture copy 12, rows 11" --expected $E
fresh; sed -i 's/103 joins/104 joins/' $S/pl/s2_02_schema_matches_docs.stdout; forge; py $E <<'PY'
import json,sys
p=sys.argv[1]; d=json.load(open(p)); d['ci_checks']['schema_matches_docs']['joins']=104
c=d['commands']['s2_02_schema_matches_docs']; c['stdout_numeric_lines']=[l.replace('103 joins','104 joins') for l in c['stdout_numeric_lines']]
json.dump(d,open(p,'w'),ensure_ascii=False)
PY
t L3 FAIL "schema test prints 104 joins and the fixture copy agrees; docs/schema.md has 103" --expected $E
fresh; py $S/pl/s2_03_test_harness.stdout $E <<'PY'
import json,sys
p,e=sys.argv[1:]; L=open(p).read().split('\n')
a=next(i for i,l in enumerate(L) if l.startswith('[17] ')); b=next(i for i,l in enumerate(L) if i>a and l.startswith('====='))
gone=[l.rstrip() for l in L[a:b]]; open(p,'w').write('\n'.join(L[:a]+L[b:]))
d=json.load(open(e)); del d['ci_checks']['test_harness']['checks']['17']
c=d['commands']['s2_03_test_harness']; c['stdout_numeric_lines']=[l for l in c['stdout_numeric_lines'] if l not in gone]
json.dump(d,open(e,'w'),ensure_ascii=False)
PY
forge; t L4 FAIL "check block [17] absent from the output and from the fixture copy alike" --expected $E
fresh; n=$(python3 $H --replay $S/pl | grep -c '^ *1  s2_03_test_harness  38/38 wrong queries caught by result')
v=UNEXPECTED; [ "$n" = 1 ] && v=as-wanted; say "L5 | counted unproven | - | - | $v | the '38/38 wrong queries caught' line is listed under UNPROVEN_LINES with count 1 |"
fresh; sed -i -E 's/^(C0 v3 +held_out +)70 /\171 /' $S/pl/pf_01_grade_heldout.stdout; forge
t H1 FAIL "grade_heldout prints 71 passes for C0 v3 on the held-out list"
fresh; py $E <<'PY'
import json,sys
p=sys.argv[1]; d=json.load(open(p)); d['commands']['s2_01_verify']['command']='python3 db/verify.py --quick'; d['report_py']['C1_raw']['command']+=' --allow-mismatch'; json.dump(d,open(p,'w'),ensure_ascii=False)
PY
t C1 FAIL "two command strings in the fixture copy differ from the table" --expected $E
fresh; py $E <<'PY'
import json,sys
p=sys.argv[1]; d=json.load(open(p)); d['dropped_lines_total']=2; json.dump(d,open(p,'w'),ensure_ascii=False)
PY
t C2 pass "dropped_lines_total is 2 in the fixture copy (the key is UNPROVEN, so this is not detected)" --expected $E
fresh; printf ' ' >> $S/pl/s5_06_reportjson_C0_raw_v3_after_restore.stdout; forge
t C3 FAIL "report.py --json after the rebuilds differs by one byte (the s5_07 keys)"
fresh; py $S/pl/s2_32_regrade_equivalence.side <<'PY'
import json,sys
p=sys.argv[1]; d=json.load(open(p)); d['moved']=[m for m in d['moved'] if m[0]!='C5b_raw'][:]; json.dump(d,open(p,'w'))
PY
forge; t C4 FAIL "the regrade output file lacks the C5b_raw rows"
fresh; forge; py $S/pl/record.json <<'PY'
import json,sys
p=sys.argv[1]; d=json.load(open(p)); d['rows']['s6_02_check_portable_expected']['exit']=1; json.dump(d,open(p,'w'))
PY
t W1 FAIL "check_portable's scan of expected.json exits 1"
fresh; sed -i 's/^SELF-TEST PASS$/SELF-TEST FAIL (1)/' $S/pl/s6_11_check_portable_selftest.stdout; forge
t W2 FAIL "check_portable's self-test ends with FAIL"
fresh; sed -i 's/after planted 1-byte change: \[.*\]/after planted 1-byte change: []/' $S/pl/s4_00_negctl_numstat_detects_change.stdout; forge
t W3 FAIL "the adapted s4_00 row prints an empty numstat after the planted change"
git clean -fdXq; mkdir -p db && : > db/build_meta.json; python3 $H --scratch $S/never > $S/pl.out 2>&1; rc=$?; rm -f db/build_meta.json
v=UNEXPECTED; [ $rc = 2 ] && [ ! -e $S/never ] && v=as-wanted
say "S1x | refuse | $rc | - | $v | direct: an ignored file exists at the start; removed, status --ignored [$(git status --porcelain --ignored)] | $(head -1 $S/pl.out | cut -c1-110)"
fresh; py $E <<'PY'
import json,sys
p=sys.argv[1]; d=json.load(open(p)); d['ci_checks']['schema_matches_docs']['tables']=40.0; d['precondition']['s1_01_precondition']['sidecar_present']=1; json.dump(d,open(p,'w'),ensure_ascii=False)
PY
t S2x FAIL "the fixture copy has 40.0 for 40 and 1 for true" --expected $E

echo "## literal and derived keys (2026-11-13)"
fresh; py $E <<'PY'
import json,sys
p=sys.argv[1]; d=json.load(open(p)); d['not_measured']['C0R_minus_C0']['quoted']['delta_records']='+9'; json.dump(d,open(p,'w'),ensure_ascii=False)
PY
t N1 FAIL "delta_records is +9 in the fixture copy; the report blocks give +8" --expected $E
fresh; sed -i 's/(null 0.176)/(null 0.177)/' $S/pl/s2_s6summary_C5b_vs_C4.stdout; forge
t N3 FAIL "an unproven literal with a digit on its line changes in the capture (null 0.176 -> 0.177): caught by its line"
fresh; sed -i 's/^\[3\] broken SQL:/[3] broken SQL!:/' $S/pl/s2_03_test_harness.stdout; forge
t N4 FAIL "a check title changes in the capture: caught by its line"
fresh; sed -i 's/all seventeen checks behaved as expected/all seventeen checks behaved as expectex/' $S/pl/s2_03_test_harness.stdout; forge
t N5 pass "the test_harness closing line changes in the capture (no digit on the line; the key is UNPROVEN, so this is not detected)"
fresh; sed -i 's/>= 8  /== 8  /' $S/pl/s2_01_verify.stdout; forge
t N6 FAIL "a verify assertion's printed op changes in the capture (>= 8 -> == 8): caught by its line"
fresh; py $E <<'PY'
import json,sys
p=sys.argv[1]; d=json.load(open(p)); d['not_measured']['held_out_27']['definition_list_as_authored'][0]='B02'; json.dump(d,open(p,'w'),ensure_ascii=False)
PY
t N7 pass "definition_list_as_authored differs in the fixture copy (the key is UNPROVEN, so this is not detected)" --expected $E

echo "## the rename map, on a scratch clone with one fake rename"
OLDP=eval/stage6/belief_evidence.json; NEWP=eval/stage6/belief_proof.json
gitc() { git -C $CL -c user.name=planted -c user.email=planted@example.invalid "$@"; }
clone() { rm -rf $CL; git clone -q "$REPO" $CL; }
row() { printf '%s\t%s\t%s\n' "$1" "$2" "$3" >> $CL/freeze/tools/renames.tsv; }
# the fake rename: the file moves, the map gets its row, the table names the new path
fake() { clone; gitc mv $OLDP $NEWP; row $OLDP $NEWP file
         python3 - $CL/freeze/tools/commands.tsv $OLDP $NEWP <<'PY'
import sys
p, old, new = sys.argv[1:]; out = []
for line in open(p, encoding="utf-8"):
    c = line.rstrip("\n").split("\t", 4)
    if len(c) == 5 and c[0] != "id":
        c[2] = c[2].replace(old, new); c[4] = c[4].replace(old, new)   # rewrites and command only
    out.append("\t".join(c) + "\n")
open(p, "w", encoding="utf-8").write("".join(out))
PY
         gitc commit -qam "fake rename"; }
# what a run after that rename would have printed
printed() { sed -i "s|$OLDP|$NEWP|g" "$@"; }
tc() { H=$CL/freeze/tools/acceptance.py; (cd $CL && python3 $S/forge.py $S/pl); t "$@"; H=freeze/tools/acceptance.py; }
fake; fresh; printed $S/pl/s4_05_belief_audit.stdout $S/pl/s4_05_belief_audit_mtime.stdout
tc X0 pass "one file renamed; the capture prints the new path on two lines and the table names it in two commands"
say "     X0 summary: $(grep -m1 '^renames:' $S/pl.out | cut -c1-200)"
fresh; printed $S/pl/s4_05_belief_audit.stdout $S/pl/s4_05_belief_audit_mtime.stdout
sed -i -E "s| ([0-9]+)9 $NEWP| \18 $NEWP|" $S/pl/s4_05_belief_audit_mtime.stdout
tc X1 FAIL "a digit changed on a translated line (the file size printed before the new path)"
fresh; printed $S/pl/s4_05_belief_audit.stdout
tc X2 FAIL "a stale old path: one output still names the path the file had before the rename"
fake; row $OLDP eval/stage6/belief_proof2.json file; gitc commit -qam "two new names"
x X3 2 "the map gives one old path two new names" python3 $CL/freeze/tools/acceptance.py --replay $S/pl
clone; gitc mv docs/build_map.md docs/build_plan.md; printf ' ' >> $CL/docs/build_plan.md; row docs/build_map.md docs/build_plan.md file; gitc commit -qam "move and edit"
x X4 2 "a moved non-.py file also changed by one byte" python3 $CL/freeze/tools/acceptance.py --replay $S/pl
clone; gitc mv docs/build_map.md docs/assumptions.md; row docs/build_map.md docs/assumptions.md file; gitc commit -qam "used name"
x X5 2 "the new path is a name expected.json already uses for another file" python3 $CL/freeze/tools/acceptance.py --replay $S/pl
clone; gitc mv docs/build_map.md docs/build_plan.md; gitc commit -qam "no row"
x X6 2 "a file moved without a row in the map" python3 $CL/freeze/tools/acceptance.py --replay $S/pl
rm -rf $CL

echo "## the syntax-tree comparison"
A=$S/ast; mkdir -p $A/eval/stage9 $A/core $A/lab; C=$REPO/freeze/tools/ast_compare.py
cat > $A/eval/stage9/old.py <<'PY'
"""eval/stage9/old.py — reads eval/gold_spec.py and docs/schema.md."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
import gold_spec  # noqa: E402

SCHEMA = os.path.join(ROOT, "docs", "schema.md")
LIMIT = 5


def count(rows):
    total = 0
    for r in rows:
        if r["n"] >= LIMIT:
            total += r["n"]
    print("see docs/schema.md")
    return total + len(gold_spec.SPEC)
PY
printf 'old\tnew\tkind\neval/gold_spec.py\tcore/questions.py\tfile\ndocs/schema.md\twarehouse/schema.md\tfile\neval/stage9/old.py\tlab/new.py\tfile\n' > $A/paths.tsv
printf '*\tgold_spec\tquestions\n' > $A/names.tsv
# the pure rename: one folder up, the module and two paths renamed, nothing else
sed -e 's|eval/stage9/old.py|lab/new.py|; s|eval/gold_spec.py|core/questions.py|; s|docs/schema.md|warehouse/schema.md|g' \
    -e 's|^ROOT = os.path.dirname(os.path.dirname(HERE))|ROOT = os.path.dirname(HERE)|' \
    -e 's|sys.path.insert(0, os.path.dirname(HERE))|sys.path.insert(0, os.path.join(ROOT, "core"))|' \
    -e 's|"docs", "schema.md"|"warehouse", "schema.md"|; s|gold_spec|questions|g' $A/eval/stage9/old.py > $A/lab/new.py
ac() { (cd $A && python3 $C eval/stage9/old.py "$1" --new-rel lab/new.py --names names.tsv --paths paths.tsv); }
x T0 3 "a pure rename: equal; the moved file path is verified, the folder put on sys.path is printed for review" ac lab/new.py
say "     T0 output: $(sed -n 2p $S/pl.out | cut -c1-170)"
sed 's/^LIMIT = 5$/LIMIT = 6/' $A/lab/new.py > $A/lab/t1.py;   x T1 1 "a changed constant (LIMIT = 5 -> 6)" ac lab/t1.py
sed 's/>= LIMIT/> LIMIT/' $A/lab/new.py > $A/lab/t2.py;        x T2 1 "a changed operator (>= -> >)" ac lab/t2.py
python3 - $A/lab/new.py $A/lab/t3.py <<'PY'
import sys
L = open(sys.argv[1]).read().split("\n"); i = next(k for k, l in enumerate(L) if l.startswith("    total = 0"))
j = next(k for k, l in enumerate(L) if l.startswith("    print(")); L[i], L[j] = L[j], L[i]; open(sys.argv[2], "w").write("\n".join(L))
PY
x T3 1 "two statements reordered" ac lab/t3.py
sed 's|"warehouse", "schema.md"|"warehouse", "known_traps.md"|' $A/lab/new.py > $A/lab/t4.py
x T4 3 "a path expression points at a file the map does not give: not verified, printed for review" ac lab/t4.py
sed 's/total = 0/questions = 0/; s/total += /questions += /; s/return total + /return questions + /' $A/lab/new.py > $A/lab/t5.py
x T5 1 "a local variable takes the name the module was renamed to (two names merged)" ac lab/t5.py
sed 's|^LIMIT = 5$|LIMIT = 5\n|' $A/lab/new.py > $A/lab/t6.py;  x T6 1 "a line added" ac lab/t6.py
sed 's|see warehouse/schema.md|see warehouse/schema.sql|' $A/lab/new.py > $A/lab/t7.py; x T7 1 "a printed string changed beyond the path map" ac lab/t7.py
cp $A/eval/stage9/old.py $A/lab/same.py
x T8 0 "a file against itself, with the empty tracked map" python3 $C $A/eval/stage9/old.py $A/lab/same.py --old-rel a.py --new-rel a.py

bad=$(grep -c UNEXPECTED $LOG); total=$(grep -c ' | ' $LOG)
rm -rf $S
echo "end: $total test lines, $bad UNEXPECTED; porcelain [$(git status --porcelain)]"
[ "$bad" = 0 ]
