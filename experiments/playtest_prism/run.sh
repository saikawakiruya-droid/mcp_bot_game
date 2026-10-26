#!/bin/bash
# usage: run.sh NAME PROMPTFILE ROUNDS SEED
set -u
cd "$(dirname "$0")"
NAME=$1; PF=$2; ROUNDS=$3; SEED=$4; DELAY=${5:-3,8}
./.venv/Scripts/python.exe server.py --port 8771 --rounds $ROUNDS --seed $SEED --bot-delay $DELAY --wait 25 --log logs/$NAME.jsonl --tag $NAME > logs/$NAME.server.out 2>&1 &
LPID=$!
for i in $(seq 1 30); do PID=$(netstat -ano | grep '127.0.0.1:8771 ' | grep LISTENING | awk '{print $5}' | head -1); [ -n "$PID" ] && break; sleep 0.5; done
echo "launcher_pid=$LPID listen_pid=$PID" | tee logs/$NAME.pids
T0=$(date +%s)
timeout 2400 claude -p "$(cat $PF)" \
  --mcp-config mcp.json --strict-mcp-config \
  --allowedTools "mcp__prism__create_match,mcp__prism__get_state,mcp__prism__preview,mcp__prism__submit_action,mcp__prism__wait_for_round" \
  --setting-sources local --no-session-persistence \
  --output-format stream-json --verbose --debug-file logs/$NAME.claude_debug.log \
  > logs/$NAME.claude.jsonl 2> logs/$NAME.claude.err
RC=$?
T1=$(date +%s)
echo "claude_rc=$RC elapsed_s=$((T1-T0))" | tee -a logs/$NAME.pids
if [ -n "$PID" ]; then taskkill //PID "$PID" //F; else echo "listen PID empty: nothing stopped"; fi
sleep 1; netstat -ano | grep '127.0.0.1:8771 ' | grep LISTENING || echo "port free"
