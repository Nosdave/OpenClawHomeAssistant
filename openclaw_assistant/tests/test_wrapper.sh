#!/usr/bin/env bash
# Shell tests for the add-on (not copied into the image):
#   1. openclaw-wrapper.sh: the allow/deny matrix (update refusal, writing
#      doctor refusal, the 2026.11.10 database capture/restore refusal, HOLD
#      allow-list, OC_ADDON_UNSAFE escape), run against a fake `node` that
#      echoes the argv it was exec'd with.
#   2. run.sh's migration-gate wait/trap pattern (early_stop, run_migration_gate
#      and enter_hold, extracted verbatim from run.sh) against a fake
#      `oc-upgrade` that sleeps, records a forwarded SIGTERM and exits with a
#      chosen status.
#   3. run.sh's `gate --plan` block (timeout -> HOLD, plan lines handed to the
#      gate run so they are not printed twice; contract addendum 2 item 11).
#   4. run.sh's shutdown(): the one-time "still stopping after 60 s" warning and
#      the SIGKILL at 270 s (addendum 2 item 12), with `sleep 1` sped up.
#
# Usage: bash openclaw_assistant/tests/test_wrapper.sh     (exit 0 = all passed)
set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ADDON_DIR="$(cd "${HERE}/.." && pwd)"
WRAPPER_SRC="${ADDON_DIR}/openclaw-wrapper.sh"
RUN_SH="${ADDON_DIR}/run.sh"

T="$(mktemp -d "${TMPDIR:-/tmp}/oc-shell-test.XXXXXX")"
trap 'rm -rf "$T"' EXIT

PASS=0
FAIL=0
pass() { PASS=$((PASS + 1)); }
fail() { FAIL=$((FAIL + 1)); echo "FAIL: $*" >&2; }
# check DESCRIPTION COMMAND...: pass when the command succeeds.
check() {
  local desc="$1"
  shift
  if "$@"; then pass; else fail "$desc"; fi
}

# ------------------------------------------------------------------------------
# 1. Wrapper
# ------------------------------------------------------------------------------
mkdir -p "$T/oc-addon" "$T/pkg" "$T/bin" "$T/fakebin" "$T/brewbin" "$T/upg"
cp "$WRAPPER_SRC" "$T/oc-addon/openclaw"
chmod +x "$T/oc-addon/openclaw"
ENTRY="$T/pkg/openclaw.mjs"
: > "$ENTRY"
printf '%s\n' "$ENTRY" > "$T/oc-addon/openclaw-entry"
printf '2026.9.9\n' > "$T/oc-addon/openclaw-pinned-version"
# Called through a symlink, like /usr/bin/openclaw in the image.
ln -s "$T/oc-addon/openclaw" "$T/bin/openclaw"
cat > "$T/fakebin/node" <<'EOF'
#!/bin/sh
# Fake node: print the argv it was exec'd with, one [arg] per argument.
printf 'EXEC'
for a in "$@"; do printf ' [%s]' "$a"; done
printf '\n'
exit 0
EOF
chmod +x "$T/fakebin/node"
# The image's Node, recorded at build time (Dockerfile: openclaw-node).
printf '%s\n' "$T/fakebin/node" > "$T/oc-addon/openclaw-node"
# A Homebrew node that comes first on PATH (run.sh puts linuxbrew/bin early).
printf '#!/bin/sh\necho BREW-NODE "$@"\n' > "$T/brewbin/node"
chmod +x "$T/brewbin/node"

OC="$T/bin/openclaw"
HOLD_FILE="$T/upg/hold.txt"
EXTRA_ENV=()

# Run the wrapper with a controlled environment; sets OUT, ERR, RC and
# DIR_WARNED (the OC_UPGRADE_DIR override warning, which is not part of ERR:
# every test points OC_UPGRADE_DIR at its own HOLD directory).
DIR_WARNING=", not from /config/.openclaw-upgrade"
invoke() {
  OUT="$(env -u OC_ADDON_UNSAFE PATH="$T/brewbin:/usr/bin:/bin" OC_UPGRADE_DIR="$T/upg" \
           ${EXTRA_ENV[@]+"${EXTRA_ENV[@]}"} "$OC" "$@" 2>"$T/stderr")"
  RC=$?
  ERR="$(grep -vF -- "$DIR_WARNING" "$T/stderr" || true)"
  if grep -qF -- "$DIR_WARNING" "$T/stderr"; then DIR_WARNED=true; else DIR_WARNED=false; fi
}

expected_exec() {
  local line="EXEC [${ENTRY}]" a
  for a in "$@"; do line="${line} [${a}]"; done
  printf '%s' "$line"
}

describe() { printf '%s openclaw %s' "${EXTRA_ENV[*]:-}" "$*"; }

# The command is exec'd unchanged (argv preserved), with no wrapper output.
allow() {
  invoke "$@"
  if [ "$RC" -eq 0 ] && [ "$OUT" = "$(expected_exec "$@")" ] && [ -z "$ERR" ]; then
    pass
  else
    fail "expected allow: $(describe "$@") -> rc=$RC out='$OUT' err='$ERR'"
  fi
}

# Allowed through OC_ADDON_UNSAFE=1: exec'd unchanged, with the bypass warning.
allow_unsafe() {
  invoke "$@"
  if [ "$RC" -eq 0 ] && [ "$OUT" = "$(expected_exec "$@")" ] && \
     [[ "$ERR" == *"OC_ADDON_UNSAFE=1"*"bypassed"* ]]; then
    pass
  else
    fail "expected unsafe allow: $(describe "$@") -> rc=$RC out='$OUT' err='$ERR'"
  fi
}

# Refused with exit 2, nothing exec'd, and stderr containing $1.
deny() {
  local needle="$1"
  shift
  invoke "$@"
  if [ "$RC" -eq 2 ] && [ -z "$OUT" ] && [[ "$ERR" == *"$needle"* ]]; then
    pass
  else
    fail "expected deny ($needle): $(describe "$@") -> rc=$RC out='$OUT' err='$ERR'"
  fi
}
DOCTOR_MSG="oc-upgrade retry --doctor"
HOLD_MSG="the add-on is holding OpenClaw"
UPDATE_MSG="openclaw update is disabled"
DB_MSG="database restore-session-dependencies are not run by hand in this add-on"

# --- normal operation (no hold.txt), pinned 2026.9.9 --------------------------
rm -f "$HOLD_FILE"
allow --version
allow -V
allow status
allow gateway run
allow plugins install "npm:@openclaw/brave-plugin@2026.9.9" --pin --force --accept-capabilities
allow config set gateway.port 18790
allow config get "a b" "c'd"
allow agents add work --non-interactive
allow doctor --lint
allow doctor --lint --json
allow doctor --lint --json --all --severity-min info
allow doctor --json
allow doctor --post-upgrade
allow doctor --help
allow doctor -h
allow --dev doctor --lint
allow --profile p doctor --lint
allow --log-level debug doctor --json
allow -- doctor --lint
allow help doctor
deny "$DOCTOR_MSG" doctor
deny "$DOCTOR_MSG" doctor --non-interactive
deny "$DOCTOR_MSG" doctor --fix
deny "$DOCTOR_MSG" doctor --fix --non-interactive
deny "$DOCTOR_MSG" doctor --repair
deny "$DOCTOR_MSG" doctor --lint --fix
deny "$DOCTOR_MSG" doctor --json --yes
deny "$DOCTOR_MSG" doctor --help --force
deny "$DOCTOR_MSG" doctor --lint --generate-gateway-token
deny "$DOCTOR_MSG" doctor --lint --allow-exec
deny "$DOCTOR_MSG" doctor --lint --state-sqlite
deny "$DOCTOR_MSG" doctor --lint --state-sqlite=/tmp/x.sqlite
deny "$DOCTOR_MSG" doctor --json --session-sqlite
deny "$DOCTOR_MSG" doctor --json --session-sqlite-store=x
deny "$DOCTOR_MSG" doctor --json --session-sqlite-agent main
deny "$DOCTOR_MSG" doctor --json --session-sqlite-all-agents
deny "$DOCTOR_MSG" doctor -- --lint
deny "$DOCTOR_MSG" --profile p doctor
deny "$DOCTOR_MSG" -- doctor
deny "$DOCTOR_MSG" --dev doctor --non-interactive
deny "$UPDATE_MSG" update
deny "$UPDATE_MSG" update --help
deny "$UPDATE_MSG" --update
deny "$UPDATE_MSG" --dev --update
# OpenClaw rewrites `--update` only in the root-option position; after a command
# word it is that command's (unknown) option, not the update command.
allow gateway --update

