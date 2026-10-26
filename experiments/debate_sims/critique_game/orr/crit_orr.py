import sys, json, time, os
os.environ['OMP_NUM_THREADS']='1'
import numpy as np
import orr
def run_pair(R, mode, A, B, seeds):
    n=0; w=l=d=d2=0; lh=lhn=0; lhall=0; diffs=[]
    for sd in seeds:
        for first in (True, False):
            args=(sd, R, mode, A, B, 10) if first else (sd, R, mode, B, A, 10)
            tr,tb,rd,lr = orr.play(args)
            if first: diff=tr-tb; rdA=rd; lrA=lr
            else: diff=tb-tr; rdA=[-x for x in rd]; lrA=-lr
            n+=1; diffs.append(diff)
            if diff>0: w+=1
            elif diff<0: l+=1
            else:
                d+=1
                if lrA==0: d2+=1
            if rdA[4]!=0 and diff!=0:
                lhn+=1
                if (rdA[4]>0)==(diff>0): lh+=1
    return dict(R=R,mode=mode,A=A,B=B,n=n,win=w/n,draw=d/n,loss=l/n,draw_after_tb=d2/n,leadhold_cond=lh/max(lhn,1),sd=float(np.std(diffs)))
if __name__=='__main__':
    ns=int(sys.argv[1]); off=int(sys.argv[2])
    seeds=range(off,off+ns)
    pairs=[('look','random'),('greedy','look'),('look','mixed'),('mixed','mixed')]
    out=[]
    for mode in ('maj','sq'):
        for A,B in pairs:
            t=time.time(); r=run_pair(4,mode,A,B,seeds); r['sec']=round(time.time()-t)
            out.append(r); print(json.dumps(r),flush=True)
            json.dump(out,open('crit_orr_out.json','w'))
