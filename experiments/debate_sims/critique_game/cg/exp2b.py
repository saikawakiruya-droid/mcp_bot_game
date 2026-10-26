import sys, time, json
import numpy as np
from exp2 import play_pair
once = sys.argv[1]=='once'; ns=int(sys.argv[2]); off=int(sys.argv[3])
pairs=[('fixed','br'),('fixed','pred'),('br','pred')]
for X,Y in pairs:
    t=time.time(); L=[play_pair((X,Y,off+s,once)) for s in range(ns)]
    w=sum(1 if o['xs']>o['ys'] else 0.5 if o['xs']==o['ys'] else 0 for o in L)/len(L)
    mm=np.mean([o['xs']-o['ys'] for o in L])
    lead=[o['lead'] for o in L if o['lead'] is not None]
    r1=[ (o['m1'][0]==o['m1'][1]) for o in L]
    print(json.dumps(dict(X=X,Y=Y,once=once,env=sys.argv[4],sets=len(L),setwinX=w,meanmargin=float(mm),lead2=float(np.mean(lead)) if lead else None,sec=round(time.time()-t))),flush=True)
