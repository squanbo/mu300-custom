#!/bin/sh
# Only control an ALREADY LOADED test module. No unload, install or radio reset.
set -eu
P=/sys/module/sipa_eth/parameters
case ${1:-status} in
    status)
        [ -r "$P/sa_gap_us" ] || { echo 'SA pacing test module is not loaded' >&2; exit 1; }
        for name in sa_gap_us sa_pace_min sa_pace_max sa_prev_max; do
            printf '%s=' "$name"; cat "$P/$name"
        done
        for stats in /sys/kernel/debug/sipa_eth/*/stats; do
            [ -r "$stats" ] || continue
            grep 'sa_' "$stats"
        done
        ;;
    on)
        [ -w "$P/sa_gap_us" ] || { echo 'SA pacing test module is not loaded or permission denied' >&2; exit 1; }
        echo 0 > "$P/sa_gap_us"
        echo 128 > "$P/sa_pace_min"
        echo 1400 > "$P/sa_pace_max"
        echo 1400 > "$P/sa_prev_max"
        echo 1000 > "$P/sa_gap_us"
        echo 'Experimental pacing enabled; radio mode was not changed'
        ;;
    off)
        [ -w "$P/sa_gap_us" ] || { echo 'SA pacing test module is not loaded or permission denied' >&2; exit 1; }
        echo 0 > "$P/sa_gap_us"
        echo 'Pacing disabled immediately; radio mode was not changed'
        ;;
    *) echo "Usage: $0 [status|on|off]" >&2; exit 2 ;;
esac
