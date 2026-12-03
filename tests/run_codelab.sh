#!/bin/bash
# Runs every codelab step (codelab/README.md) on the QNX target and checks the
# verdicts and log lines the codelab promises. Same flow a learner follows:
# copy the starter project, drop in each step's controller, run `referee check`.
#   bash tests/run_codelab.sh            all steps
#   bash tests/run_codelab.sh --step 7   only step 7 (and its exercise)
cd "$(dirname "$0")/.." || exit 1
only=""
[ "$1" = "--step" ] && only="$2"
W="work/codelab-$(date +%H%M%S)"
mkdir -p work && cp -r examples/pid/agent_demo "$W"
R="sh bin/referee check --project $W ${DURATION:+--duration $DURATION}"
fails=0

step() {  # step <n> <name> <controller.c or -> <want verdict> [grep pattern in output] [grep pattern in controller.log]
  n="$1" name="$2" src="$3" want="$4" pat="$5" logpat="$6"
  [ -n "$only" ] && [ "$n" != "$only" ] && return
  [ "$src" != - ] && cp "$src" "$W/src/controller.c"
  echo "==== $name"
  out="$($R)"; echo "$out"
  # The verdict comes from the signed record (verdict.json), not from the styled text.
  ev="$(echo "$out" | sed -n 's/^ *evidence  *\([^ ]*\).*/\1/p' | tail -1)"
  got="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1] + "/verdict.json"))["verdict"])' "$ev" 2>/dev/null)"
  ok=1
  if [ "$got" = "$want" ] || { [ "$want" = PASS ] && [ "$got" = INCONCLUSIVE ]; }; then :; else ok=0; fi
  [ -n "$pat" ] && ! echo "$out" | grep -q -- "$pat" && { echo ">>> missing in output: $pat"; ok=0; }
  if [ -n "$logpat" ]; then
    log="$(ls -d "$W"/evidence/*/ | tail -1)controller.log"
    echo "-- controller.log:"; cat "$log"
    IFS='|' read -ra pats <<< "$logpat"     # several required lines, separated by |
    for lp in "${pats[@]}"; do
      grep -q -- "$lp" "$log" || { echo ">>> missing in controller.log: $lp"; ok=0; }
    done
  fi
  if [ $ok = 1 ]; then echo ">>> $name: expected $want, got $got: OK"
  else echo ">>> $name: expected $want, got $got: MISMATCH"; fails=$((fails + 1)); fi
  echo
}

sed 's/^#define WORKER_PRIO 40$/#define WORKER_PRIO 41/' codelab/steps/step7_fix.c > "$W/step7_fix41.c"

step 3 "step 3 (starter stub)"  -                                FAIL
step 4 "step 4 (echo u=0)"      codelab/steps/step4_echo.c       FAIL '× Control law'
step 5 "step 5 (PID)"           codelab/steps/step5_pid.c        PASS
step 6 "step 6 (inheritance)"   codelab/steps/step6_inherit.c    PASS '' 'before any message: running at 10|handling sample 2000: running at 40'
step 7 "step 7 (worker)"        codelab/steps/step7_worker.c     FAIL '× Deadline' 'worker replying to sample [0-9]*: running at 10'
step 7 "step 7 exercise (worker at 40)" codelab/steps/step7_fix.c PASS '' 'worker replying to sample [0-9]*: running at 40'
step 7 "step 7 exercise (worker at 41)" "$W/step7_fix41.c"       FAIL '× Priority ceiling'
echo "codelab mismatches: $fails"
exit $fails
