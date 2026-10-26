import time,sys,json
from orr import *
if __name__=='__main__':
    out=[]
    pairs=[('look','random'),('greedy','look'),('look','mixed'),('mixed','mixed'),('look','look'),('solver','look'),('solver','mixed'),('solver','greedy'),('solver','solver')]
    for R,mode in [(4,'maj'),(4,'sq'),(4,'strong'),(5,'sq'),(5,'maj')]:
        for A,B in pairs:
            if 'solver' in (A,B) and R==5: continue
            t=time.time()
            r=match(R,mode,A,B,nseeds=60)
            r.update(R=R,mode=mode); out.append(r)
            print(json.dumps(r),round(time.time()-t,1),flush=True)
            json.dump(out,open('exp_out.json','w'))
