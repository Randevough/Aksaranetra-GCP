#!/bin/sh
set -eu

pid_file=${SUPERVISOR_PID_FILE:-/tmp/supervisord.pid}

while true; do
    printf 'READY\n'
    IFS= read -r header || exit 0
    len=0
    for token in $header; do
        case "$token" in
            len:*) len=${token#len:} ;;
        esac
    done
    case "$len" in ''|*[!0-9]*) len=0 ;; esac
    payload=''
    if [ "$len" -gt 0 ]; then
        payload=$(head -c "$len")
    fi

    case " $header " in
        *" eventname:PROCESS_STATE_FATAL "*)
            echo "[fatal-exit] fatal process detected (${payload}); terminating supervisord" >&2
            if [ -r "$pid_file" ]; then
                target_pid=$(tr -d ' \r\n' < "$pid_file")
                case "$target_pid" in
                    ''|*[!0-9]*) ;;
                    *) kill -TERM "$target_pid" 2>/dev/null || true ;;
                esac
            else
                kill -TERM 1 2>/dev/null || true
            fi
            printf 'RESULT 2\nOK'
            exit 0
            ;;
    esac

    printf 'RESULT 2\nOK'
done