# --- OpenClaw 2026.11.10 database commands (design decision D3) ----------------
# migration-capture create|restore and restore-session-dependencies copy or
# replace the state outside the add-on's steps; everything else of `database`
# passes outside a HOLD, as before. The subcommand path is found the way
# OpenClaw finds it: options and root options (also after the command word)
# are skipped, and a bare `--` does not hide the words after it.
allow database migration-capture capabilities
allow database migration-capture capabilities --json
allow --profile p database migration-capture capabilities
allow database migration-capture
allow database migration-capture --help
allow database --help
allow database preflight /tmp/x.sqlite --json
allow database preflight-agent /tmp/a.sqlite --agent-id main
allow database ownership status
allow database port --to sqlite --dry-run
allow database restore-migration-backup /tmp/b.sqlite /tmp/s.sqlite
allow database verify-preservation a.json b.json --original-sha256 x --candidate-sha256 y
allow config get database
allow agents add restore-session-dependencies --non-interactive
deny "$DB_MSG" database migration-capture create --output /tmp/cap
deny "$DB_MSG" database migration-capture create --base-archive /tmp/a.tar.gz --output /tmp/cap --json
deny "$DB_MSG" database migration-capture create --externally-quiesced --request-id r --suspension-id s --output o
deny "$DB_MSG" database migration-capture create --output=/tmp/cap
deny "$DB_MSG" database migration-capture restore /tmp/cap --target /tmp/t --manifest-sha256 abc
deny "$DB_MSG" database migration-capture restore --target /tmp/t --manifest-sha256 abc -- /tmp/cap
deny "$DB_MSG" database migration-capture restore --json --manifest-sha256=abc --target=/tmp/t /tmp/cap
deny "$DB_MSG" database restore-session-dependencies --input /tmp/in --sha256 abc
deny "$DB_MSG" database restore-session-dependencies --sha256=abc --input=/tmp/in --json
deny "$DB_MSG" database restore-session-dependencies
# --output takes the next word as its value, even `--help`: no help exception
deny "$DB_MSG" database migration-capture create --output --help
deny "$DB_MSG" database migration-capture create --help
deny "$DB_MSG" --dev database migration-capture create --output o
deny "$DB_MSG" --profile p database restore-session-dependencies --input i --sha256 s
deny "$DB_MSG" --no-color --log-level debug database migration-capture restore c --target t --manifest-sha256 d
deny "$DB_MSG" database --profile p migration-capture create --output o
deny "$DB_MSG" database --profile=p migration-capture create --output o
deny "$DB_MSG" database migration-capture --dev restore c --target t --manifest-sha256 d
deny "$DB_MSG" database --log-level debug restore-session-dependencies --input i --sha256 s
deny "$DB_MSG" database --container c migration-capture create --output o
deny "$DB_MSG" database -- migration-capture create
deny "$DB_MSG" database migration-capture -- create
deny "$DB_MSG" -- database restore-session-dependencies --input i --sha256 s
invoke database migration-capture create --output /tmp/cap
check "database refusal: no backup advice: err='$ERR'" \
  grep -qxF "Back up with an encrypted Home Assistant backup of the add-on instead. Read-only: openclaw database migration-capture capabilities" "$T/stderr"
# OpenClaw 2026.11.10's other new commands stay allowed: `pair <code>` and `id`
# (named in SECURITY.md), `node join`, `templates draft`, `tools usage`,
# `agents render-blobster`, `database prepare-state` (PostgreSQL only)
allow pair ABCD-EFGH --yes
allow id status
allow id rebind --cancel
allow node join openclaw-node://synthetic
allow templates draft /config/clawd
allow tools usage status
allow agents render-blobster design.json --out /tmp/b.svg
allow database prepare-state --expected-store-id 00000000-0000-4000-8000-000000000000 --expected-namespace x
EXTRA_ENV=(OC_ADDON_UNSAFE=1)
allow_unsafe database migration-capture create --output /tmp/cap
allow_unsafe database migration-capture restore /tmp/cap --target /tmp/t --manifest-sha256 abc
allow_unsafe database restore-session-dependencies --input /tmp/in --sha256 abc
EXTRA_ENV=(OC_ADDON_UNSAFE=0)
deny "$DB_MSG" database migration-capture create --output /tmp/cap
EXTRA_ENV=()

# --- OpenClaw 2026.12 ----------------------------------------------------------
# `setup --terminal-path <launcher>` puts another openclaw launcher on the PATH
# of new shells, in front of the wrapper: refused. Every other setup passes.
SETUP_MSG="openclaw setup --terminal-path is disabled in this Home Assistant add-on."
deny "$SETUP_MSG" setup --terminal-path /config/.openclaw/bin/openclaw
deny "$SETUP_MSG" setup --terminal-path=/config/.openclaw/bin/openclaw
deny "$SETUP_MSG" --dev setup --wizard --terminal-path /x
deny "$SETUP_MSG" --profile p setup --terminal-path /x
allow setup
allow setup --wizard
allow setup -m status
allow onboard --terminal-path /x
EXTRA_ENV=(OC_ADDON_UNSAFE=1)
allow_unsafe setup --terminal-path /x
EXTRA_ENV=()
# `doctor --client-credentials [source]` writes credentials: a writing doctor,
# also beside --json or --lint.
deny "$DOCTOR_MSG" doctor --client-credentials
deny "$DOCTOR_MSG" doctor --client-credentials macos-identity --json
deny "$DOCTOR_MSG" doctor --lint --client-credentials=macos-identity
# The package entry must not hand over to a release launcher an update left
# beside it (release-launcher-forward.mjs): whatever the wrapper execs gets
# OPENCLAW_RELEASE_LAUNCHER_FORWARDED=1, also when the caller's environment
# says otherwise and in the OC_ADDON_UNSAFE path.
cat > "$T/fakebin/node-env" <<'EOF'
#!/bin/sh
printf 'FORWARDED=%s\n' "${OPENCLAW_RELEASE_LAUNCHER_FORWARDED:-unset}"
EOF
chmod +x "$T/fakebin/node-env"
printf '%s\n' "$T/fakebin/node-env" > "$T/oc-addon/openclaw-node"
invoke status
check "launcher variable not set for the exec'd OpenClaw: out='$OUT'" [ "$OUT" = "FORWARDED=1" ]
EXTRA_ENV=(OPENCLAW_RELEASE_LAUNCHER_FORWARDED=0)
invoke gateway run
check "launcher variable taken from the caller: out='$OUT'" [ "$OUT" = "FORWARDED=1" ]
EXTRA_ENV=(OC_ADDON_UNSAFE=1)
invoke doctor --fix
check "launcher variable not set in the unsafe path: out='$OUT'" [ "$OUT" = "FORWARDED=1" ]
EXTRA_ENV=()
printf '%s\n' "$T/fakebin/node" > "$T/oc-addon/openclaw-node"
# The writing-doctor refusal names what `oc-upgrade retry --doctor` does first: the
# Home Assistant backup check (the gate writes no archive of its own any more).
invoke doctor --fix
check "doctor refusal: does not say the gate checks the Home Assistant backup first: err='$ERR'" \
  grep -qxF "Run: oc-upgrade retry --doctor   and restart the add-on — it first checks for an encrypted Home Assistant backup of the add-on, then runs doctor --fix twice with checks." "$T/stderr"
