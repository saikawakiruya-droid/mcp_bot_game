"""Per-round check: my single-move diffs (opponent idle, as the LLM described), and the
expected value of the LLM's move against the one-round equilibrium of the bot. python quality.py NAME"""
import json, sys, engine as E
rec = json.load(open(f"logs/{sys.argv[1]}.match.json", encoding="utf-8"))
base = rec["initial_rings"]; off = [0]*4
tot_ev = tot_best = 0
for r in rec["rounds_log"]:
    alone = {}
    for (i, d) in E.MOVES:
        o = list(off); o[i] = (o[i]+d) % 12
        rp = E.round_points(E.rotate(base, o)); alone[(i, d)] = rp["red"]-rp["blue"]
    M = E.payoff_matrix(base, off, "red")
    y = E.solve_mixed([[-M[x][j] for x in range(16)] for j in range(16)])  # blue eq strategy
    x = E.solve_mixed(M)
    ev = [sum(M[a][b]*y[b] for b in range(16)) for a in range(16)]
    val = sum(x[a]*ev[a] for a in range(16))
    me = (r["you"]["ring"], r["you"]["step"]); k = E.MOVES.index(me)
    best_alone = max(alone.values()); top = [m for m, v in alone.items() if v == best_alone]
    print(f'r{r["round"]:2d} llm={me} alone={alone[me]:+d} best_alone={best_alone:+d}{top} | EV vs eq={ev[k]:+.1f} eq value={val:+.1f} best EV={max(ev):+.1f} worst EV={min(ev):+.1f} eq prob of llm move={x[k]:.2f}')
    tot_ev += ev[k]; tot_best += max(ev)
    off = r["offsets"]
print(f"sum EV of LLM moves vs bot eq: {tot_ev:+.1f} (best-response sum {tot_best:+.1f})")
