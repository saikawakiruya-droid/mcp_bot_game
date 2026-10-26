"""Summarize one run: python analyze.py NAME"""
import json, sys, collections
name = sys.argv[1]
rec = json.load(open(f"logs/{name}.match.json", encoding="utf-8"))
ev = [json.loads(l) for l in open(f"logs/{name}.claude.jsonl", encoding="utf-8") if l.strip()]

calls = collections.Counter(t["tool"] for t in rec["tool_calls"])
print("tool calls (server):", dict(calls), "total", sum(calls.values()))
print("illegal:", rec["illegal_actions"])
print("totals:", rec["totals"], rec["result"], "match_seconds", rec["match_seconds"])
mv = collections.Counter()
for r in rec["rounds_log"]:
    y, o = r["you"], r["opponent"]
    mv[(y["ring"], y["step"])] += 1
    print(f'r{r["round"]:2d} llm=({y["ring"]},{y["step"]:+d}) bot=({o["ring"]},{o["step"]:+d}) '
          f'pts llm {r["round_points"]["you"]:3d} bot {r["round_points"]["opponent"]:3d} '
          f'tot {r["totals_after"]["you"]}-{r["totals_after"]["opponent"]} '
          f'round_s {r["round_seconds"]} think_s {r["you_think_seconds"]} timeout {r["timeout_substituted"]}')
print("llm move distribution:", dict(mv), "distinct", len(mv))
print("llm ring use:", dict(collections.Counter(r["you"]["ring"] for r in rec["rounds_log"])))
res = [e for e in ev if e.get("type") == "result"]
init = [e for e in ev if e.get("type") == "system" and e.get("subtype") == "init"]
if init:
    print("model:", init[0].get("model"))
if res:
    r = res[-1]
    print("result: is_error", r.get("is_error"), "turns", r.get("num_turns"), "duration_ms", r.get("duration_ms"),
          "cost_usd", r.get("total_cost_usd"))
    print("usage:", r.get("usage"))
    print("---- final text ----\n", r.get("result"))
# tool_use from client side
tu = [c for e in ev if e.get("type") == "assistant" for c in e["message"]["content"] if c.get("type") == "tool_use"]
print("client tool_use:", collections.Counter(c["name"] for c in tu))
errs = [c for e in ev if e.get("type") == "user" for c in (e["message"]["content"] if isinstance(e["message"]["content"], list) else []) if c.get("type") == "tool_result" and c.get("is_error")]
print("tool_result errors:", len(errs), [str(c.get("content"))[:200] for c in errs])
