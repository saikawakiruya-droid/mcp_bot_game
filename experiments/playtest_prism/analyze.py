"""usage: analyze.py NAME  -> summary of server log + claude stream-json"""
import json, sys, glob, collections
name = sys.argv[1]
S = [json.loads(l) for l in open(f"logs/{name}.jsonl", encoding="utf-8")]
tools = collections.Counter(r["name"] for r in S if r["kind"] == "tool")
print("tool calls (server):", dict(tools), "total", sum(tools.values()))
for r in S:
    if r["kind"] == "tool" and r["name"] == "submit_action":
        print(f'{r["t"]:8} submit r{r["round"]} {r["args"]} -> {r["result"]} {r.get("err","")} after={r.get("after")}')
    if r["kind"] == "round_resolved":
        print(f'{r["t"]:8} RESOLVED r{r["round"]} red={r["red"]} blue={r["blue"]} gained={r["gained"]} total={r["total"]} secs={r["seconds"]} coll={r["collision_crystal"]}')
    if r["kind"] == "tool" and r["name"] == "preview":
        print(f'{r["t"]:8}   preview r{r["round"]} {r["args"]} err={r.get("err")} err2={r.get("err2")}')
    if r["kind"] == "tool" and r["name"] == "wait_for_round":
        print(f'{r["t"]:8}   wait known={r["known_round"]} {r["status"]} {r["waited"]}')
    if r["kind"] in ("record_written",):
        print(r)
# claude stream
for l in open(f"logs/{name}.claude.jsonl", encoding="utf-8"):
    try: d = json.loads(l)
    except Exception: continue
    if d.get("type") == "system" and d.get("subtype") == "init":
        print("model:", d.get("model"), "mcp:", d.get("mcp_servers"))
    if d.get("type") == "result":
        print("RESULT:", {k: d.get(k) for k in ("subtype","is_error","duration_ms","duration_api_ms","num_turns","total_cost_usd")})
        print("usage:", d.get("usage"))
        print("FINAL TEXT:\n", d.get("result"))
