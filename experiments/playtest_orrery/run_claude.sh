#!/bin/bash
# usage: run_claude.sh NAME SEED
cd "$(dirname "$0")"; NAME=$1; SEED=$2
bash start_server.sh $NAME $SEED "$3"
T0=$(date +%s)
claude -p "$(cat prompt.txt)" --mcp-config mcp.json --strict-mcp-config \
  --allowedTools "mcp__orrery__join_match,mcp__orrery__get_state,mcp__orrery__preview,mcp__orrery__submit_action,mcp__orrery__wait_for_round" \
  --disallowedTools "Bash,PowerShell,Write,Edit,NotebookEdit,Agent,Task" --setting-sources local --no-session-persistence --output-format stream-json --verbose \
  > logs/$NAME.claude.jsonl 2> logs/$NAME.claude.err
RC=$?; T1=$(date +%s)
echo "claude_rc=$RC elapsed_s=$((T1-T0))" | tee -a logs/$NAME.pids
bash stop_server.sh $NAME