check "doctor refusal: still mentions the removed gate archive: err='$ERR'" \
  bash -c '! grep -qiE "gate_archive|age-encrypted|archives the state" "$1"' _ "$T/stderr"
EXTRA_ENV=(OC_ADDON_UNSAFE=1)
allow_unsafe doctor --help
allow_unsafe doctor --fix --non-interactive
allow_unsafe agents add work --non-interactive
deny "$UPDATE_MSG" update
EXTRA_ENV=(OC_ADDON_UNSAFE=0)
deny "$DOCTOR_MSG" doctor
EXTRA_ENV=()

# --- HOLD (hold.txt present in OC_UPGRADE_DIR) ---------------------------------
printf 'OpenClaw is held (test)\n' > "$HOLD_FILE"
allow --version
allow -V
allow -v
allow --help
allow --no-color --version
allow help
allow help doctor
allow doctor --lint
allow doctor --lint --json
allow doctor --json
allow doctor --post-upgrade
allow doctor --help
allow config validate
allow config validate --json
allow config get gateway.port
allow config file
allow config schema
allow config --help
allow database preflight
allow database preflight-agent main
allow database --help
allow logs
allow logs --follow
deny "$HOLD_MSG"
deny "$HOLD_MSG" --dev
deny "$HOLD_MSG" status
deny "$HOLD_MSG" gateway run
deny "$HOLD_MSG" node run --host h --port 1
deny "$HOLD_MSG" plugins install x
deny "$HOLD_MSG" plugins list
deny "$HOLD_MSG" agents add work --non-interactive
deny "$HOLD_MSG" onboard
deny "$HOLD_MSG" configure
deny "$HOLD_MSG" config
deny "$HOLD_MSG" config set gateway.port 1
deny "$HOLD_MSG" config unset gateway.port
deny "$HOLD_MSG" database
deny "$HOLD_MSG" database migrate
deny "$HOLD_MSG" database migration-capture capabilities
deny "$HOLD_MSG" database migration-capture create --output /tmp/cap
deny "$HOLD_MSG" database restore-session-dependencies --input i --sha256 s
deny "$HOLD_MSG" pair ABCD-EFGH --yes
deny "$HOLD_MSG" id status
deny "$HOLD_MSG" doctor
deny "$HOLD_MSG" doctor --fix
deny "$HOLD_MSG" doctor --lint --fix
deny "$HOLD_MSG" doctor -- --lint
deny "$UPDATE_MSG" update
EXTRA_ENV=(OC_ADDON_UNSAFE=1)
allow_unsafe status
allow_unsafe doctor --fix
allow_unsafe database migration-capture create --output /tmp/cap
allow_unsafe agents add work --non-interactive
deny "$UPDATE_MSG" update
EXTRA_ENV=()
# The HOLD marker location follows OC_UPGRADE_DIR: another dir has no hold.
EXTRA_ENV=(OC_UPGRADE_DIR="$T/other-upg")
allow status
EXTRA_ENV=()

# --- OpenClaw 2026.7.x pinned: old doctor behaviour, HOLD still applies -------
printf '2026.7.1-2\n' > "$T/oc-addon/openclaw-pinned-version"
rm -f "$HOLD_FILE"
allow doctor --fix --non-interactive
allow doctor
deny "$DB_MSG" database migration-capture create --output /tmp/cap
printf 'held\n' > "$HOLD_FILE"
deny "$HOLD_MSG" doctor --fix
deny "$HOLD_MSG" status
allow doctor --lint
rm -f "$HOLD_FILE"

# --- unknown pinned version: fail closed (doctor rule applies) ----------------
rm -f "$T/oc-addon/openclaw-pinned-version"
deny "$DOCTOR_MSG" doctor --fix
printf 'garbage\n' > "$T/oc-addon/openclaw-pinned-version"
deny "$DOCTOR_MSG" doctor --fix
printf '2026.9.9\n' > "$T/oc-addon/openclaw-pinned-version"

# --- the image's Node, never a Homebrew node first on PATH (F8) ---------------
# invoke puts $T/brewbin first on PATH: every allow() above already proved that
# the recorded node ran. Without a usable record, PATH is the fallback.
invoke status
check "node: recorded image node not used (out='$OUT')" [ "$OUT" = "$(expected_exec status)" ]
printf '%s\n' "$T/missing/node" > "$T/oc-addon/openclaw-node"
invoke status
check "node: stale record did not fall back to PATH (out='$OUT')" [ "$OUT" = "BREW-NODE $ENTRY status" ]
rm -f "$T/oc-addon/openclaw-node"
EXTRA_ENV=(PATH="$T/fakebin:/usr/bin:/bin")
allow status
EXTRA_ENV=()
printf '%s\n' "$T/fakebin/node" > "$T/oc-addon/openclaw-node"

# --- OC_UPGRADE_DIR override: warned like OC_ADDON_UNSAFE (F14) ---------------
invoke status
check "upgrade dir: override not warned (err='$(cat "$T/stderr")')" [ "$DIR_WARNED" = "true" ]
check "upgrade dir: warning lacks the directory" grep -qF "openclaw: OC_UPGRADE_DIR=$T/upg — HOLD marker read from $T/upg$DIR_WARNING" "$T/stderr"
check "upgrade dir: warning still says the checks are bypassed" bash -c "! grep -qF 'safety checks bypassed (HOLD' \"\$1\"" _ "$T/stderr"
for d in /config/.openclaw-upgrade /config/.openclaw-upgrade/; do
  EXTRA_ENV=(OC_UPGRADE_DIR="$d")
  allow status
  check "upgrade dir: default $d warned" [ "$DIR_WARNED" = "false" ]
done
EXTRA_ENV=(OC_UPGRADE_DIR=)
allow status
check "upgrade dir: empty value warned" [ "$DIR_WARNED" = "false" ]
EXTRA_ENV=(OC_ADDON_UNSAFE=1)
allow_unsafe status
check "upgrade dir: warned twice with OC_ADDON_UNSAFE=1" [ "$DIR_WARNED" = "false" ]
EXTRA_ENV=()
printf 'held\n' > "$HOLD_FILE"
deny "$HOLD_MSG" status
check "upgrade dir: no warning in HOLD" [ "$DIR_WARNED" = "true" ]
rm -f "$HOLD_FILE"

# --- broken install: entry missing -> 127 -------------------------------------
mv "$ENTRY" "$ENTRY.away"
invoke --version
if [ "$RC" -eq 127 ] && [[ "$ERR" == *"package entry not found"* ]]; then pass; else
  fail "missing entry: rc=$RC err='$ERR'"; fi
mv "$ENTRY.away" "$ENTRY"

WRAPPER_PASS=$PASS
WRAPPER_FAIL=$FAIL

# ------------------------------------------------------------------------------
# 2. run.sh migration-gate wait/trap pattern (R-6, critique B16/B17)
# ------------------------------------------------------------------------------
extract_function() {  # $1 = function name; prints its definition from run.sh
  awk -v name="$1" '
    $0 ~ "^" name "\\(\\) \\{$" { on = 1 }
    on { print }
    on && /^}$/ { exit }
  ' "$RUN_SH"
}
for fn in early_stop enter_hold run_migration_gate; do
  if [ -z "$(extract_function "$fn")" ]; then
    fail "run.sh has no top-level function ${fn}()"
  fi
done

mkdir -p "$T/gate/bin"
{
  cat <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
UPG_DIR="$1"
OPENCLAW_RUNTIME_VERSION="2026.9.9"
GATE_PID=""
GATE_WAIT_INTERRUPTED=false
SHUTTING_DOWN="false"
STATE_HOLD=false
STATE_HOLD_REASON=""
GATE_PLAN_OUT="${TEST_GATE_PLAN_OUT:-}"
EOF
  extract_function early_stop
  echo 'trap early_stop INT TERM'
  extract_function enter_hold
  extract_function run_migration_gate
  cat <<'EOF'
run_migration_gate
echo "RESULT STATE_HOLD=${STATE_HOLD} SHUTTING_DOWN=${SHUTTING_DOWN}"
if [ "$SHUTTING_DOWN" = "true" ]; then echo "INFO: Stop requested during startup; exiting."; exit 0; fi
EOF
} > "$T/gate/runner.sh"

