import sys, json, time
import common as C
import prism as P
def run(var, an, bn, seeds):
    g = P.Prism(**P.VARIANTS[var])
    out=[]
    for sd in seeds:
        ps=0; row=[]
        for aside in (0,1):
            bots = (P.BOTS[an], P.BOTS[bn]) if aside==0 else (P.BOTS[bn], P.BOTS[an])
            rec = C.play(g, bots, sd)
            a=rec['tot'][aside]; b=rec['tot'][1-aside]; w=rec['winner']
            row.append((a,b,None if w is None else (1 if w==aside else 0)))
        out.append(row)
    return out
if __name__=='__main__':
    var, an, bn, ns, off = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
    t=time.time()
    res = run(var, an, bn, range(off, off+ns))
    gw=gd=gl=0; pw=pd=pl=0
    for row in res:
        for a,b,w in row:
            if w is None: gd+=1
            elif w==1: gw+=1
            else: gl+=1
        m=(row[0][0]-row[0][1])+(row[1][0]-row[1][1])
        if m>0: pw+=1
        elif m<0: pl+=1
        else: pd+=1
    n=len(res)
    print(json.dumps(dict(var=var,A=an,B=bn,pairs=n,game_A_win=gw/(2*n),game_draw=gd/(2*n),game_B_win=gl/(2*n),pair_A_win=pw/n,pair_draw=pd/n,pair_B_win=pl/n,sec=round(time.time()-t))))
    json.dump(res,open('crit_prism_%s_%s_%s_%d.json'%(var,an,bn,off),'w'))
