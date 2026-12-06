# MU300 idle-power compatibility port 0.1.0. Included before mobile-data dispatch.
# Reuses this build's SIM routing, AT owner, bring-up and RF locks. No persistent settings.
POWER_HOLD=/run/mu300-power/radio-held
power_gate() {
    [ ! -e "$POWER_HOLD" ] || [ "${MU300_POWER_RESUMING:-0}" = 1 ] || {
        echo 'mu300-power holds the radio; wake it first' >&2
        return 75
    }
}
power_sim_busy() {
    [ ! -e /run/mu300/sim-switching ] && [ ! -e /run/mu300/sim-sequence ] &&
    [ ! -e /run/mu300/sim-active-unknown ] && [ ! -d /run/unisoc-data-sim-switch ]
}
power_read_cfun() {
    at 'AT+CFUN?' 4 2>/dev/null | tr -d '\r' |
        sed -n 's/^+CFUN: *\([0124]\)$/\1/p' | head -n 1
}
power_suspend_locked() {
    power_sim_busy || return 75
    [ "$(uci -q get unisoc_modem.main.dual_standby)" != 1 ] || return 75
    [ "$(uci -q get unisoc_modem.main.data_sim || echo 0)" = "$MU300_SIM_SLOT" ] || return 75
    if [ -e "$POWER_HOLD" ]; then
        [ "$(cat "$POWER_HOLD")" = "$MU300_SIM_SLOT" ] || return 75
    else
        case $(power_read_cfun) in
            0|2|4) return 0 ;;  # already off: never acquire restoration ownership
            1) ;;
            *) echo 'Cannot confirm RF state; no RF change' >&2; return 1 ;;
        esac
        mkdir -p /run/mu300-power
        # Ownership is durable in /run before sending the mutation.
        printf '%s\n' "$MU300_SIM_SLOT" > "$POWER_HOLD.new.$$" || return 1
        mv "$POWER_HOLD.new.$$" "$POWER_HOLD" || return 1
    fi
    touch /run/mu300-mobile-data-down
    at 'AT+SFUN=5' 15 >/dev/null 2>&1 || true
    case $(power_read_cfun) in 0|2) return 0 ;; esac
    echo 'RF suspend readback unconfirmed; restoration required' >&2
    return 1
}
power_suspend() {
    power_sim_busy || return 75
    # The ordinary dial holds UPLOCK then RADIOLOCK. Use the same order.
    lock_take "$UPLOCK" 8 || return 75
    trap 'lock_drop "$UPLOCK"; lock_drop "$RADIOLOCK"' EXIT
    trap 'exit 143' TERM INT
    if ! lock_take "$RADIOLOCK" 8; then lock_drop "$UPLOCK"; return 75; fi
    local rc=0
    power_suspend_locked || rc=$?
    lock_drop "$RADIOLOCK"; lock_drop "$UPLOCK"
    trap - EXIT TERM INT
    return "$rc"
}
power_resume() {
    [ -e "$POWER_HOLD" ] || return 0
    power_sim_busy || return 75
    [ "$(cat "$POWER_HOLD")" = "$MU300_SIM_SLOT" ] || return 75
    "${MU300_RADIO_ALLOWED:-/opt/mu300/bin/mu300-radio-allowed}" "$MU300_SIM_SLOT" || {
        # Respect a later explicit user RF-off policy. Do not re-enable it.
        rm -f "$POWER_HOLD"
        return 0
    }
    export MU300_POWER_RESUMING=1
    radio_on || return $?
    [ "$(power_read_cfun)" = 1 ] || return 1
    rm -f "$POWER_HOLD"
}