# Fake `oc-upgrade gate`: records its start, env and a forwarded SIGTERM, then
# exits FAKE_RC after FAKE_SLEEP seconds (or at once on TERM with
# FAKE_EXIT_ON_TERM=1). FAKE_WRITE_HOLD=1 writes hold.txt first.
cat > "$T/gate/bin/oc-upgrade" <<'EOF'
#!/usr/bin/env bash
d="$FAKE_DIR"
echo "$$ $* FROM_RUNSH=${OC_GATE_FROM_RUNSH:-}" > "$d/started"
printf '%s' "${OC_GATE_PLAN_SHOWN:-}" > "$d/plan_shown"
on_term() {
  echo TERM >> "$d/got_term"
  if [ "${FAKE_EXIT_ON_TERM:-0}" = "1" ]; then exit "${FAKE_RC:-7}"; fi
}
trap on_term TERM
end=$((SECONDS + ${FAKE_SLEEP:-2}))
while [ "$SECONDS" -lt "$end" ]; do sleep 0.1; done
if [ "${FAKE_WRITE_HOLD:-0}" = "1" ]; then
  printf 'OpenClaw is held — migration gate run test, phase doctor1\nReason [doctor-failed]: fake\n' > "$OC_UPGRADE_DIR_FOR_FAKE/hold.txt"
fi
exit "${FAKE_RC:-7}"
EOF
chmod +x "$T/gate/bin/oc-upgrade"

# gate_case NAME SIGNALS(n TERMs to send) EXPECT_LOG_SUBSTRING [VAR=VALUE ...]
gate_case() {
  local name="$1" signals="$2" expect="$3" i pid rc
  shift 3
  local d="$T/gate/$name"
  rm -rf "$d"
  mkdir -p "$d/upg"
  if [ -n "${STALE_HOLD:-}" ]; then printf 'stale reason from an earlier run\n' > "$d/upg/hold.txt"; fi
  env PATH="$T/gate/bin:$PATH" FAKE_DIR="$d" OC_UPGRADE_DIR_FOR_FAKE="$d/upg" "$@" \
    bash "$T/gate/runner.sh" "$d/upg" > "$d/log" 2>&1 &
  pid=$!
  for _ in $(seq 1 100); do [ -s "$d/started" ] && break; sleep 0.05; done
  if [ ! -s "$d/started" ]; then
    fail "gate[$name]: fake gate did not start"
  fi
  for ((i = 0; i < signals; i++)); do
    sleep 0.3
    kill -TERM "$pid" 2>/dev/null || true
  done
  rc=0
  wait "$pid" || rc=$?
  if [ "$rc" -ne 0 ]; then fail "gate[$name]: runner exited $rc"; fi
  if ! grep -q "^[0-9]* gate FROM_RUNSH=1$" "$d/started" 2>/dev/null; then
    fail "gate[$name]: not started as 'OC_GATE_FROM_RUNSH=1 oc-upgrade gate': $(cat "$d/started" 2>/dev/null)"
  fi
  if [ "$signals" -gt 0 ]; then
    if [ "$(grep -c TERM "$d/got_term" 2>/dev/null || echo 0)" -lt 1 ]; then
      fail "gate[$name]: SIGTERM was not forwarded to the gate"
    fi
  elif [ -e "$d/got_term" ]; then
    fail "gate[$name]: gate got an unexpected SIGTERM"
  fi
  if grep -qF -- "$expect" "$d/log"; then
    pass
  else
    fail "gate[$name]: log lacks '$expect':"
    sed 's/^/    | /' "$d/log" >&2
  fi
  if grep -q "not a child" "$d/log"; then
    fail "gate[$name]: wait reported 'not a child'"
  fi
  GATE_CASE_DIR="$d"
}

# TERM mid-run: forwarded, the gate finishes on its own and exits 7; the real
# status (not the 143 of the interrupted wait) is observed.
gate_case term-then-7 1 "stopped (exit 7)" FAKE_SLEEP=2 FAKE_RC=7
check "term-then-7: unexpected result" grep -q "RESULT STATE_HOLD=false SHUTTING_DOWN=true" "$GATE_CASE_DIR/log"
check "term-then-7: no early exit" grep -q "Stop requested during startup; exiting." "$GATE_CASE_DIR/log"
# Two TERMs while the gate is still running: both forwarded, real status kept.
gate_case two-terms 2 "stopped (exit 7)" FAKE_SLEEP=2 FAKE_RC=7
check "two-terms: expected 2 forwarded TERMs" [ "$(grep -c TERM "$GATE_CASE_DIR/got_term")" -eq 2 ]
# The gate exits at once on TERM (status collected right after the trap).
gate_case exit-on-term 1 "stopped (exit 7)" FAKE_SLEEP=5 FAKE_RC=7 FAKE_EXIT_ON_TERM=1
# The gate's own interrupted status 143 is kept (not replaced by 127).
gate_case exit-143 1 "stopped (exit 143)" FAKE_SLEEP=5 FAKE_RC=143 FAKE_EXIT_ON_TERM=1
# No signal, success: no HOLD.
gate_case ok 0 "RESULT STATE_HOLD=false SHUTTING_DOWN=false" FAKE_SLEEP=0 FAKE_RC=0
check "ok: OC_GATE_PLAN_SHOWN set without a plan" [ ! -s "$GATE_CASE_DIR/plan_shown" ]
# The plan lines run.sh printed are handed to the gate run (it does not repeat them).
gate_case plan-shown 0 "RESULT STATE_HOLD=false" FAKE_SLEEP=0 FAKE_RC=0 \
  TEST_GATE_PLAN_OUT=$'[gate] plan: runtime=2026.9.9 -> gate run mode=from-7x\nWARN [gate] w'
check "plan-shown: plan line not passed to the gate" \
  grep -qxF "[gate] plan: runtime=2026.9.9 -> gate run mode=from-7x" "$GATE_CASE_DIR/plan_shown"
check "plan-shown: WARN line not passed to the gate" grep -qxF "WARN [gate] w" "$GATE_CASE_DIR/plan_shown"
# No signal, gate HOLD (exit 20 with hold.txt): enter_hold keeps the gate's text.
gate_case hold-20 0 "ERROR: Reason [doctor-failed]: fake" FAKE_SLEEP=0 FAKE_RC=20 FAKE_WRITE_HOLD=1
check "hold-20: STATE_HOLD not set" grep -q "RESULT STATE_HOLD=true" "$GATE_CASE_DIR/log"
check "hold-20: hold.txt overwritten" grep -q "Reason \[doctor-failed\]: fake" "$GATE_CASE_DIR/upg/hold.txt"
# A stale hold.txt is removed before the gate starts (B16): an internal error
# without a fresh hold.txt gets run.sh's own reason, never the stale one.
STALE_HOLD=1 gate_case stale-hold 0 "failed unexpectedly (exit 1)" FAKE_SLEEP=0 FAKE_RC=1
if grep -q "stale reason" "$GATE_CASE_DIR/log" "$GATE_CASE_DIR/upg/hold.txt"; then
  fail "stale-hold: stale hold.txt reused"
else
  pass
fi
check "stale-hold: run.sh did not write hold.txt" grep -q "failed unexpectedly (exit 1)" "$GATE_CASE_DIR/upg/hold.txt"

# ------------------------------------------------------------------------------
# 3. run.sh `gate --plan` block: timeout -> HOLD, plan output kept for the gate
# ------------------------------------------------------------------------------
plan_block="$(awk '/^GATE_NEEDED=false$/ { on = 1 } on { print } on && /^fi$/ { exit }' "$RUN_SH")"
if ! printf '%s\n' "$plan_block" | grep -q 'timeout --kill-after=30 600 oc-upgrade gate --plan'; then
  fail "run.sh: gate --plan is not wrapped in 'timeout --kill-after=30 600'"
