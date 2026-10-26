import sys, json, time
import orr
if __name__=='__main__':
    ns=int(sys.argv[1]); off=int(sys.argv[2]); B=sys.argv[3]
    w=l=d=0; n=0; t=time.time()
    for sd in range(off,off+ns):
        for first in (True,False):
            args=(sd,4,'sq','solver',B,10) if first else (sd,4,'sq',B,'solver',10)
            tr,tb,rd,lr=orr.play(args)
            diff=(tr-tb) if first else (tb-tr)
            n+=1
            if diff>0:w+=1
            elif diff<0:l+=1
            else:d+=1
            print(json.dumps(dict(n=n,w=w,d=d,l=l,sec=round(time.time()-t))),flush=True)
