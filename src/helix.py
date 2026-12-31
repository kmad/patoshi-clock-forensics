"""Count two-track explanations of the January 2009 'double helix'."""
from common import *
from collections import defaultdict
from itertools import chain
import json
ix=h[L&(h>=1400)&(h<=1916)]

def cover(H=ix,T=None,lower=299,upper=1501,k=11.1,budget=2,maxstep=None):
    # State = the older endpoint. The other endpoint is j-1. We either
    # continue the newest track or extend the older and swap their roles.
    # Fix first event to track A. This counts unordered pairs of tracks.
    T=t[H] if T is None else T
    C=e[H].tolist()
    V=(T-k*e[H]).tolist()
    S={-1:(0,1,0,0)} # cost, count, union and intersection of link bits
    edges=[]
    for j in range(1,len(H)):
        Q={}
        for i,(cost,ways,union,common) in S.items():
            for prev,new in ((j-1,i),(i,j-1)):
                bit=0; bad=0
                if prev>=0:
                    if C[j]<=C[prev] or (maxstep and C[j]-C[prev]>maxstep): continue
                    bad=int(not (lower<=V[j]-V[prev]<=upper))
                    if cost+bad>budget: continue
                    bit=1<<(j*len(H)+prev)
                opt=cost+bad
                if new not in Q or opt<Q[new][0]:
                    Q[new]=(opt,ways,union|bit,common|bit)
                elif opt==Q[new][0]:
                    _,w,u,c=Q[new]
                    Q[new]=(opt,w+ways,u|union|bit,c&(common|bit))
        if not Q: return None
        S=Q
    if all(i<0 for i in S): return None
    best=min(s[0] for i,s in S.items() if i>=0)
    ways=union=0;common=-1
    for i,(cost,w,u,c) in S.items():
        if i>=0 and cost==best:
            ways+=w;union|=u;common&=c
    for j in range(len(H)):
        for i in range(j):
            bit=1<<(j*len(H)+i)
            if bit&union:
                r=V[j]-V[i]
                edges.append((int(H[i]),int(H[j]),C[j]-C[i],round(r,3),bool(common&bit),lower<=r<=upper))
    return best,ways,pd.DataFrame(edges,columns=['from','to','step','residual_s','forced','in_window'])

def possible(T,k=11.1,budget=2):
    # Reduced state for resampling. Tenths of seconds avoid rounding issues.
    C=e[ix].tolist()
    V=(T-k*e[ix]).tolist()
    S={-1:0}
    for j in range(1,len(ix)):
        Q={}
        for i,cost in S.items():
            for prev,new in ((j-1,i),(i,j-1)):
                if prev>=0 and C[j]<=C[prev]: continue
                opt=cost+int(prev>=0 and not (299<=V[j]-V[prev]<=1501))
                if opt<=budget and opt<Q.get(new,budget+1): Q[new]=opt
        if not Q:return False
        S=Q
    return any(i>=0 for i in S)
if __name__=='__main__':
    best,ways,edges=cover()
    print(len(ix),best,ways,edges.forced.sum(),len(edges))
    print(edges[~edges.in_window].to_string(index=False))
    edges.to_csv(out/'helix_links.csv',index=False)
    for kwargs in [dict(k=0),dict(k=10),dict(k=11),dict(k=12),dict(lower=300,upper=1500),dict(lower=295,upper=1505),dict(maxstep=40)]:
        a,b,c=cover(budget=456,**kwargs)
        print(kwargs,a,b,int(c.forced.sum()))
    T=t[ix];g=np.diff(T)
    assert possible(T) and not possible(T,budget=best-1)
    rng=np.random.default_rng(197)
    shifts=sum(possible(np.r_[0,np.cumsum(np.roll(g,j))]) for j in range(1,len(g)))
    perm=sum(possible(np.r_[0,np.cumsum(rng.permutation(g))]) for _ in range(9999))
    print('Other circular shifts with as few misses',shifts,'of',len(g)-1,'shuffles',perm,'of 9999')