fi
mkdir -p "$T/plan/bin"
{
  cat <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
UPG_DIR="$1"
OPENCLAW_RUNTIME_VERSION="2026.9.9"
STATE_HOLD=false
STATE_HOLD_REASON=""
STATE_NEWER=false
SHUTTING_DOWN=false
GATE_PID=""
runtime_at_least() { return 0; }
EOF
  extract_function early_stop
  echo 'trap early_stop INT TERM'
  extract_function enter_hold
  # the real 600 s / 30 s budget, shortened for the test (PLAN_TIMEOUT, default 1 s)
  printf '%s\n' "$plan_block" | sed 's/timeout --kill-after=30 600 /timeout --kill-after=1 "${PLAN_TIMEOUT:-1}" /'
  echo 'echo "RESULT STATE_HOLD=${STATE_HOLD} GATE_NEEDED=${GATE_NEEDED} PLAN_OUT=${GATE_PLAN_OUT}"'
} > "$T/plan/runner.sh"
cat > "$T/plan/bin/oc-upgrade" <<'EOF'
#!/usr/bin/env bash
if [ "${FAKE_IGNORE_TERM:-0}" = "1" ]; then trap '' TERM; fi
end=$((SECONDS + ${FAKE_SLEEP:-0}))
while [ "$SECONDS" -lt "$end" ]; do sleep 0.1; done
echo "[gate] plan: fake $* -> gate run"
exit "${FAKE_RC:-0}"
EOF
chmod +x "$T/plan/bin/oc-upgrade"

plan_case() {  # plan_case NAME EXPECT_LOG_SUBSTRING [VAR=VALUE ...]
  local name="$1" expect="$2"
  shift 2
  local d="$T/plan/$name"
  rm -rf "$d"
  mkdir -p "$d/upg"
  env PATH="$T/plan/bin:$PATH" "$@" bash "$T/plan/runner.sh" "$d/upg" > "$d/log" 2>&1 || true
  if grep -qF -- "$expect" "$d/log"; then
    pass
  else
    fail "plan[$name]: log lacks '$expect':"
    sed 's/^/    | /' "$d/log" >&2
  fi
  PLAN_CASE_DIR="$d"
}
plan_case timeout "planning timed out" FAKE_SLEEP=5
check "plan timeout: no HOLD" grep -q "RESULT STATE_HOLD=true GATE_NEEDED=false" "$PLAN_CASE_DIR/log"
check "plan timeout: hold.txt" grep -q "planning timed out" "$PLAN_CASE_DIR/upg/hold.txt"
plan_case timeout-kill "planning timed out" FAKE_SLEEP=5 FAKE_IGNORE_TERM=1
plan_case gate-needed "RESULT STATE_HOLD=false GATE_NEEDED=true PLAN_OUT=[gate] plan: fake gate --plan -> gate run" \
  FAKE_RC=10
check "plan 10: plan line not printed exactly once" [ "$(grep -c '^\[gate\] plan:' "$PLAN_CASE_DIR/log")" -eq 1 ]
plan_case no-gate "RESULT STATE_HOLD=false GATE_NEEDED=false PLAN_OUT=" FAKE_RC=0
# A stop during a slow plan is honoured at once (PID 1 must not sit in a foreground command).
d="$T/plan/term"; rm -rf "$d"; mkdir -p "$d/upg"
env PATH="$T/plan/bin:$PATH" FAKE_SLEEP=30 PLAN_TIMEOUT=60 bash "$T/plan/runner.sh" "$d/upg" > "$d/log" 2>&1 &
runner=$!
sleep 1
start=$SECONDS
kill -TERM "$runner"
wait "$runner" 2>/dev/null || true
check "plan TERM: runner exits within 5 s" [ $((SECONDS - start)) -le 5 ]
check "plan TERM: stop reported" grep -q "Stop requested during migration planning" "$d/log"
check "plan TERM: TERM forwarded to the planner" grep -q "forwarding SIGTERM" "$d/log"
check "plan TERM: no HOLD" bash -c '! grep -q "RESULT STATE_HOLD=true" "$1"' _ "$d/log"

# ------------------------------------------------------------------------------
# 4. run.sh shutdown(): one WARN after 60 s, SIGKILL at 270 s (sleep sped up)
# ------------------------------------------------------------------------------
if [ -z "$(extract_function shutdown)" ]; then
  fail "run.sh has no top-level function shutdown()"
fi
mkdir -p "$T/stop"
{
  cat <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
HEALTH_PID=""
NGINX_PID=""
TTYD_PID=""
CLEAN_LOCKS_ON_EXIT=false
STATE_HOLD=false
SHUTTING_DOWN=false
find_gateway_daemon_pid() { return 1; }
stop_gw_relay() { :; }
cleanup_session_locks() { :; }
if [ "${STUBBORN:-0}" = "1" ]; then
  bash -c 'trap "" TERM; while :; do sleep 0.05; done' &
else
  bash -c 'trap "exit 0" TERM; while :; do sleep 0.05; done' &
fi
GW_PID=$!
sleep 0.2
EOF
  extract_function shutdown | sed 's/^\([[:space:]]*\)sleep 1$/\1sleep 0.01/'
  echo 'shutdown'
  echo 'echo "RESULT stopped"'
} > "$T/stop/runner.sh"
env STUBBORN=1 bash "$T/stop/runner.sh" > "$T/stop/stubborn.log" 2>&1 || true
check "shutdown: 60 s warning missing" \
  grep -qxF "WARN: gateway still stopping after 60 s (OpenClaw 2026.9+ waits for plugin cleanup; up to 270 s)" "$T/stop/stubborn.log"
check "shutdown: 60 s warning not printed exactly once" \
  [ "$(grep -c 'still stopping after 60 s' "$T/stop/stubborn.log")" -eq 1 ]
check "shutdown: no SIGKILL at 270 s" grep -q "did not stop within 270 s; sending SIGKILL" "$T/stop/stubborn.log"
check "shutdown: stubborn run did not finish" grep -q "RESULT stopped" "$T/stop/stubborn.log"
env STUBBORN=0 bash "$T/stop/runner.sh" > "$T/stop/quick.log" 2>&1 || true
check "shutdown: quick stop warned" bash -c "! grep -q 'still stopping' '$T/stop/quick.log'"
check "shutdown: quick stop did not finish" grep -q "RESULT stopped" "$T/stop/quick.log"

# ------------------------------------------------------------------------------
# 5. run.sh main loop: a stop request during the crash-restart window (daemon
#    detection, backoff) never starts another gateway, and the loop leaves at
#    once (sleeps are `sleep & wait`). Sleeps are scaled down 10x.
# ------------------------------------------------------------------------------
main_loop="$(awk '/^while true; do$/ { on = 1 } on { print } on && /^done$/ { exit }' "$RUN_SH")"
if [ -z "$main_loop" ]; then
  fail "run.sh has no top-level 'while true; do ... done' main loop"
fi
mkdir -p "$T/loop"
{
  cat <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
sleep() { command sleep "$(awk -v s="$1" 'BEGIN { printf "%.3f", s / 10 }')"; }
ss() { return 1; }
STATE_HOLD=false SHUTTING_DOWN=false GW_IS_CHILD=true GW_FAIL_STREAK="${START_STREAK:-0}"
GW_CRASH_LOOP_HOLD_AFTER=10 GATEWAY_MODE=local GATEWAY_INTERNAL_PORT=59999 OPENCLAW_RUNTIME_VERSION=2026.9.9
HEALTH_PID="" NGINX_PID="" TTYD_PID="" GW_RELAY_PID="" CLEAN_LOCKS_ON_EXIT=false UPG_DIR="$1"
runtime_at_least() { return 0; }
runtime_integrity_problem() { :; }
find_gateway_daemon_pid() { return 1; }
stop_gw_relay() { :; }
start_gw_relay() { :; }
cleanup_session_locks() { :; }
STARTS=0
start_openclaw_runtime() {
  STARTS=$((STARTS + 1))
  echo "START #${STARTS} SHUTTING_DOWN=${SHUTTING_DOWN}"
  ( command sleep 0.3; exit 1 ) &
  GW_PID=$!
}
EOF
  extract_function shutdown
  echo 'trap shutdown INT TERM'
  echo 'start_openclaw_runtime'
  printf '%s\n' "$main_loop"
  echo 'echo "RESULT starts=${STARTS}"'
} > "$T/loop/runner.sh"

