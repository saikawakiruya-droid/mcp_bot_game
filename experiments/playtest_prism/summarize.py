import json, statistics as st
for n in ("A1","B1","A2","B2"):
    S=[json.loads(l) for l in open(f"logs/{n}.jsonl",encoding="utf-8")]
    res=[r for r in S if r["kind"]=="round_resolved"]
    subs=[r for r in S if r["kind"]=="tool" and r["name"]=="submit_action"]
    acc=[r["after"] for r in subs if r["result"]=="accepted"]
    ill=[r for r in subs if r["result"]!="accepted"]
    pv=[r for r in S if r["kind"]=="tool" and r["name"]=="preview"]
    pverr=[r for r in pv if r.get("err") or r.get("err2")]
    their=[r for r in pv if r["args"]["their_action"]!="pass"]
    waits=[r for r in S if r["kind"]=="tool" and r["name"]=="wait_for_round"]
    tools=sum(1 for r in S if r["kind"]=="tool")
    bot_first=sum(1 for r in subs if r["result"]=="accepted" and any(b["kind"]=="bot_moved" and b["round"]==r["round"] and b["t"]<r["t"] for b in S))
    coll=[r["collision_crystal"] for r in res if r["collision_crystal"]]
    kinds={}
    for r in res: kinds[r["red"]["action"]]=kinds.get(r["red"]["action"],0)+1
    secs=[r["seconds"] for r in res]
    print(n, "rounds",len(res),"final",res[-1]["total"],"tools",tools,"per_round",round(tools/len(res),1),
      "preview",len(pv),"pv_err",len(pverr),"their_used",len(their),"illegal",len(ill),
      "wait",len(waits),"waiting",sum(w["status"]=="waiting" for w in waits),
      "llm_submit_mean",round(st.mean(acc),1),"min",min(acc),"max",max(acc),
      "round_secs_mean",round(st.mean(secs),1),"bot_first",bot_first,"coll",coll,"red_kinds",kinds,
      "rounds_won",sum(r["gained"]["red"]>r["gained"]["blue"] for r in res),"lost",sum(r["gained"]["red"]<r["gained"]["blue"] for r in res))
