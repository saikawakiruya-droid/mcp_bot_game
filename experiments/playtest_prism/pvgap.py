import json, engine as E
for n,seed,R in (("A1",1001,8),("B1",1001,8),("A2",1002,15),("B2",1002,15)):
    S=[json.loads(l) for l in open(f"logs/{n}.jsonl",encoding="utf-8")]
    res=[r for r in S if r["kind"]=="round_resolved"]
    g=E.Game(seed,R); gaps=[]; nopv=0; best_of=0
    for r in res:
        mr,_=E.normalize(r["red"]["action"],r["red"].get("cell"),r["red"].get("mirror"))
        mb,_=E.normalize(r["blue"]["action"],r["blue"].get("cell"),r["blue"].get("mirror"))
        nb,_,_=E.apply(g.board,mr,("x",)); pr=E.score(nb)
        # best diff over all legal moves (opp pass) vs chosen
        best=max((lambda s:(s[0]-s[1]))(E.score(E.apply(g.board,m,("x",))[0])) for m in E.legal_moves(g.board,g.locked))
        if pr[0]-pr[1]==best: best_of+=1
        g.resolve(mr,mb)
        gaps.append((r["round"], pr, (r["gained"]["red"],r["gained"]["blue"]), best))
    print(n, "chosen move = best diff (opp pass) in", best_of, "/", len(res))
    print("  ", [(a, f"pv{p[0]}-{p[1]}", f"act{q[0]}-{q[1]}", f"bestdiff{b}") for a,p,q,b in gaps])
