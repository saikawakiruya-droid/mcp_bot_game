#!/bin/bash
# usage: run.sh NAME WAIT DELAYS PROGRESS [extra server args]
set -u
cd "$(dirname "$0")"
NAME=$1; WAIT=$2; DELAYS=$3; PROG=$4; shift 4
./.venv/Scripts/python.exe server.py --port 8765 --wait $WAIT --delays $DELAYS --progress $PROG --log logs/$NAME.jsonl "$@" > logs/$NAME.server.out 2>&1 &
LPID=$!
for i in $(seq 1 30); do PID=$(netstat -ano | grep '127.0.0.1:8765 ' | grep LISTENING | awk '{print $5}' | head -1); [ -n "$PID" ] && break; sleep 0.5; done
echo "launcher_pid=$LPID listen_pid=$PID" | tee logs/$NAME.pids
T0=$(date +%s)
claude -p "あなたは対戦ボットです。MCP サーバー rps のツールだけを使って、create_match で試合を作り、じゃんけん5回戦を最後まで遊んでください。各回: submit_move で手を出し、wait_for_turn を呼ぶ。wait_for_turn が status 'waiting' を返したら、そのまま wait_for_turn を呼び直す。'resolved' なら次の回へ。finished が true になったら最終スコアと、wait_for_turn でエラーや時間切れがあったかを短く報告して終了。" \
  --mcp-config mcp.json --strict-mcp-config \
  --allowedTools "mcp__rps__create_match,mcp__rps__get_state,mcp__rps__submit_move,mcp__rps__wait_for_turn" \
  --setting-sources local --no-session-persistence \
  --output-format stream-json --verbose --debug-file logs/$NAME.claude_debug.log \
  > logs/$NAME.claude.jsonl 2> logs/$NAME.claude.err
RC=$?
T1=$(date +%s)
echo "claude_rc=$RC elapsed_s=$((T1-T0))" | tee -a logs/$NAME.pids
taskkill //PID $PID //F; taskkill //PID $LPID //F 2>/dev/null
sleep 1; netstat -ano | grep '127.0.0.1:8765 ' | grep LISTENING || echo "port free"
