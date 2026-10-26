import numpy as np, sys, json, itertools
from multiprocessing import Pool
N=12
class Game:
    def __init__(s, seed, R=4, mode='maj', T=10):
        s.R=R; s.mode=mode; s.T=T
        rng=np.random.RandomState(seed)
        base=np.zeros((R,N),dtype=np.int8)
        for i in range(R):
            for p in range(N//2):
                c=rng.choice([1,-1,0],p=[.35,.35,.30])
                base[i,p]=c; base[i,N-1-p]=-c
        s.base=base
        s.moves=[(i,d) for i in range(R) for d in (-2,-1,1,2)]
        m=len(s.moves); s.m=m
        n=N**(R-1); s.n=n
        idx=np.arange(n)
        O=np.zeros((n,R),dtype=np.int64)
        for i in range(1,R):
            O[:,i]=(idx//N**(i-1))%N
        s.O=O
        pos=np.arange(N)
        C=np.zeros((n,R,N),dtype=np.int8)
        for i in range(R):
            C[:,i,:]=base[i][(pos[None,:]-O[:,i][:,None])%N]
        r=(C==1).sum(1); b=(C==-1).sum(1)
        if mode=='maj':
            s.sr=(r>b).sum(1).astype(np.float32); s.sb=(b>r).sum(1).astype(np.float32)
        elif mode=='margin':
            s.sr=(r-b).clip(0).sum(1).astype(np.float32); s.sb=(b-r).clip(0).sum(1).astype(np.float32)
        elif mode=='strong':   # 1 pt majority, 2 pts if lead>=2
            s.sr=(((r-b)>=1).astype(int)+((r-b)>=2)).sum(1).astype(np.float32); s.sb=(((b-r)>=1).astype(int)+((b-r)>=2)).sum(1).astype(np.float32)
        elif mode=='sq':   # points = lead (r-b)^2? nonlinear
            s.sr=((r-b).clip(0)**2).sum(1).astype(np.float32); s.sb=((b-r).clip(0)**2).sum(1).astype(np.float32)
        s.D=s.sr-s.sb
        delta=np.zeros((m,R),dtype=np.int64)
        for k,(i,d) in enumerate(s.moves): delta[k,i]=d
        NEXT=np.zeros((n,m,m),dtype=np.int64)
        for a in range(m):
            for bb in range(m):
                O2=(O+delta[a]+delta[bb])%N
                O2=(O2-O2[:,:1])%N
                ix=np.zeros(n,dtype=np.int64)
                for i in range(1,R): ix+=O2[:,i]*N**(i-1)
                NEXT[:,a,bb]=ix
        s.NEXT=NEXT
        s.V=None
    def solve_V(s, iters=300):
        n,m=s.n,s.m
        V=[np.zeros(n,dtype=np.float32)]
        gaps=[]
        for t in range(1,s.T+1):
            M=s.D[s.NEXT]+V[-1][s.NEXT]
            x,y,v,gap=solve(M,iters)
            V.append(v.astype(np.float32)); gaps.append(float(gap.max()))
        s.V=V; s.gaps=gaps

def solve(M,iters=300):
    sq=M.ndim==2
    if sq: M=M[None]
    n,m,_=M.shape
    Rx=np.zeros((n,m),np.float32);Ry=np.zeros((n,m),np.float32)
    x=np.full((n,m),1/m,np.float32);y=x.copy()
    sx=np.zeros((n,m),np.float32);sy=sx.copy()
    for it in range(iters):
        ux=np.einsum('nij,nj->ni',M,y); uy=-np.einsum('nij,ni->nj',M,x)
        vx=(x*ux).sum(1,keepdims=True); vy=(y*uy).sum(1,keepdims=True)
        Rx=np.maximum(Rx+ux-vx,0);Ry=np.maximum(Ry+uy-vy,0)
        sRx=Rx.sum(1,keepdims=True); sRy=Ry.sum(1,keepdims=True)
        x=np.where(sRx>0,Rx/np.maximum(sRx,1e-9),1/m).astype(np.float32)
        y=np.where(sRy>0,Ry/np.maximum(sRy,1e-9),1/m).astype(np.float32)
        sx+=(it+1)*x; sy+=(it+1)*y
    sx/=sx.sum(1,keepdims=True); sy/=sy.sum(1,keepdims=True)
    lo=np.einsum('ni,nij->nj',sx,M).min(1); hi=np.einsum('nij,nj->ni',M,sy).max(1)
    if sq: return sx[0],sy[0],float((lo+hi)[0]/2),float((hi-lo)[0])
    return sx,sy,(lo+hi)/2,hi-lo

def choose(bot,g,s,t_left,side,rng):
    # side +1 red (rows), -1 blue
    M0=g.D[g.NEXT[s]]
    P=M0 if side==1 else -M0.T
    m=g.m
    if bot=='random': return rng.randint(m)
    if bot=='greedy':
        own=(g.sr if side==1 else g.sb)[g.NEXT[s]]
        a=own.mean(1) if side==1 else own.mean(0)
        return int(rng.choice(np.flatnonzero(a==a.max())))
    if bot=='look':
        a=P.min(1); return int(rng.choice(np.flatnonzero(a==a.max())))
    if bot=='mixed':
        x,_,_,_=solve(P,300); return int(rng.choice(m,p=x/x.sum()))
    if bot=='solver':
        Mv=M0+g.V[t_left-1][g.NEXT[s]]
        P=Mv if side==1 else -Mv.T
        x,_,_,_=solve(P,300); return int(rng.choice(m,p=x/x.sum()))
def play(args):
    seed,R,mode,botR,botB,T=args
    g=Game(seed,R,mode,T)
    if 'solver' in (botR,botB): g.solve_V(200)
    rng=np.random.RandomState(seed+12345)
    s=0; tr=tb=0; rounds=[]
    for t in range(T,0,-1):
        a=choose(botR,g,s,t,1,rng); b=choose(botB,g,s,t,-1,rng)
        s=int(g.NEXT[s,a,b]); tr+=g.sr[s]; tb+=g.sb[s]; rounds.append(float(tr-tb))
    return float(tr),float(tb),rounds,float(g.sr[s]-g.sb[s])
def match(R,mode,botA,botB,nseeds=60,T=10):
    jobs=[]
    for sd in range(nseeds):
        jobs.append((1000+sd,R,mode,botA,botB,T)); jobs.append((1000+sd,R,mode,botB,botA,T))
    with Pool(16) as p: res=p.map(play,jobs)
    w=d=l=0; d2=0; diffs=[]; flips=[]; leadwin=0
    for k,(tr,tb,rd,lr) in enumerate(res):
        Afirst=(k%2==0)
        diff=(tr-tb) if Afirst else (tb-tr); diffs.append(diff)
        if diff>0:w+=1
        elif diff==0:
            d+=1
            lrA=lr if Afirst else -lr
            if lrA==0: d2+=1
        else:l+=1
        # lead after round 5
        rdA=rd if Afirst else [-x for x in rd]
        if rdA[4]!=0 and rdA[-1]!=0 and (rdA[4]>0)==(rdA[-1]>0): leadwin+=1
    n=len(res)
    tot=[tr+tb for tr,tb,_,_ in res]
    return dict(A=botA,B=botB,win=w/n,draw=d/n,draw_after_tiebreak=d2/n,loss=l/n,sd=float(np.std(diffs)),meanTot=float(np.mean(tot)/2),leadhold=leadwin/n)
