import json, sys, engine as E
name, seed, rounds = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
S=[json.loads(l) for l in open(f"logs/{name}.jsonl",encoding="utf-8")]
res=[r for r in S if r["kind"]=="round_resolved"]
g=E.Game(seed, rounds)
def mv(d):
    m,_=E.normalize(d["action"], d.get("cell"), d.get("mirror")); return m
for r in res:
    rec=g.resolve(mv(r["red"]), mv(r["blue"]))
    assert rec["gained"]==r["gained"], r["round"]
    rec["seconds"]=r["seconds"]
out={"game":"prism_garden_asymlock","tag":name,"seed":seed,"max_rounds":rounds,"incomplete":True,
     "note":"claude -p stopped after round %d by an account usage limit (API 429); rebuilt from server log"%len(res),
     "players":{"red":"llm (MCP client)","blue":"practice bot greedy"},
     "initial_board":g.initial_board,"initial_light":E.light_rows(E.init_board(seed)),
     "rounds":g.history,"final":dict(g.total),"winner":None}
json.dump(out, open(f"records/{name}_partial.json","w",encoding="utf-8"), ensure_ascii=False, indent=1)
print("ok", out["final"], len(res))
