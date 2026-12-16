#!/usr/bin/env bash
# freeze/tools/planted_tests.sh — planted violations for acceptance.py and ast_compare.py.
#
#     bash freeze/tools/planted_tests.sh CAPTURE
#
# CAPTURE is the scratch folder of a full acceptance run made at the current HEAD. Run from the
# repository root with a clean tree. Each test doctors a copy of the capture (or a copy of the
# fixture, or a scratch clone of the repository) and replays it; nothing is re-run. The direct
# tests F3, S1x and ARG1-4 start the harness itself and expect it to refuse; F3 and S1x do so
# inside a scratch clone. Nothing in the working repository is created, changed or cleaned:
# everything happens in a temporary folder that is deleted at the end.
#
# One line per test:  id | want | exit | mismatches | verdict | description | first mismatch
# "pass" means the replay found no mismatch (exit 3); "FAIL" means it found at least one
# (exit 1); "exit N" means the command had to end with that status AND print a line matching
# the message the test names. The verdict is `as-wanted` or `UNEXPECTED`. The script exits 0
# only if no line says UNEXPECTED. Read the last column too: it shows what each failure was
# caught by.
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
                for n in sorted(os.listdir(d)) if n.endswith((".stdout", ".stderr", ".side", ".written"))}
r.setdefault("frozen_after", [])
json.dump(r, open(f"{d}/record.json", "w"), indent=1)
PY
say() { echo "$1" | tee -a $LOG; }
fresh() { rm -rf $S/pl; mkdir $S/pl; cp $BASE/*.stdout $BASE/*.stderr $BASE/*.side $BASE/*.written $BASE/record.json $S/pl/; cp freeze/expected.json $E; }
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
# x <id> <wanted exit> <message regex> <description> <command...>: a command that must end
# with that status and print a line matching the regex
x() { local id=$1 want=$2 msg=$3 desc=$4; shift 4; "$@" > $S/pl.out 2>&1; local rc=$?
      local verdict=UNEXPECTED; [ $rc = $want ] && grep -qE -e "$msg" $S/pl.out && verdict=as-wanted
      say "$id | exit $want | $rc | - | $verdict | $desc | $(grep -m1 -A1 -E -e "$msg" $S/pl.out | tr '\n' ' ' | sed "s|$S|SCRATCH|g;s|$BASE|CAPTURE|g" | cut -c1-170)"; }
# where a path of the old vocabulary is now, by the tracked rename map
loc() { python3 -c 'import sys; sys.path.insert(0, "freeze/tools"); import acceptance as A; print(A.RenameMap.load().locate(sys.argv[1]))' "$1"; }
gitc() { git -C $CL -c user.name=planted -c user.email=planted@example.invalid "$@"; }
clone() { rm -rf $CL; git clone -q "$REPO" $CL; }
row() { printf '%s\t%s\t%s\n' "$1" "$2" "$3" >> $CL/freeze/tools/renames.tsv; }
# rerow <old> <new>: the map row of <old> names <new> as its new path
rerow() { python3 - $CL/freeze/tools/renames.tsv "$1" "$2" <<'PY'
import sys
m, old, new = sys.argv[1:]
rows = [l.rstrip("\n").split("\t") for l in open(m, encoding="utf-8")]
assert sum(r[0] == old for r in rows) == 1, old
open(m, "w", encoding="utf-8").write("".join("\t".join([r[0], new, r[2]] if r[0] == old else r) + "\n" for r in rows))
PY
}
# del <path> <reason>: one more row in the clone's deletions list
del() { printf '%s\t%s\n' "$1" "$2" >> $CL/freeze/tools/deletions.tsv; }
# the fixture of X4b, X4c, X5 and X6: a moved file that is not .py, not pinned, not named in the
# command table, and stays
FIXOLD=docs/data_design.md; FIX=$(loc $FIXOLD); FIXNEW=$(dirname $FIX)/data_plan.md
# the fixture of X4: a moved file that is not .py and is pinned (not as rewritten)
PFOLD=docs/filter_rules.md; PF=$(loc $PFOLD); PFNEW=$(dirname $PF)/filter_rules_moved.md
HC=$CL/freeze/tools/acceptance.py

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
for f in ('s2_20_c4_measure','s4_02_c3_dryrun','s4_03_c3_redesign'):
    p=f'{d}/{f}.stdout'; L=open(p).read().split('\n')
    i=[k for k,l in enumerate(L) if re.search(r'^\s+B07 -> ',l)]; assert len(i)==2 and i[1]==i[0]+1,i
    L[i[0]],L[i[1]]=L[i[1]],L[i[0]]; open(p,'w').write('\n'.join(L))
p=f'{d}/s2_41_test_stage5.stdout'; L=open(p).read().split('\n'); n=0
for k,l in enumerate(L):
    if 'T02 == exactly' in l or 'T01 has 2 tables' in l:
        L[k]=re.sub(r'\{([^{}]*)\}', lambda m:'{'+', '.join(reversed([x.strip() for x in m[1].split(',')]))+'}', l); n+=1
assert n==2; open(p,'w').write('\n'.join(L))
PY
forge; t S0 pass "member order reversed in all four SET_ORDER ids of the capture"
fresh; sed -i 's/B07 -> producer /B07 -> producex /' $S/pl/s2_20_c4_measure.stdout; forge
t S1 FAIL "changed member in s2_20_c4_measure (producer -> producex)"
fresh; sed -i 's/B07 -> portfolio /B07 -> portfolix /' $S/pl/s4_02_c3_dryrun.stdout; forge
t S2 FAIL "changed member in s4_02_c3_dryrun (portfolio -> portfolix)"
fresh; sed -i 's/B07 -> producer /B07 -> producex /' $S/pl/s4_03_c3_redesign.stdout; forge
t S2b FAIL "changed member in s4_03_c3_redesign (producer -> producex)"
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
clone; python3 - $CL/$(loc eval/runs/stage4/C1_raw.jsonl) <<'PY'
import sys
p=sys.argv[1]; b=open(p,'rb').read(); open(p,'wb').write(bytes([b[0]^1])+b[1:])
PY
x F3 2 "refusing to start, frozen files do not have their recorded hashes" "in a clone: one byte of a pinned run log changed; a full run refuses" python3 $HC --scratch $S/never
x F3r 2 "refusing to start, frozen files do not have their recorded hashes" "in the same clone: a replay refuses too" python3 $HC --replay $BASE
[ -e $S/never ] && say "F3n | no scratch | - | - | UNEXPECTED | the refused run created its scratch folder |"
x ARG1 2 "unrecognized arguments: --replya" "arguments: a misspelt option" python3 $H --replya $BASE
x ARG2 2 "--expected is allowed only together with --replay" "arguments: --expected without --replay" python3 $H --expected $E
x ARG3 2 "--scratch has no meaning together with --replay" "arguments: --scratch with --replay" python3 $H --scratch $S/x --replay $BASE
x ARG4 2 "unrecognized arguments: --rep" "arguments: an abbreviated option" python3 $H --rep $BASE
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
clone; mkdir -p $(dirname $CL/$(loc db/build_meta.json)); : > $CL/$(loc db/build_meta.json)
x S1x 2 "refusing to start, .git status --porcelain --ignored. is not empty" "in a clone: an ignored file exists at the start" python3 $HC --scratch $S/never
[ -e $S/never ] && say "S1n | no scratch | - | - | UNEXPECTED | the refused run created its scratch folder |"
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
OLDP=eval/stage6/belief_evidence.json; CUR=$(loc $OLDP); NEWP=$(dirname $CUR)/belief_proof.json
# the fake rename: the file moves once more, the map names the new path, and so does the table
fake() { clone; gitc mv $CUR $NEWP
         python3 - $CL/freeze/tools/renames.tsv $CL/freeze/tools/commands.tsv $OLDP $CUR $NEWP $CL/freeze/tools/declared_changes.tsv <<'PY'
import sys
m, t, old, cur, new, d = sys.argv[1:]
# a declared new line that names the file names its new path, as the command would print it
rows = [l.rstrip("\n").split("\t") for l in open(d, encoding="utf-8")]
for r in rows[1:]:
    r[2] = r[2].replace(cur, new)
open(d, "w", encoding="utf-8").write("".join("\t".join(r) + "\n" for r in rows))
rows = [l.rstrip("\n").split("\t") for l in open(m, encoding="utf-8")]
rows = [r for r in rows if r[0] != old] + [[old, new, "file"]]
open(m, "w", encoding="utf-8").write("".join("\t".join(r) + "\n" for r in rows))
out = []
for line in open(t, encoding="utf-8"):
    c = line.rstrip("\n").split("\t", 4)
    if len(c) == 5 and c[0] != "id":
        c[2] = c[2].replace(cur, new); c[4] = c[4].replace(cur, new)   # rewrites and command only
    out.append("\t".join(c) + "\n")
open(t, "w", encoding="utf-8").write("".join(out))
PY
         gitc commit -qam "fake rename"; }
# what a run after that rename would have printed
printed() { sed -i "s|$CUR|$NEWP|g" "$@"; }
tc() { H=$HC; (cd $CL && python3 $S/forge.py $S/pl); t "$@"; H=freeze/tools/acceptance.py; }
fake; fresh; printed $S/pl/s4_05_belief_audit.stdout $S/pl/s4_05_belief_audit_mtime.stdout
tc X0 pass "one file renamed; the capture prints the new path on two lines and the table names it in two commands"
say "     X0 summary: $(grep -m1 '^renames:' $S/pl.out | cut -c1-230)"
fresh; printed $S/pl/s4_05_belief_audit.stdout $S/pl/s4_05_belief_audit_mtime.stdout
sed -i -E "s| ([0-9]+)9 $NEWP| \18 $NEWP|" $S/pl/s4_05_belief_audit_mtime.stdout
tc X1 FAIL "a digit changed on a translated line (the file size printed before the new path)"
fresh; printed $S/pl/s4_05_belief_audit.stdout; sed -i "s|$CUR|$OLDP|g" $S/pl/s4_05_belief_audit_mtime.stdout
tc X2 FAIL "a stale old path: one output names the path the file had at the base"
fresh; printed $S/pl/s4_05_belief_audit.stdout $S/pl/s4_05_belief_audit_mtime.stdout
printf '\n{"see": "%s"}\n' $OLDP >> $S/pl/s4_05_belief_audit.written
tc X7 FAIL "a stale old path inside the file a row wrote (the copy the run kept)"
fake; row $OLDP eval/stage6/belief_proof2.json file; gitc commit -qam "two new names"
x X3 2 "old path listed twice" "the map gives one old path two new names" python3 $HC --replay $S/pl
clone; gitc mv $PF $PFNEW; printf ' ' >> $CL/$PFNEW; rerow $PFOLD $PFNEW; gitc commit -qam "move and edit"
x X4 2 "moved file changed content \(not a pure move\)" "a moved pinned non-.py file also changed by one byte" python3 $HC --replay $S/pl
clone; gitc mv $FIX $FIXNEW; printf ' ' >> $CL/$FIXNEW; rerow $FIXOLD $FIXNEW; gitc commit -qam "move and edit"; fresh
tc X4b pass "a moved non-.py file that is neither pinned nor named in the table, changed by one byte: allowed"
clone; gitc mv $FIX $FIXNEW; printf ' ' >> $CL/$FIXNEW; rerow $FIXOLD $FIXNEW
printf 'x4c_planted\t-\t-\tpost_freeze\tcat %s\n' $FIXNEW >> $CL/freeze/tools/commands.tsv; gitc commit -qam "move, edit, and name it in the table"
x X4c 2 "moved file changed content \(not a pure move\)" "the same file, also named in a command of the table" python3 $HC --replay $S/pl
PRED=$(loc eval/predictions/stage4_c0.md); clone; sed -i '0,/[0-9]/s/[0-9]/X/' $CL/$PRED; gitc commit -qam "a changed line in a predictions file"
x PR1 2 "moved file changed content \(not a pure move\): eval/predictions/stage4_c0.md" "one digit of the pre-registered predictions file changed (pinned from the export)" python3 $HC --replay $S/pl
clone; gitc mv $FIX docs/assumptions.md; rerow $FIXOLD docs/assumptions.md; gitc commit -qam "used name"
x X5 2 "new path docs/assumptions.md already occurs in" "the new path is a name the old vocabulary already uses for another file" python3 $HC --replay $S/pl
clone; gitc mv $FIX $FIXNEW; gitc commit -qam "no row"
x X6 2 "new path is not tracked: $FIX" "a file moved again without its row in the map following (a file gone with no row at all: DL1)" python3 $HC --replay $S/pl
clone; row '51.1%' '51.2%' generated; gitc commit -qam "a number as a path"
x G1 2 "does not look like a path" "a generated row that would turn 51.1% into 51.2%" python3 $HC --replay $S/pl
clone; row eval/nowhere/never_printed.json runs/never_printed.json generated; gitc commit -qam "an invented generated path"
x G2 2 "generated path does not occur in any file tracked at the base" "a generated row whose old path nothing ever named" python3 $HC --replay $S/pl
clone; row eval/stage5/manifests/C0R.json retrieval/manifests/C0R.json generated; row eval/stage5/manifests/C0R.json/part retrieval/part.json generated; gitc commit -qam "nested"
x G3 2 "path nested in or overlapping another" "two rows, one path nested in the other" python3 $HC --replay $S/pl
clone; row eval/stage5/manifests/C0R.json retrieval/manifests/C0R.json generated; row docs/plan_note.md plan/eval/stage5/manifests/C0R.json generated; gitc commit -qam "overlap"
x G4 2 "path nested in or overlapping another" "two rows, one path the tail of the other" python3 $HC --replay $S/pl
clone; row eval/runs/ runs/ prefix; gitc commit -qam "prefix"
x G5 2 "unknown kind 'prefix'" "a folder-prefix row" python3 $HC --replay $S/pl
echo "## declared deletions, on a scratch clone"
CI=.github/workflows/ci.yml       # tracked at the base, not pinned, named by no command and no saved value
clone; gitc rm -q LICENSE; gitc commit -qm "undeclared deletion"
x DL1 2 "tracked at the base, gone now, and not in the map: LICENSE" "a file deleted without a row in the deletions list" python3 $HC --replay $S/pl
PIN=$(loc docs/schema.md); clone; gitc rm -q $PIN; del $PIN planted; gitc commit -qam "a pinned file"
x DL2 2 "is pinned in freeze/tools/frozen.sha256 and cannot be deleted: $PIN" "a pinned file deleted and declared" python3 $HC --replay $S/pl
SRC=$(loc eval/stage4/orchestrator.py); clone; gitc rm -q $SRC; del $SRC planted; gitc commit -qam "a file the fixture names"
x DL3 2 "is named in freeze/expected.json and cannot be deleted" "a file that saved output lines name, deleted and declared" python3 $HC --replay $S/pl
clone; del $CI planted; gitc commit -qam "declared, not deleted"
x DL4 2 "declared as deleted but still tracked: $CI" "a row for a file that is still tracked" python3 $HC --replay $S/pl
CMD=$(loc eval/prices.py); clone; gitc rm -q $CMD; del $CMD planted; gitc commit -qam "a file a command runs"
x DL5 2 "is named in freeze/tools/commands.tsv and cannot be deleted" "a file the command table names, deleted and declared" python3 $HC --replay $S/pl
clone; del docs/never_was.md planted; gitc commit -qam "never tracked"
x DL6 2 "was not tracked at the base: docs/never_was.md" "a row for a file the base never tracked" python3 $HC --replay $S/pl
clone; printf 'docs/x.md\ta\tb\n' >> $CL/freeze/tools/deletions.tsv; gitc commit -qam "three columns"
x DL7 2 "deletions.tsv does not hold" "a row of the deletions list with three columns" python3 $HC --replay $S/pl
clone; gitc rm -q $CI; del $CI planted; gitc commit -qam "a declared deletion"; fresh
(cd $CL && python3 $S/forge.py $S/pl); H=$HC; t DL8 pass "one file deleted and declared; the capture does not name it"; H=freeze/tools/acceptance.py
say "     DL8 summary: $(grep -m1 '^deletions:' $S/pl.out | cut -c1-120)"
fresh; printf 'see %s\n' $CI >> $S/pl/s2_21_prices.stdout
(cd $CL && python3 $S/forge.py $S/pl); H=$HC; t DL9 FAIL "a captured output names the declared file"; H=freeze/tools/acceptance.py
echo "## declared changes, on a scratch clone with planted entries"
# dc <old> <new> [fix] [id]: a clone whose declared_changes.tsv gains one entry
DCID=s2_s6summary_C5b_vs_C5a
DCOLD=$(grep -m1 'COMMON SET n=34' $BASE/$DCID.stdout | sed 's/[[:space:]]*$//')
DCNEW=$(printf '%s' "$DCOLD" | sed 's/COMMON SET/COMMON   SET/')    # a realigned column: allowed
DCNUM=$(printf '%s' "$DCOLD" | sed 's/COMMON SET n=34/SHARED SET n=35/')
dc() { clone; printf '%s\t%s\t%s\t%s\t%s\n' "${4:-$DCID}" "$1" "$2" "${3:-planted}" "planted test" >> $CL/freeze/tools/declared_changes.tsv
       gitc commit -qam "planted declared change"; }
# what a run after that fix would have printed
dcprinted() { python3 - "$S/pl/$DCID.stdout" "$DCOLD" "$1" <<'PY'
import sys
p, old, new = sys.argv[1:]; L = open(p).read().split("\n")
n = sum(l.rstrip() == old for l in L); assert n == 1, n
open(p, "w").write("\n".join(new if l.rstrip() == old else l for l in L))
PY
}
[ -n "$DCOLD" ] || say "DC | setup | - | - | UNEXPECTED | the capture has no COMMON SET n=34 line |"
fresh; python3 $H --replay $S/pl > $S/pl.out 2>&1; DCB=$(sed -n 's/^  declared  *\([0-9][0-9]*\) .*/\1/p' $S/pl.out)
dc "$DCOLD" "$DCNEW"; fresh; dcprinted "$DCNEW"
tc DC0 pass "one declared change of spacing beside a number; the capture prints the new line"
n=$(sed -n 's/^  declared  *\([0-9][0-9]*\) .*/\1/p' $S/pl.out); [ -n "$DCB" ] && [ "$n" = $((DCB + 1)) ] && n=1; k=$(grep -c "^     1 / 1     $DCID  (planted)" $S/pl.out)
v=UNEXPECTED; [ "$n" = 1 ] && [ "$k" = 1 ] && v=as-wanted; say "DC0c | counted declared | - | - | $v | the ledger counts 1 more key as declared than the capture alone, and the entry 1 fixture line / 1 run line |"
fresh; dcprinted "$DCNEW"; forge
t DC1 FAIL "the same new line printed with no entry declaring it"
dc "$DCOLD" "$DCNEW"; fresh
tc DC2 FAIL "an unused entry: declared, and the capture still prints the old line"
dc "$DCOLD" "$DCNEW"; fresh; dcprinted "$DCNEW"; printf '%s\n' "$DCOLD" >> $S/pl/$DCID.stdout
tc DC3 FAIL "the new line is printed and the old line is printed too"
dc "$DCOLD" "$DCNUM"; fresh; dcprinted "$DCNUM"; (cd $CL && python3 $S/forge.py $S/pl)
x DC4 2 "which a declared change may not do" "an entry that changes a number (n=34 -> n=35) is refused" python3 $HC --replay $S/pl
dc "$DCOLD" "$DCNEW" planted s2_99_no_such_row
x DC5 2 "no table row has this id" "an entry for an id the table does not have" python3 $HC --replay $S/pl
dc "$DCOLD" "$DCNEW"; printf 'x\ty\n' >> $CL/freeze/tools/declared_changes.tsv; gitc commit -qam "short row"
x DC6 2 "not five columns" "a row of the list with two columns" python3 $HC --replay $S/pl
# the one number a fix was commissioned to change (NUMBER_CHANGES): only under that fix, only that number
N5ID=s2_s5summary_C1
N5OLD=$(grep -m1 '(C0 total 8,811,550)' freeze/expected.json | sed 's/^ *"//; s/",\{0,1\}$//')
N5NEW=$(printf '%s' "$N5OLD" | sed 's/8,811,550/8,814,756/')
N5OTH=$(printf '%s' "$N5OLD" | sed 's/8,811,550/8,814,755/')
[ -n "$N5OLD" ] || say "DC | setup | - | - | UNEXPECTED | expected.json has no (C0 total 8,811,550) line |"
dc "$N5OLD" "$N5NEW" "fix 5" $N5ID
x DC7 2 "which a declared change may not do" "an entry of fix 5 that changes the C0 total to a number other than the one named" python3 $HC --replay $S/pl
clone; sed -i '/^'$N5ID'\t/d' $CL/freeze/tools/declared_changes.tsv; printf '%s\t%s\t%s\t%s\t%s\n' $N5ID "$N5OLD" "$N5OTH" "fix 6" "planted test" >> $CL/freeze/tools/declared_changes.tsv; gitc commit -qam "planted: the fix 5 change under another fix"
x DC8 2 "which a declared change may not do" "the C0 total change itself, declared under another fix" python3 $HC --replay $S/pl
# the same change on another command: NUMBER_CHANGES is keyed by command id and fix together
N5ELSE=s2_03_test_harness
dc "$N5OLD" "$N5OTH" "fix 5" $N5ELSE
x DC9 2 "which a declared change may not do" "the C0 total change under fix 5, declared for a command that is not one of the ten" python3 $HC --replay $S/pl
# no digit changes, and still refused: a verdict word and a letter of a hash
# each starts from a tracked fix 6 entry (old line in the old vocabulary, new line as printed)
dcol() { awk -F'\t' -v id=s1_01_precondition -v pre="$1" '$1 == id && index($3, pre) == 1 {print $'$2'; exit}' freeze/tools/declared_changes.tsv; }
PFOLD=$(dcol '  [PASS] recomputed == ' 2)
PFNEW=$(dcol '  [PASS] recomputed == ' 3 | sed 's/\[PASS\]/[FAIL]/')
[ -n "$PFOLD" ] || say "DC | setup | - | - | UNEXPECTED | declared_changes.tsv has no [PASS] recomputed entry for s1_01_precondition |"
dc "$PFOLD" "$PFNEW" "fix 6" s1_01_precondition
x DC10 2 "which a declared change may not do" "an entry that turns [PASS] into [FAIL] on a line that also moves a path" python3 $HC --replay $S/pl
HXOLD=$(dcol 'recomputed fingerprint ' 2)
HXNEW=$(dcol 'recomputed fingerprint ' 3 | sed 's/f8f97ef80d95314acbe461458bece08c/f8f97ef80d95314adbe461458bece08c/')
[ -n "$HXOLD" ] && [ "$HXNEW" != "$(dcol 'recomputed fingerprint ' 3)" ] || say "DC | setup | - | - | UNEXPECTED | declared_changes.tsv has no fingerprint entry for s1_01_precondition |"
dc "$HXOLD" "$HXNEW" "fix 6" s1_01_precondition
x DC11 2 "which a declared change may not do" "an entry that changes one letter of the fingerprint (c -> d), no digit" python3 $HC --replay $S/pl
rm -rf $CL

echo "## the syntax-tree comparison"
A=$S/ast; mkdir -p $A/eval/stage9 $A/lab; C=$REPO/freeze/tools/ast_compare.py
cat > $A/eval/stage9/old.py <<'PY'
"""eval/stage9/old.py — reads eval/gold_spec.py and docs/schema.md."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
import gold_spec  # noqa: E402

SCHEMA = os.path.join(ROOT, "docs", "schema.md")
LOGS = os.path.join("eval", "runs")
LIMIT = 5


def count(rows):
    total = 0
    for r in rows:
        if r["n"] >= LIMIT:
            total += r["n"]
    print("see docs/schema.md", end="\n")
    print("rendered into a pinned file: docs/schema.md")
    return total + len(gold_spec.SPEC)
PY
printf 'old\tnew\tkind\neval/gold_spec.py\tcore/gold_questions.py\tfile\ndocs/schema.md\twarehouse/schema.md\tfile\neval/stage9/old.py\tlab/new.py\tfile\n' > $A/paths.tsv
# the rename as the rules allow it: the import keeps its name through an alias, the path
# expressions follow the move, one printed path is translated and one is kept as it was
sed -e '1s|eval/stage9/old.py|lab/new.py|; 1s|eval/gold_spec.py|core/gold_questions.py|; 1s|docs/schema.md|warehouse/schema.md|' \
    -e 's|^ROOT = os.path.dirname(os.path.dirname(HERE))|ROOT = os.path.dirname(HERE)|' \
    -e 's|sys.path.insert(0, os.path.dirname(HERE))|sys.path.insert(0, os.path.join(ROOT, "core"))|' \
    -e 's|^import gold_spec  # noqa: E402|import gold_questions as gold_spec  # noqa: E402|' \
    -e 's|"docs", "schema.md"|"warehouse", "schema.md"|; s|os.path.join("eval", "runs")|os.path.join("runs", "generation")|' \
    -e 's|print("see docs/schema.md"|print("see warehouse/schema.md"|' $A/eval/stage9/old.py > $A/lab/new.py
ac() { (cd $A && python3 $C eval/stage9/old.py "$@" --new-rel lab/new.py --paths paths.tsv --review-file $A/review.txt); }
x T0 3 "RESULT: equal, with the lines above to review" "the rename as allowed: equal, with lines to review" ac lab/new.py
say "     T0 output: $(sed -n 2p $S/pl.out | cut -c1-200)"
x T0a 3 "REVIEW  line 7: " "  ... the folder put on sys.path is printed for review" ac lab/new.py
x T0b 3 "starts from a bare string" "  ... the path built from a bare string is printed for review, not resolved" ac lab/new.py
x T0c 3 "KEPT    line 21: 'rendered into a pinned file: docs/schema.md'" "  ... the string left as it was is printed as KEPT" ac lab/new.py
[ "$(grep -c -E 'REVIEW|KEPT' $A/review.txt)" -ge 3 ] || say "T0f | review file | - | - | UNEXPECTED | the review file did not get the lines |"
sed 's/^LIMIT = 5$/LIMIT = 6/' $A/lab/new.py > $A/lab/t1.py;   x T1 1 "DIFFERENT" "a changed constant (LIMIT = 5 -> 6)" ac lab/t1.py
sed 's/>= LIMIT/> LIMIT/' $A/lab/new.py > $A/lab/t2.py;        x T2 1 "DIFFERENT" "a changed operator (>= -> >)" ac lab/t2.py
python3 - $A/lab/new.py $A/lab/t3.py <<'PY'
import sys
L = open(sys.argv[1]).read().split("\n"); i = next(k for k, l in enumerate(L) if l.startswith("    total = 0"))
j = next(k for k, l in enumerate(L) if l.startswith("    return ")); L[i], L[j] = L[j], L[i]; open(sys.argv[2], "w").write("\n".join(L))
PY
x T3 1 "DIFFERENT" "two statements reordered" ac lab/t3.py
sed 's|"warehouse", "schema.md"|"warehouse", "known_traps.md"|' $A/lab/new.py > $A/lab/t4.py
x T4 3 "REVIEW  line 10: .*known_traps.md" "a path expression points at a file the map does not give: printed for review" ac lab/t4.py
sed 's|^import gold_questions as gold_spec  # noqa: E402|import gold_questions  # noqa: E402|; s|len(gold_spec.SPEC)|len(gold_questions.SPEC)|' $A/lab/new.py > $A/lab/t5.py
x T5 1 "DIFFERENT" "a body rename: the module is used under its new name" ac lab/t5.py
sed 's|^import gold_questions as gold_spec  # noqa: E402|import gold_questions  # noqa: E402|' $A/lab/new.py > $A/lab/t5b.py
x T5b 1 "the import binds \['gold_questions'\], it bound \['gold_spec'\]" "an import that binds another name" ac lab/t5b.py
sed 's|^LIMIT = 5$|LIMIT = 5\n|' $A/lab/new.py > $A/lab/t6.py;  x T6 1 "line count differs" "a line added" ac lab/t6.py
sed 's|see warehouse/schema.md|see warehouse/schema.sql|' $A/lab/new.py > $A/lab/t7.py
x T7 1 "a string changed, and is neither" "a printed string changed beyond the path map" ac lab/t7.py
printf '[{"file": "lab/new.py", "old": "see docs/schema.md", "new": "see warehouse/schema.sql"}]' > $A/pairs.json
x T7p 3 "PAIR    line 20: 'see docs/schema.md'  ->  'see warehouse/schema.sql'" "the same change, declared as a pair: accepted and printed" ac lab/t7.py --pairs pairs.json
sed 's|, end="\\n")|, sep="\\n")|' $A/lab/new.py > $A/lab/t9.py; x T9 1 "DIFFERENT" "a renamed keyword argument (end= -> sep=)" ac lab/t9.py
sed 's|^ROOT = os.path.dirname(HERE)|ROOT = os.path.dirname(os.path.dirname(HERE))|' $A/lab/new.py > $A/lab/t10.py
x T10 1 "an unchanged path expression now points elsewhere" "a moved file whose unchanged ROOT expression now points above the repository" ac lab/t10.py
cp $A/eval/stage9/old.py $A/lab/same.py
x T8 0 "RESULT: equal$" "a file against itself, with the tracked map" python3 $C $A/eval/stage9/old.py $A/lab/same.py --old-rel a.py --new-rel a.py

bad=$(grep -c UNEXPECTED $LOG); total=$(grep -c ' | ' $LOG)
rm -rf $S
echo "end: $total test lines, $bad UNEXPECTED; porcelain [$(git status --porcelain)]"
[ "$bad" = 0 ]
