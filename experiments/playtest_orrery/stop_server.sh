#!/bin/bash
# Stops only the PIDs recorded in logs/NAME.pids. Does nothing if a value is empty or non-numeric.
cd "$(dirname "$0")"; NAME=$1
[ -z "$NAME" ] && { echo "no NAME; nothing stopped"; exit 0; }
PID=$(grep -o 'listen_pid=[0-9]*' logs/$NAME.pids | cut -d= -f2); LPID=$(grep -o 'launcher_pid=[0-9]*' logs/$NAME.pids | cut -d= -f2)
if [[ "$PID" =~ ^[0-9]+$ ]]; then taskkill //PID "$PID" //F; else echo "listen_pid empty; not stopping"; fi
if [[ "$LPID" =~ ^[0-9]+$ ]]; then kill "$LPID" 2>/dev/null; fi
sleep 1; netstat -ano | grep '127.0.0.1:8773 ' | grep LISTENING || echo "port 8773 free"
