#!/bin/bash
# usage: start_server.sh NAME SEED
cd "$(dirname "$0")"
NAME=$1; SEED=$2; BD=${3:-2,6}
./.venv/Scripts/python.exe server.py --port 8773 --seed $SEED --bot-delay $BD --log logs/$NAME.jsonl --record logs/$NAME.match.json > logs/$NAME.server.out 2>&1 &
LPID=$!
for i in $(seq 1 40); do PID=$(netstat -ano | grep '127.0.0.1:8773 ' | grep LISTENING | awk '{print $5}' | head -1); [ -n "$PID" ] && break; sleep 0.5; done
echo "launcher_pid=$LPID listen_pid=$PID" | tee logs/$NAME.pids
