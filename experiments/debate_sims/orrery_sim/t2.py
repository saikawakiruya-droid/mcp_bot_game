from orr import *
import numpy as np
if __name__=='__main__':
    for R,mode in [(4,'maj'),(4,'margin'),(5,'maj'),(5,'margin')]:
        g=Game(1000,R,mode); g.solve_V(200)
        print(R,mode,'D range',g.D.min(),g.D.max(),'sr mean',g.sr.mean(),'V10 abs max',np.abs(g.V[10]).max(), 'V10 std',g.V[10].std(),'gaps',max(g.gaps))
        M=g.D[g.NEXT[0]]; print(' pure saddle at 0? ',M.min(1).max(),M.max(0).min())
