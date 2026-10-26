import time
from orr import *
if __name__=='__main__':
    t=time.time(); g=Game(1000,4,'maj'); g.solve_V(200); print('solve',time.time()-t, g.gaps, g.V[10][0])
    t=time.time(); g=Game(1000,5,'margin'); g.solve_V(200); print('solve5',time.time()-t, g.gaps, g.V[10][0])