# loop_case NAME TERM_AFTER_SECONDS START_STREAK: TERM at the given time; checks
# that no gateway starts after the stop and that the loop leaves within 2 s.
loop_case() {
  local name="$1" after="$2" streak="$3" pid t0 t1 ms
  local d="$T/loop/$name"
  mkdir -p "$d"
  START_STREAK="$streak" bash "$T/loop/runner.sh" "$d" > "$d/log" 2>&1 &
  pid=$!
  sleep "$after"
  t0="$(date +%s%N)"
  kill -TERM "$pid" 2>/dev/null || true
  wait "$pid" || true
  t1="$(date +%s%N)"
  ms=$(( (t1 - t0) / 1000000 ))
  if grep -q "START #[0-9]* SHUTTING_DOWN=true" "$d/log" || ! grep -q "^RESULT starts=1$" "$d/log"; then
    fail "loop[$name]: a gateway was started after the stop request:"
    sed 's/^/    | /' "$d/log" >&2
  else
    pass
  fi
  if [ "$ms" -lt 2000 ]; then pass; else fail "loop[$name]: the loop took ${ms} ms to leave after TERM"; fi
}
# gateway exits at 0.3 s; detection 0.3-2.3 s; TERM during the detection retries
loop_case detection 1 0
# streak 5 -> backoff 60 s (6 s scaled) from about 2.3 s; TERM during the backoff
loop_case backoff 4 5
# control: without a stop request the loop does restart the gateway
d="$T/loop/control"
mkdir -p "$d"
START_STREAK=0 bash "$T/loop/runner.sh" "$d" > "$d/log" 2>&1 &
pid=$!
sleep 4
kill -TERM "$pid" 2>/dev/null || true
wait "$pid" || true
check "loop[control]: the gateway was not restarted" grep -q "^START #2 SHUTTING_DOWN=false$" "$d/log"

# ------------------------------------------------------------------------------
# 6. run.sh: a stop request during startup skips the 7.x pre-upgrade backup (the
#    Supervisor would kill it mid-way). The rehearsal export is gone: a request an
#    earlier add-on version left (oc-upgrade export) is removed, never served.
# ------------------------------------------------------------------------------
backup_line="$(grep -m1 'then require_upgrade_backup; fi$' "$RUN_SH" || true)"
if [ -z "$backup_line" ]; then
  fail "run.sh: require_upgrade_backup call site not found"
fi
{
  echo 'runtime_at_least() { return 1; }'
  echo 'require_upgrade_backup() { echo BACKUP; }'
  printf '%s\n' "$backup_line"
} > "$T/startup-guards.sh"
check "startup: backup ran after a stop request" \
  [ -z "$(bash -c "set -eu; SHUTTING_DOWN=true; . '$T/startup-guards.sh'")" ]
check "startup: backup skipped without a stop request" \
  [ "$(bash -c "set -eu; SHUTTING_DOWN=false; . '$T/startup-guards.sh'" | tr '\n' ' ')" = "BACKUP " ]

# No export code is left in run.sh: no process_export_request, no export_write
# helper, no `oc-upgrade export-write` call, no "Rehearsal export ready" report.
if grep -nE 'process_export_request|export_write|export-write|Rehearsal export ready' "$RUN_SH" >&2; then
  fail "run.sh still has rehearsal export code (lines above)"
else
  pass
fi
# The one line that is left removes the request, at top level, once UPG_DIR is set
# (set -u: PID 1 would exit on an unset UPG_DIR).
xreq_line="$(grep -nxF 'rm -f "${UPG_DIR}/export-request" 2>/dev/null || true' "$RUN_SH" || true)"
upg_dir_line="$(grep -nm1 '^UPG_DIR=' "$RUN_SH" | cut -d: -f1)"
if [ "$(printf '%s' "$xreq_line" | grep -c .)" -ne 1 ]; then
  fail "run.sh: not exactly one top-level 'rm -f \"\${UPG_DIR}/export-request\" 2>/dev/null || true': $xreq_line"
else
  check "run.sh: the export request is removed (line ${xreq_line%%:*}) before UPG_DIR is set (line ${upg_dir_line:-missing})" \
    [ "${xreq_line%%:*}" -gt "${upg_dir_line:-999999}" ]
  {
    echo 'set -euo pipefail'
    echo 'UPG_DIR="$1"'
    printf '%s\n' "${xreq_line#*:}"
    echo 'echo "RESULT ok"'
  } > "$T/export-request.sh"
  mkdir -p "$T/xreq"
  : > "$T/xreq/export-request"
  got="$(bash "$T/export-request.sh" "$T/xreq" 2>&1)"
  check "startup: an export request of an earlier version was not removed ($got)" \
    bash -c '[ "$1" = "RESULT ok" ] && [ ! -e "$2" ]' _ "$got" "$T/xreq/export-request"
  got="$(bash "$T/export-request.sh" "$T/xreq" 2>&1)"
  check "startup: no export request (the usual start) stopped run.sh: $got" [ "$got" = "RESULT ok" ]
  got="$(bash "$T/export-request.sh" "$T/xreq-missing" 2>&1)"
  check "startup: a missing upgrade directory stopped run.sh: $got" [ "$got" = "RESULT ok" ]
  mkdir -p "$T/xreq-dir/export-request"
  got="$(bash "$T/export-request.sh" "$T/xreq-dir" 2>&1)"
  check "startup: a directory named export-request stopped run.sh (set -e): $got" [ "$got" = "RESULT ok" ]
fi

# A failed `openclaw --version` probe falls back to the image's pinned version, so it can never
# look like a pre-2026.8 runtime (which would skip the gate and write the plaintext 2026.7 archive).
{
  echo 'set -euo pipefail'
  sed -n '/^get_openclaw_version() {/,/^export OPENCLAW_RUNTIME_VERSION$/p' "$RUN_SH" |
    sed "s#/usr/local/libexec/oc-addon/openclaw-pinned-version#\$PINNED#"
  echo 'echo "RESULT ${OPENCLAW_RUNTIME_VERSION:-<empty>}"'
} > "$T/runtime-version.sh"
mkdir -p "$T/rv-bin"
printf '#!/bin/sh\nexit 1\n' > "$T/rv-bin/openclaw"; chmod +x "$T/rv-bin/openclaw"
printf '2026.10.4\n' > "$T/rv-pinned"
got="$(PATH="$T/rv-bin:$PATH" PINNED="$T/rv-pinned" bash "$T/runtime-version.sh" 2>&1)"
check "startup: a failed version probe did not fall back to the pinned version: $got" [ "$got" = "RESULT 2026.10.4" ]
printf 'garbage\n' > "$T/rv-pinned"
got="$(PATH="$T/rv-bin:$PATH" PINNED="$T/rv-pinned" bash "$T/runtime-version.sh" 2>&1)"
check "startup: a garbage pinned version was used or stopped run.sh: $got" [ "$got" = "RESULT <empty>" ]
printf '#!/bin/sh\necho "OpenClaw 2026.10.4 (383c124)"\n' > "$T/rv-bin/openclaw"
printf '2026.9.9\n' > "$T/rv-pinned"
got="$(PATH="$T/rv-bin:$PATH" PINNED="$T/rv-pinned" bash "$T/runtime-version.sh" 2>&1)"
check "startup: a working version probe was overridden by the pinned version: $got" [ "$got" = "RESULT 2026.10.4" ]

