#!/usr/bin/env bash
set -euo pipefail
export PATH="/usr/bin:/bin:$PATH"
cd "$(dirname "$0")"
mkdir -p ../.gpt/tests
FIXTURE="$PWD/../.gpt/tests/mobile-$$"
mkdir -p "$FIXTURE/run"
trap 'rm -f "$FIXTURE/compat.inc" "$FIXTURE/run/radio-held" "$FIXTURE/down"; rmdir "$FIXTURE/run" "$FIXTURE"' EXIT
sed -e "s|/run/mu300-power|$FIXTURE/run|g" -e "s|/run/mu300-mobile-data-down|$FIXTURE/down|g" ../reference/mobile-power.inc > "$FIXTURE/compat.inc"
. "$FIXTURE/compat.inc"
MU300_SIM_SLOT=0
MU300_RADIO_ALLOWED=true
MU300_POWER_RESUMING=0
RF=1 FAIL_OFF=0 POLICY=1 BUSY=0 DSDS=0
CALLS=
power_sim_busy() { [ "$BUSY" = 0 ]; }
power_read_cfun() { echo "$RF"; }
uci() { case "$*" in *dual_standby) echo "$DSDS";; *data_sim) echo 0;; *) return 1;; esac; }
at() { CALLS="$CALLS|$1"; [ "$FAIL_OFF" != 1 ] && RF=0; return 0; }
radio_on() { [ "$MU300_POWER_RESUMING" = 1 ]; RF=1; CALLS="$CALLS|resume"; }
echo 'CASE off/readback/resume'
power_suspend_locked
[ "$RF" = 0 ] && [ "$(cat "$POWER_HOLD")" = 0 ]
if power_gate; then echo 'gate allowed a held radio'; exit 1; fi
power_resume
[ "$RF" = 1 ] && [ ! -e "$POWER_HOLD" ]
MU300_POWER_RESUMING=0
echo 'CASE already-off does not take ownership or re-enable'
RF=0 CALLS=
power_suspend_locked
[ ! -e "$POWER_HOLD" ]
power_resume
[ "$RF" = 0 ] && [ -z "$CALLS" ]
echo 'CASE uncertain readback keeps restoration marker'
RF=1 FAIL_OFF=1
if power_suspend_locked; then echo 'unconfirmed suspend succeeded'; exit 1; fi
[ -e "$POWER_HOLD" ]
FAIL_OFF=0;power_resume
[ ! -e "$POWER_HOLD" ] && [ "$RF" = 1 ]
MU300_POWER_RESUMING=0
echo 'CASE busy SIM refuses without RF mutation'
BUSY=1 CALLS=
if power_suspend_locked; then exit 1; fi
[ -z "$CALLS" ] && [ ! -e "$POWER_HOLD" ]
BUSY=0
echo 'CASE dual standby refuses without RF mutation'
DSDS=1 CALLS=
if power_suspend_locked; then exit 1; fi
[ -z "$CALLS" ] && [ ! -e "$POWER_HOLD" ]
DSDS=0
echo 'CASE unknown CFUN refuses without RF mutation'
RF=unknown CALLS=
if power_suspend_locked; then exit 1; fi
[ -z "$CALLS" ] && [ ! -e "$POWER_HOLD" ]
echo 'CASE a later user RF-off policy wins on resume'
RF=1;power_suspend_locked
MU300_RADIO_ALLOWED=false
power_resume
[ "$RF" = 0 ] && [ ! -e "$POWER_HOLD" ]
echo '7 RF ownership/readback/permission cases passed'
