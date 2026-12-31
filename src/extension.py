"""Late two-lane screen with an independent timestamp test and a timing-assisted pass."""
from common import *

def paths(lo,hi,lanes=(0,2),frac=.20,span=60,top=1500,minimum=6,timed=False,lower=295,upper=5105):
    # Longest increasing paths over exact-lane candidates. Endpoints are always
    # large-outer-nonce anchors. Maximize anchor count before interpolants.
    pool=h[(h>=lo)&(h<=hi)&np.isin(lane,lanes)&(e<=6553)]
    active=set(map(int,pool))
    output=[]
    while active:
        best={}
        for j in sorted(active):
            anchor=int(u[j]>=frac)
            x=(anchor,1,(j,)) if anchor else (0,0,())
            for i in range(j-1,j-span-1,-1):
                if i not in best or not 0<e[j]-e[i]<=top: continue
                if timed and not lower<=t[j]-t[i]-11.1*(e[j]-e[i])<=upper: continue
                m,s,p=best[i]
                if (m+anchor,s+1)>x[:2]: x=(m+anchor,s+1,p+(j,))
            if x[0]: best[j]=x
        q=max((b for j,b in best.items() if u[j]>=frac),default=(0,0,()))
        if q[0]<minimum:break
        chain=np.array(q[2])
        output.append(chain)
        # Separate, non-overlapping runs. Never bridge a reset.
        active={i for i in active if i<chain[0] or i>chain[-1]}
    return sorted(output,key=lambda x:x[0])
def report(pp,frac=.2):
    r=[]
    for i in pp:
        R=np.diff(t[i])-11.1*np.diff(e[i])
        r.append([i[0],i[-1],e[i[0]],e[i[-1]],len(i),(u[i]>=frac).sum(),(R<295).sum(),(R>5105).sum(),int(R.min()),int(R.max()),L[i].sum()])
    return pd.DataFrame(r,columns='first last start_e end_e n anchors low high min max lopp'.split())

def pairs(pp):
    a=np.concatenate([x[:-1] for x in pp]);b=np.concatenate([x[1:] for x in pp])
    gap=t[b]-t[a]; step=e[b]-e[a];R=(10*gap-111*step)/10.
    return pd.DataFrame(dict(start=a,end=b,blocks=b-a,step=step,seconds=gap,corrected=R,
                             raw_fit=(295<=gap)&(gap<=5105),fit=(295<=R)&(R<=5105)))
def calibration(pp):
    from scipy.stats import binomtest
    z=pairs(pp)
    x=z.step.to_numpy();y=z.seconds.to_numpy();cnt=z.blocks.to_numpy()
    rng=np.random.default_rng(410)
    sims={};N=9999
    regions=np.cumsum([0]+[len(j)-1 for j in pp])
    for name,mode in [('circular',0),('same_count',1)]:
        s=np.zeros(N,dtype=int);changed=0
        for a,b in zip(regions,regions[1:]):
            if mode==0:
                perm=x[a+np.mod(np.arange(b-a)+rng.integers(1,b-a,(N,1)),b-a)]
                r=y[a:b]-11.1*perm
                s+=((295<=r)&(r<=5105)).sum(1);changed+=b-a
            else:
                for j in np.unique(cnt[a:b]):
                    ii=np.flatnonzero(cnt[a:b]==j)+a
                    perm=rng.permuted(np.broadcast_to(x[ii],(N,len(ii))),axis=1)
                    r=y[ii]-11.1*perm
                    s+=((295<=r)&(r<=5105)).sum(1)
                    if len(ii)>1:changed+=len(ii)
        sims[name]=dict(mean=float(np.mean(s)),std=float(np.std(s)),max=int(s.max()),n_movable=changed,draws=N,at_least_observed=int((s>=z.fit.sum()).sum()))
    print('Association checks',sims)
    late=(h>=54317)&(h<=70000)
    nlate=int(late.sum()); hits=int(core[late].sum()); base=2*W/2**32
    high=binomtest(hits,nlate,alternative='less').proportion_ci(.95).high
    sims['later']=dict(n=nlate,observed=hits,expected=nlate*base,upper_share=max(0,(high-base)/(1-base)))
    return sims
