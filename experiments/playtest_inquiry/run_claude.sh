#!/bin/bash
# usage: run_claude.sh NAME SEED LLM_FIRST
cd "$(dirname "$0")"
NAME=$1; SEED=$2; FIRST=$3
./start_server.sh $NAME $SEED $FIRST
T0=$(date +%s)
timeout 1500 claude -p "$(cat prompt.txt)" \
  --mcp-config mcp.json --strict-mcp-config \
  --allowedTools "mcp__inquiry__create_match,mcp__inquiry__wait_for_turn,mcp__inquiry__query_card,mcp__inquiry__guess_rule,mcp__inquiry__pass_turn,mcp__inquiry__submit_final_answer" \
  --setting-sources local --no-session-persistence \
  --output-format stream-json --verbose --debug-file logs/$NAME.claude_debug.log \
  > logs/$NAME.claude.jsonl 2> logs/$NAME.claude.err
RC=$?
T1=$(date +%s)
echo "claude_rc=$RC elapsed_s=$((T1-T0))" | tee -a logs/$NAME.pids
./stop_server.sh $NAME
