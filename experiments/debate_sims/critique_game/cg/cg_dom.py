import numpy as np, pickle, sys, time, os
from engine import *
rules = enum_rules(); Bt, St = to_tables(rules)
idx = {r:i for i,r in enumerate(rules)}
POOL, OPEN = pickle.load(open('pool.pkl','rb'))
NC=int(sys.argv[1]); NB=int(sys.argv[2]); K=int(sys.argv[3])
cands = [int(i) for i in OPEN[:K]]
for r in [((1,),(2,3,4)), ((2,),(3,7))]:
    if idx[r] not in cands: cands.append(idx[r])
boards=[init_board(np.random.default_rng(900+b), NC) for b in range(NB)]
M=len(rules); out=[]
for c in cands:
    res=[]
    for A0,B0 in boards:
        rep=lambda T: np.repeat(T[c:c+1],M,0)
        a,b=run(A0,B0,rep(Bt),rep(St),Bt,St)
        res.append(np.sign(a-b))
    res=np.array(res)
    loses=int((res.mean(0)<0).sum())   # opponents that beat c on majority of boards
    out.append((rules[c],loses)); print(rules[c], 'beaten_by', loses, flush=True)
pickle.dump(out,open('dom_%d.pkl'%NC,'wb'))