def audit_late():
    import json,itertools
    from blocks import archive
    found,txs=archive()
    last=max(found)
    assert last==59571 and len(found)==last+1
    spent={txs[k].height:tx.height for tx in txs.values() for k,_ in tx.ins if txs[k].pos==0}
    cmp=pd.read_csv(data/'gpoet.csv')
    assert (d.hash.to_numpy()[cmp.height]==cmp.block_hash.to_numpy()).all()
    gp=dict(zip(cmp.height,cmp.confidence))
    blind=paths(49000,70000)
    timed=paths(49000,70000,timed=True)
    bl=[p for p in blind if p[0]>=50000]; tm=[p for p in timed if p[0]>=50000]
    reference=set(np.concatenate(tm))
    tests=calibration(bl)
    for kind,full,pp in [('blind',blind,bl),('timed',timed,tm)]:
        zz=pairs(pp); zz.to_csv(out/('late_'+kind+'_pairs.csv'),index=False)
        ids=np.concatenate(pp)
        print(kind,len(ids),len(zz),int(zz.raw_fit.sum()),int(zz.fit.sum()),'early spends',sum(j in spent for j in ids))
        report(full).to_csv(out/('late_'+kind+'_runs.csv'),index=False)
    cohorts=[]
    for label,selected in [('time_blind',np.concatenate(bl)),('with_timing',np.concatenate(tm)),
                           ('same_lanes_others',h[core&(h>=50000)&(h<=54316)&~np.isin(h,list(reference))]),
                           ('other_lanes',h[~core&(h>=50000)&(h<=54316)])]:
        gp_yes=[i for i in selected if gp.get(i) in ['high','medium']]
        cohorts.append(dict(group=label,n=len(selected),spent_by_59571=sum(1 for i in selected if i in spent),gpoet_yes=len(gp_yes)))
    tests['cohorts']=cohorts
    print(cohorts,tests['later'])
    (out/'late_checks.json').write_text(json.dumps(tests,indent=2,default=int)+'\n')
    items=pd.DataFrame(dict(height=h,nonce=n,extra=e,stamp=t,lane=lane,outer_fraction=u,lopp=L,anchor=u>=.2,
                         blind=np.isin(h,np.concatenate(blind)),timed=np.isin(h,np.concatenate(timed))))
    items=items[(items.height>=49000)&(items.height<=55000)&(core|L)].copy()
    items['gpoet']=items.height.map(gp).fillna('absent')
    items['spent_by_59571_at']=items.height.map(spent).astype('Int64')
    items.to_csv(out/'late_candidates.csv',index=False)
    sensitivity=[]
    for frac,span,top in itertools.product([.15,.2,.25,.3],[40,60,80],[1000,1500,2000]):
        p=paths(50000,70000,frac=frac,span=span,top=top,timed=True)
        S=set(np.concatenate(p))
        sensitivity.append(dict(fraction=frac,span=span,top=top,runs=len(p),n=len(S),start=min(S),end=max(S),post=sum(i>54316 for i in S),common=len(S&reference),spent=sum(i in spent for i in S)))
    ss=pd.DataFrame(sensitivity); ss.to_csv(out/'late_sensitivity.csv',index=False)
    print('sensitivity',ss.agg(['min','max']).to_string())
def alternative_pairs():
    from itertools import combinations
    rows=[]
    for lo,hi in [(50000,54316),(54317,70000)]:
        variants=list(combinations([j for j in range(26) if j not in (0,2)],2)) if lo==50000 else list(combinations(range(26),2))
        if lo==50000: variants.append((0,2))
        for lanes in variants:
            pp=paths(lo,hi,lanes=lanes,timed=True)
            rows.append(dict(lo=lo,hi=hi,a=lanes[0],b=lanes[1],runs=len(pp),n=sum(map(len,pp)),longest=max(map(len,pp),default=0)))
    frame=pd.DataFrame(rows)
    frame.to_csv(out/'late_placebo_pairs.csv',index=False)
    print(frame.groupby('lo').apply(lambda z:z.nlargest(5,'n')))
if __name__=='__main__':
    for timed in (False,True):
        dfr=report(paths(49000,70000,timed=timed))
        print(dfr.to_string(index=False))
        print(dfr[dfr['first']>50000].sum()[['n','anchors','low','high']])
    audit_late()
    alternative_pairs()