# The Brave plugin version comes from the image record, else from the runtime version; never from a
# hard-coded release (that would pin a plugin built for another OpenClaw), and a malformed record is ignored.
{
  echo 'set -euo pipefail'
  sed -n '/^BRAVE_PLUGIN_VERSION="\$(head -n 1/,/^fi$/p' "$RUN_SH" |
    sed "s#/usr/local/libexec/oc-addon/brave-plugin-version#\$BRAVE_REC#"
  echo 'echo "RESULT ${BRAVE_PLUGIN_VERSION:-<empty>}"'
} > "$T/brave-version.sh"
printf '2026.10.10\n' > "$T/brave-rec"
got="$(BRAVE_REC="$T/brave-rec" OPENCLAW_RUNTIME_VERSION=2026.10.4 bash "$T/brave-version.sh" 2>&1)"
check "startup: the recorded Brave plugin version was not used: $got" [ "$got" = "RESULT 2026.10.10" ]
got="$(BRAVE_REC="$T/brave-missing" OPENCLAW_RUNTIME_VERSION=2026.10.10 bash "$T/brave-version.sh" 2>&1)"
check "startup: without a record the Brave version did not follow the runtime: $got" [ "$got" = "RESULT 2026.10.10" ]
got="$(BRAVE_REC="$T/brave-missing" OPENCLAW_RUNTIME_VERSION= bash "$T/brave-version.sh" 2>&1)"
check "startup: an unknown runtime got a hard-coded Brave version: $got" [ "$got" = "RESULT <empty>" ]
printf '../../x\n' > "$T/brave-rec"
got="$(BRAVE_REC="$T/brave-rec" OPENCLAW_RUNTIME_VERSION=2026.10.10 bash "$T/brave-version.sh" 2>&1)"
check "startup: a malformed Brave record was used: $got" [ "$got" = "RESULT 2026.10.10" ]
{
  echo 'set -euo pipefail'
  echo 'openclaw() { echo "UNEXPECTED openclaw $*"; }'
  echo 'runtime_at_least() { return 0; }'
  extract_function ensure_brave_plugin
  echo 'BRAVE_PLUGIN_VERSION=""'
  echo 'ensure_brave_plugin'
  echo 'echo "RESULT rc=$?"'
} > "$T/brave-skip.sh"
got="$(bash "$T/brave-skip.sh" 2>&1)"
check "startup: ensure_brave_plugin ran openclaw or failed without a version: $got" \
  [ "$got" = "$(printf '%s\n%s' 'WARN: Brave web-search plugin not ensured: the OpenClaw version is unknown (non-fatal).' 'RESULT rc=0')" ]

# full5: the enabled official plugins follow the OpenClaw version (oc-upgrade plugins-sync), after Brave, in the
# branch that never runs during a HOLD, once per version (marker), with the same validated runtime version.
mkdir -p "$T/cohort-bin" "$T/cohort-state"
cat > "$T/cohort-bin/oc-upgrade" <<'EOF'
#!/bin/sh
echo "CALLED $*" >> "$COHORT_LOG"
exit "${COHORT_RC:-0}"
EOF
chmod +x "$T/cohort-bin/oc-upgrade"
{
  echo 'set -euo pipefail'
  extract_function runtime_at_least
  extract_function ensure_official_plugin_cohort | sed "s#/config/.openclaw/.plugin_cohort_#\$COHORT_STATE/.plugin_cohort_#"
  echo 'ensure_official_plugin_cohort'
  echo 'echo "RESULT rc=$?"'
} > "$T/cohort.sh"
cohort() {  # $1 = runtime version, $2 = rc of the fake oc-upgrade; sets got and calls
  : > "$T/cohort.log"
  got="$(PATH="$T/cohort-bin:$PATH" COHORT_LOG="$T/cohort.log" COHORT_RC="$2" COHORT_STATE="$T/cohort-state" \
           OPENCLAW_RUNTIME_VERSION="$1" bash "$T/cohort.sh" 2>&1)"
  calls="$(cat "$T/cohort.log")"
}
cohort 2026.10.10 0
check "startup: the official plugin step did not run plugins-sync once: $calls / $got" \
  bash -c '[ "$1" = "CALLED plugins-sync" ] && [ "$2" = "RESULT rc=0" ]' _ "$calls" "$got"
cohort 2026.10.10 1
check "startup: a failed plugins-sync stopped startup or was silent: $got" \
  bash -c '[ "$1" = "CALLED plugins-sync" ] && [[ "$2" == *"WARN: Official plugin update step failed"*"RESULT rc=0" ]]' \
  _ "$calls" "$got"
: > "$T/cohort-state/.plugin_cohort_2026.10.10"
cohort 2026.10.10 0
check "startup: the official plugin step ran again for a version it already did: $calls" \
  bash -c '[ -z "$1" ] && [ "$2" = "RESULT rc=0" ]' _ "$calls" "$got"
cohort 2026.11.1 0
check "startup: a new OpenClaw version did not sync the plugins again: $calls" [ "$calls" = "CALLED plugins-sync" ]
cohort "" 0
check "startup: an unknown OpenClaw version ran plugins-sync or failed: $calls / $got" \
  bash -c '[ -z "$1" ] && [ "$2" = "$(printf "%s\n%s" "WARN: Official plugins not updated: the OpenClaw version is unknown (non-fatal)." "RESULT rc=0")" ]' \
  _ "$calls" "$got"
cohort 2026.7.35 0
check "startup: a 2026.7 runtime ran plugins-sync: $calls" bash -c '[ -z "$1" ] && [ "$2" = "RESULT rc=0" ]' _ "$calls" "$got"
# placement: right after the Brave step, inside the branch STATE_HOLD skips
cohort_lines="$(awk '
  /^if \[ "\$STATE_HOLD" = "true" \]; then$/ && !branch { hold = NR }
  /^elif \[ -f "\$OPENCLAW_CONFIG_PATH" \]; then$/ && hold { branch = NR }
  /^  ensure_brave_plugin \|\| true$/ && branch { brave = NR }
  /^  ensure_official_plugin_cohort \|\| true$/ && branch { cohort = NR }
  END { print hold, branch, brave, cohort }' "$RUN_SH")"
read -r c_hold c_branch c_brave c_cohort <<<"$cohort_lines"
check "startup: ensure_official_plugin_cohort is not called right after ensure_brave_plugin in the non-HOLD branch ($cohort_lines)" \
  bash -c '[ -n "$4" ] && [ "$1" -lt "$2" ] && [ "$2" -lt "$3" ] && [ "$3" -lt "$4" ] && [ $(( $4 - $3 )) -le 3 ]' \
  _ "${c_hold:-0}" "${c_branch:-0}" "${c_brave:-0}" "${c_cohort:-}"
check "startup: ensure_official_plugin_cohort is called more than once" \
  [ "$(grep -c '^[[:space:]]*ensure_official_plugin_cohort || true$' "$RUN_SH")" -eq 1 ]
got="$(PATH="$T/cohort-bin:$PATH" COHORT_LOG="$T/cohort.log" COHORT_STATE="$T/cohort-state" SHUTTING_DOWN=true \
         OPENCLAW_RUNTIME_VERSION=2026.11.1 bash -c ': > "$COHORT_LOG"; bash "$1"' _ "$T/cohort.sh" 2>&1)"
check "startup: the official plugin step started although a stop was requested: $(cat "$T/cohort.log") / $got" \
  bash -c '[ ! -s "$1" ] && [ "$2" = "RESULT rc=0" ]' _ "$T/cohort.log" "$got"
