#!/bin/bash
# usage: start_server.sh NAME SEED LLM_FIRST  -> 起動して待ち受け PID を logs/NAME.pids に書く
cd "$(dirname "$0")"
NAME=$1; SEED=$2; FIRST=$3
./.venv/Scripts/python.exe server.py --port 8772 --seed $SEED --llm-first $FIRST --name $NAME > logs/$NAME.server.out 2>&1 &
LPID=$!
for i in $(seq 1 40); do PID=$(netstat -ano | grep '127.0.0.1:8772 ' | grep LISTENING | awk '{print $5}' | head -1); [ -n "$PID" ] && break; sleep 0.5; done
echo "launcher_pid=$LPID listen_pid=$PID" | tee logs/$NAME.pids
