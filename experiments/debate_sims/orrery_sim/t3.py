import time,sys,json
from orr import *
if __name__=='__main__':
    for R,mode in [(4,'maj'),(4,'strong'),(4,'sq'),(5,'maj'),(5,'strong')]:
        g=Game(1000,R,mode)
        g.solve_V(200)
        print(R,mode,'D',g.D.min(),g.D.max(),'sr mean',round(float(g.sr.mean()),2),'V10 max',float(np.abs(g.V[10]).max()),'std',float(g.V[10].std()), flush=True)
