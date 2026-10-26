#!/bin/bash
# usage: stop_server.sh NAME  -> logs/NAME.pids に書いた PID だけを止める
cd "$(dirname "$0")"
PID=$(grep -o 'listen_pid=[0-9]*' logs/$1.pids | cut -d= -f2)
[ -n "$PID" ] && taskkill //PID $PID //F
sleep 1; netstat -ano | grep '127.0.0.1:8772 ' | grep LISTENING || echo "port 8772 free"
