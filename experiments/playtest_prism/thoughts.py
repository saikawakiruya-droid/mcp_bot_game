"""print assistant text / tool_use inputs / tool errors in order"""
import json, sys
for l in open(f"logs/{sys.argv[1]}.claude.jsonl", encoding="utf-8"):
    try: d = json.loads(l)
    except Exception: continue
    if d.get("type") == "assistant":
        for c in d["message"]["content"]:
            if c["type"] == "text": print("TEXT:", c["text"][:1500])
            elif c["type"] == "thinking": print("THINK:", (c.get("thinking") or "")[:1500])
            elif c["type"] == "tool_use":
                inp = {k: v for k, v in c["input"].items() if k not in ("player_token","match_id")}
                print("TOOL:", c["name"].split("__")[-1], inp)
    if d.get("type") == "user":
        for c in d["message"]["content"] if isinstance(d["message"]["content"], list) else []:
            if c.get("type") == "tool_result" and c.get("is_error"):
                print("TOOL_ERROR:", str(c.get("content"))[:400])