# A stop request during a slow step: the real shutdown trap forwards SIGTERM through the real `timeout` (bash defers
# a trap while a foreground command runs, and the step may take up to 1200 s, longer than the Supervisor's 300 s).
mkdir -p "$T/cohort-slow-bin"
cat > "$T/cohort-slow-bin/oc-upgrade" <<'EOF'
#!/usr/bin/env bash
trap 'echo TERM >> "$COHORT_LOG"; exit 0' TERM
echo "CALLED $*" >> "$COHORT_LOG"
for _ in $(seq 1 600); do sleep 0.1; done
exit 0
EOF
chmod +x "$T/cohort-slow-bin/oc-upgrade"
{
  cat <<'EOF'
set -euo pipefail
HEALTH_PID=""; NGINX_PID=""; TTYD_PID=""; GW_PID=""; CLEANUP_PID=""
CLEAN_LOCKS_ON_EXIT=false; STATE_HOLD=false; SHUTTING_DOWN=false
find_gateway_daemon_pid() { return 1; }
stop_gw_relay() { :; }
cleanup_session_locks() { :; }
EOF
  extract_function runtime_at_least
  grep -x 'PLUGINS_PID=""' "$RUN_SH"
  extract_function ensure_official_plugin_cohort | sed "s#/config/.openclaw/.plugin_cohort_#\$COHORT_STATE/.plugin_cohort_#"
  extract_function shutdown
  echo 'trap shutdown INT TERM'
  echo 'ensure_official_plugin_cohort'
  echo 'echo "RESULT rc=$? SHUTTING_DOWN=$SHUTTING_DOWN"'
} > "$T/cohort-stop.sh"
: > "$T/cohort.log"
PATH="$T/cohort-slow-bin:$PATH" COHORT_LOG="$T/cohort.log" COHORT_STATE="$T/cohort-state" \
  OPENCLAW_RUNTIME_VERSION=2026.11.2 bash "$T/cohort-stop.sh" > "$T/cohort-stop.log" 2>&1 &
runner=$!
for _ in $(seq 1 100); do grep -q CALLED "$T/cohort.log" && break; sleep 0.05; done
start=$SECONDS
kill -TERM "$runner"
wait "$runner" 2>/dev/null || true
check "startup: a stop during the official plugin step waited for it ($((SECONDS - start)) s)" \
  [ $((SECONDS - start)) -le 5 ]
check "startup: the official plugin step did not get the forwarded SIGTERM: $(cat "$T/cohort.log")" \
  grep -qx TERM "$T/cohort.log"
check "startup: a stop during the official plugin step was not reported: $(cat "$T/cohort-stop.log")" \
  bash -c 'grep -qx "INFO: Stop requested during the official plugin update step." "$1" &&
           grep -qx "RESULT rc=0 SHUTTING_DOWN=true" "$1" && ! grep -q "WARN" "$1"' _ "$T/cohort-stop.log"

# known_bug DESCRIPTION COMMAND...: asserts the correct behaviour, but the
# current run.sh is known to fail it. A failure is a KNOWN-BUG skip (not counted
# as FAIL); a pass means the bug was fixed and the marker can be removed.
KNOWN_BUGS=0
known_bug() {
  local desc="$1"
  shift
  if "$@"; then
    pass
    echo "NOTE: KNOWN-BUG check now passes (remove its marker): $desc" >&2
  else
    KNOWN_BUGS=$((KNOWN_BUGS + 1))
    echo "KNOWN-BUG (skipped): $desc" >&2
  fi
}

# ------------------------------------------------------------------------------
# 7. run.sh shutdown(): the cleanup loop gets SIGKILL only while
#    `kill -0` still succeeds (a reaped PID may have been reused); kill is a stub.
# ------------------------------------------------------------------------------
SC="$T/stop-cleanup"
mkdir -p "$SC"
if ! extract_function shutdown | grep -q 'kill -KILL "${CLEANUP_PID}"'; then
  fail "run.sh shutdown() no longer sends SIGKILL to the cleanup loop"
fi
{
  cat <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
HEALTH_PID=""
NGINX_PID=""
TTYD_PID=""
GW_PID=""
CLEAN_LOCKS_ON_EXIT=false
STATE_HOLD=false
SHUTTING_DOWN=false
CLEANUP_PID="${TEST_CLEANUP_PID-}"
ALIVE_LEFT="${ALIVE_CHECKS:-0}"
find_gateway_daemon_pid() { return 1; }
stop_gw_relay() { :; }
cleanup_session_locks() { :; }
# Never signals anything: `kill -0` succeeds ALIVE_CHECKS times, then fails.
kill() {
  if [ "$1" = "-0" ]; then
    if [ "$ALIVE_LEFT" -gt 0 ]; then
      ALIVE_LEFT=$((ALIVE_LEFT - 1))
      echo "$* alive" >> "$KILL_LOG"
      return 0
    fi
    echo "$* gone" >> "$KILL_LOG"
    return 1
  fi
  echo "$*" >> "$KILL_LOG"
  return 0
}
EOF
  extract_function shutdown | sed 's/^\([[:space:]]*\)sleep 1$/\1sleep 0.01/'
  echo 'shutdown'
  echo 'echo "RESULT CLEANUP_PID=[${CLEANUP_PID}]"'
} > "$SC/runner.sh"

# stop_case NAME ALIVE_CHECKS [CLEANUP_PID]: sets SC_KILLS (one line per kill call)
stop_case() {
  local name="$1" alive="$2" pid="${3-999999}"
  local d="$SC/$name"
  mkdir -p "$d"
  : > "$d/kills"
  env TEST_CLEANUP_PID="$pid" ALIVE_CHECKS="$alive" KILL_LOG="$d/kills" \
    bash "$SC/runner.sh" > "$d/log" 2>&1 || true
  SC_KILLS="$d/kills"
  check "shutdown[$name]: runner did not finish or CLEANUP_PID not cleared: $(tail -n 1 "$d/log")" \
    grep -qxF "RESULT CLEANUP_PID=[]" "$d/log"
  # every SIGKILL directly follows a successful `kill -0` of the same PID
  if awk '/^-KILL / { if (prev != "-0 " $2 " alive") bad = 1 } { prev = $0 } END { exit bad }' "$d/kills"; then
    pass
  else
    fail "shutdown[$name]: SIGKILL without a successful kill -0 right before it: $(tr '\n' ',' < "$d/kills")"
  fi
}
sc_count() { grep -c -- "^$1 " "$SC_KILLS"; }
# already gone (gate_cleanup_hours 0 used to exit at once): neither TERM nor KILL
stop_case gone 0
check "shutdown[gone]: TERM sent to a PID that is gone" [ "$(sc_count -TERM)" -eq 0 ]
check "shutdown[gone]: KILL sent to a PID that is gone" [ "$(sc_count -KILL)" -eq 0 ]
# stops on TERM before the first poll
stop_case quick 1
check "shutdown[quick]: TERM not sent once" [ "$(sc_count -TERM)" -eq 1 ]
check "shutdown[quick]: KILL sent after the loop stopped" [ "$(sc_count -KILL)" -eq 0 ]
# stops after a few polls
stop_case polls 4
check "shutdown[polls]: TERM not sent once" [ "$(sc_count -TERM)" -eq 1 ]
check "shutdown[polls]: KILL sent after the loop stopped" [ "$(sc_count -KILL)" -eq 0 ]
# stops right after the last poll of the 10 s budget: the old unconditional KILL case
stop_case last-moment 11
check "shutdown[last-moment]: the 10 s poll budget was not used" [ "$(grep -c '^-0 999999 alive$' "$SC_KILLS")" -eq 11 ]
check "shutdown[last-moment]: KILL sent although kill -0 failed" [ "$(sc_count -KILL)" -eq 0 ]
# never stops: exactly one KILL, as the last call
stop_case stubborn 1000
check "shutdown[stubborn]: KILL not sent exactly once" [ "$(sc_count -KILL)" -eq 1 ]
check "shutdown[stubborn]: KILL is not the last kill call" [ "$(tail -n 1 "$SC_KILLS")" = "-KILL 999999" ]
# no cleanup loop started (no oc-upgrade): no kill call at all
stop_case none 1000 ""
check "shutdown[none]: kill called without a cleanup PID: $(tr '\n' ',' < "$SC_KILLS")" [ ! -s "$SC_KILLS" ]

if [ "$KNOWN_BUGS" -gt 0 ]; then
  echo "known bugs (skipped, see KNOWN-BUG lines): $KNOWN_BUGS"
fi
echo "wrapper: $WRAPPER_PASS passed, $WRAPPER_FAIL failed; total: $PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]
