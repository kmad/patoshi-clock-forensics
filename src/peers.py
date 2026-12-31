"""Use other miners as clocks. No peer timestamps enter the primary statistics."""
from common import *
from scipy import stats
from pathlib import Path
import json
def groups(ids):
    order=np.argsort(ids)
    return np.split(order, np.flatnonzero(np.diff(ids[order]))+1)

def regress(x,y,block,step,rounds=0,seed=531):
    rng=np.random.default_rng(seed)
    _,ids=np.unique(np.c_[block,step],axis=0,return_inverse=True)
    def demean(z):
        return z - (np.bincount(ids,weights=z)/np.bincount(ids))[ids]
    X,Y=demean(x),demean(y)
    xy=X@Y
    sxx=X@X
    slope=xy/sxx
    v=np.unique(block)
    # Resample local height clusters, keeping the full stratum fits inside each.
    take=rng.integers(len(v),size=(10000,len(v)))
    top=np.bincount(block,weights=X*Y)[v][take].sum(1)
    bot=np.bincount(block,weights=X*X)[v][take].sum(1)
    ci=np.quantile(top/bot,[.025,.975])
    res={'n':len(X),'informative':int((np.bincount(ids)[ids]>1).sum()),
         'strata':len(np.unique(ids)),'clusters':len(v),'slope':slope,'ci':ci.tolist(),
         'r_within':xy/(sxx*(Y@Y))**.5}
    if rounds:
        order=np.argsort(ids)
        # Independent permutations within all strata. Shuffling across strata is disallowed.
        # Random-key sort, with a disjoint unit interval for each stratum.
        offset=ids[order]
        X1=X[order];Y1=Y[order]
        exceed=0
        for start in range(0,rounds,64):
            ind=np.argsort(offset+rng.random((min(64,rounds-start),len(order))),axis=1)
            exceed+=int(np.count_nonzero(np.sum(X1[ind]*Y1,axis=1)>=xy-1e-10))
        res.update(draws=rounds,exceed=exceed,p=(exceed+1)/(rounds+1))
    return res

def period(lo,hi,upper,rounds=9999,idx=lopp):
    a,bh=idx[:-1],idx[1:]
    E=e[bh]-e[a]
    T=t[bh]-t[a]
    R=T-11.1*E
    N=bh-a-1
    in_period=(bh>=lo)&(bh<=hi)&(E>=1)&(E<=40)&(R>=299)&(R<=upper+1)
    block=(bh-lo)//500
    step=np.digitize(E,[2,3,4,5,6,9,13,21])
    bands=np.digitize(R,300+(upper-300)*np.arange(1,3)/3)
    results={}
    for key,y,m in [('outside_count',N,in_period), ('solo_nonce_millions',n[a+1]/1e6,in_period&(N==1))]:
        def fit(I,z=R,S=step,draws=0):
            return regress(z[I],y[I],block[I],S[I],draws)
        primary=fit(m,draws=rounds)
        tertiles=[]
        for band_id in range(3):
            inside=m&(bands==band_id)
            tertiles.append(dict(n=int(inside.sum()),mean=float(y[inside].mean()),median=float(np.median(y[inside])),residual=float(R[inside].mean())))
        # Sensitivity: compare exactly equal counter differences, narrower blocks, and lead placebo.
        lead=m&np.roll(in_period,-1)
        sub={'primary':primary,'tertiles':tertiles,'exact':fit(m,S=E),'lead':fit(lead,z=np.roll(R,-1)),
             'narrow':regress(R[m],y[m],(bh[m]-lo)//100,step[m]),'first10':fit(m&(E<=10))}
        if key=='outside_count':
            rate=N[m].sum()/T[m].sum()
            sub.update(peer_rate=rate,ratio=primary['slope']/rate)
        else:
            sub.update(outside_band=fit(m&~band[a+1]),empty=fit(m&(ntx[a+1]==1)))
        results[key]=sub
    return results
if __name__=='__main__':
    report={}
    for a,z,U in [(2000,16563,1500),(16566,24228,2700)]:
        p=period(a,z,U)
        for k,w in p.items():
            print(a,k,w['primary'],w.get('ratio'))
            print('tertiles',w['tertiles'])
            print('sensitivity',[(name,round(x['slope'],6)) for name,x in w.items() if isinstance(x,dict)])
        raw=period(a,z,U,0,h[(lane==0)|((lane>=2)&(lane<=5))])
        for key in p: p[key]['no_lopp']=raw[key]['primary']
        report[a]=p
    (out/'peer_tests.json').write_text(json.dumps(report,indent=2,default=int)+'\n')
