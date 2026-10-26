"""Print assistant text / thinking / tool calls in order: python transcript.py NAME"""
import json, sys
name = sys.argv[1]
for l in open(f"logs/{name}.claude.jsonl", encoding="utf-8"):
    if not l.strip():
        continue
    e = json.loads(l)
    if e.get("type") == "assistant":
        for c in e["message"]["content"]:
            if c["type"] == "text":
                print("TEXT:", c["text"])
            elif c["type"] == "thinking":
                print("THINK:", c.get("thinking", "")[:3000])
            elif c["type"] == "tool_use":
                inp = {k: v for k, v in c["input"].items() if k != "player_token"}
                print("CALL:", c["name"].split("__")[-1], json.dumps(inp))
    elif e.get("type") == "user":
        cont = e["message"]["content"]
        if isinstance(cont, list):
            for c in cont:
                if c.get("type") == "tool_result":
                    s = c["content"] if isinstance(c["content"], str) else json.dumps(c["content"])
                    try:
                        d = json.loads(json.loads(s)[0]["text"]) if s.startswith("[") else json.loads(s)
                        print("  RES:", {k: d.get(k) for k in ("accepted", "error", "wait_status", "last_resolved_round", "next_action", "totals", "round_points")})
                    except Exception:
                        print("  RES(raw):", s[:200])
